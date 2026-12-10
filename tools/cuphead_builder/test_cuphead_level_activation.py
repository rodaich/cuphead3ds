"""Original collider activation call and full SetupCollider ARM11 object coverage."""
import copy
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import patch

try:
    from . import test_cuphead_fixed_time as arm
    from . import cuphead_arm11_aot as aot
    from .test_cuphead_nullable_float import nullable_member
    from .test_cuphead_level_bounds_insert import ADD
    from .test_cuphead_bounds_layer_names import PROBE as PROBE_NAMES
except ImportError:
    import test_cuphead_fixed_time as arm
    import cuphead_arm11_aot as aot
    from test_cuphead_nullable_float import nullable_member
    from test_cuphead_level_bounds_insert import ADD
    from test_cuphead_bounds_layer_names import PROBE as PROBE_NAMES

GAME, CORE, CLR = "Assembly-CSharp.dll", "UnityEngine.CoreModule.dll", "mscorlib.dll"
NATIVE = Path(__file__).resolve().with_name("native")
REFS = {"0x01000003":"UnityEngine.Transform","0x01000012":"UnityEngine.GameObject",
        "0x0100000a":"UnityEngine.BoxCollider2D","0x01000006":"UnityEngine.Rigidbody2D",
        "0x02000491":"Level","0x02000494":"Bounds"}
EXT = {k:v for k,v in REFS.items() if k.startswith("0x01")} | {
    "0x01000008":"UnityEngine.Vector3","0x0100000b":"UnityEngine.Vector2","0x0100003f":"UnityEngine.Rect"}
VALUES = {"0x01000008":12,"0x0100000b":8,"0x0100003f":16}
BOUND_OFFSETS = {"left":0,"right":4,"top":8,"bottom":12,"topEnabled":16,"bottomEnabled":17,
                 "leftEnabled":18,"rightEnabled":19,"colliders":20}


def legacy_call_scope(records):
    """Supplement only missing legacy metadata, never alter the original IL."""
    for rec in records:
        for ins in rec["instructions"]:
            o = ins.get("operand")
            if not isinstance(o,dict):
                continue
            name = (o.get("symbol") or "")[2:]
            witness = {}
            if name in aot.NULLABLE_F32_MEMBERS and o.get("rid")==aot.NULLABLE_F32_MEMBERS[name][0]:
                witness = nullable_member(name)
            if o.get("table") == "MethodSpec" and o.get("symbol") == "AddComponent":
                arg = {0x6b:"29",0xb8:"19"}[o["rid"]]
                witness = dict(declaring_symbol="UnityEngine.GameObject::AddComponent",signature_hex="3001001e00",
                               scope_assembly=CORE[:-4],scope_public_key_token="",instantiation_hex="0a0112"+arg)
            if name in {"Add","ContainsKey","get_Item"} and o.get("rid")==aot.BOUNDS_DICT_METHODS[name][0]:
                rid, sig = aot.BOUNDS_DICT_METHODS[name]
                witness = dict(ADD,rid=rid,signature_hex=sig,
                               declaring_symbol="System.Collections.Generic.Dictionary`2::"+name)
            if witness:
                for key in ("rid","signature_hex"):
                    if key in witness and key in o:
                        assert witness[key] == o[key]
                for k,v in witness.items():
                    o.setdefault(k,v)


class LevelActivationTests(unittest.TestCase):
    def test_rejects_absent_or_foreign_activation_metadata(self):
        with self.assertRaisesRegex(aot.Unsupported,"original GameObject.SetActive"):
            aot.audit_gameobject_activation({"classes":[]},{})
        with self.assertRaisesRegex(aot.Unsupported,"original Level.SetupCollider"):
            aot.setup_activation_site({"assembly":"Other.dll"})

    def test_original_setup_object_and_scoped_activation_fixture_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        log = folder/"CUPHEAD-MANAGED-METHODS.jsonl"
        canonical = log.is_file()
        install_assembly = os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY")
        if install_assembly:
            self.assertTrue(canonical, "fresh original CIL audit is required when checking the raw DLL")
        if not canonical:
            log = folder/"methods.jsonl"
        game = aot.read_methods(log,GAME)
        core = aot.read_methods(log,CORE)
        clr = aot.read_methods(log,CLR)
        original = game[aot.SETUP_COLLIDER]
        site = aot.setup_activation_site(original)
        bad = copy.deepcopy(original)
        bad["instructions"][site-1]["operand"]["rid"] += 1
        with self.assertRaisesRegex(aot.Unsupported,"bool producer"):
            aot.setup_activation_site(bad)
        body_tokens = (aot.SETUP_COLLIDER,0x06000a11,0x06000a13,0x06000a15,
                       0x06000a17,0x06000a18,0x06000a1a,0x06001312,0x06001315)
        game_rows = [game[t] for t in body_tokens]
        if not canonical:
            legacy_call_scope(game_rows)
        core_rows = [core[t] for t in (0x06000489,0x060008c4,0x060008f2,0x060008f3,
                                       0x06000908,0x0600115d,0x0600115f)]
        clr_rows = [clr[t] for t in (0x060006b3,0x060006b4,0x060006b5)]
        type_path = folder/("CUPHEAD-MANAGED-TYPE-INDEX.json" if canonical else "types.json")
        raw = json.loads(type_path.read_text())
        classes = [r for r in raw["classes"] if (
            r["assembly"] == GAME and r["metadata_token"] in ("0x02000491","0x02000494","0x02000495",aot.LAYER_ENUM))
            or (r["assembly"] == CORE and r["full_name"] in ("UnityEngine.Vector3","UnityEngine.Vector2","UnityEngine.Rect",
                                                            "UnityEngine.Transform","UnityEngine.RectTransform","UnityEngine.GameObject"))
            or (r["assembly"] == CLR and r["full_name"] == "System.Nullable`1")]
        abi_values = {"UnityEngine.Vector3","UnityEngine.Vector2","UnityEngine.Rect","System.Nullable`1"}
        if not canonical:
            classes = [dict(r,layout_kind=r.get("layout_kind","sequential")) if r["full_name"] in abi_values else r
                       for r in classes]
        if canonical or "type_references" in raw:
            refs = [r for r in raw["type_references"] if r["assembly"]==GAME and r["metadata_token"] in (*EXT,"0x0100009c")]
        else:
            refs = [dict(assembly=GAME,metadata_token=t,full_name=n,scope_assembly=aot.EXTERNAL_SCOPES[n])
                    for t,n in EXT.items()]
            refs.append(dict(assembly=GAME,metadata_token="0x0100009c",full_name="System.Nullable`1",
                             scope_assembly="mscorlib",scope_public_key_token="b77a5c561934e089"))
        index = dict(classes=classes,type_references=refs)
        self.assertTrue(aot.audit_gameobject_activation(index,{0x06000489:core[0x06000489]}))
        fields = {}
        for owner,offs,size in (("Level",{"collidersRoot":0,"bounds":4},8),("Bounds",BOUND_OFFSETS,24)):
            row = next(c for c in classes if c["assembly"]==GAME and c["full_name"]==owner)
            for name,offset in offs.items():
                meta = next(f for f in row["field_metadata"] if f["name"]==name)
                fields[meta["metadata_token"]] = dict(owner=owner,owner_token=row["metadata_token"],symbol=owner+"::"+name,
                                                     offset=offset,object_size=size,signature_hex=meta["signature_hex"])
        layout = dict(assembly=GAME,fields=fields,ref_types=REFS,external_types=EXT,value_types=VALUES,
                      managed_strings=True,unity_registry=True,nullable_float=True,unity_vector2_math=True,
                      transform_helpers=True,transform_parent_property=True,bounds_positions=True,
                      level_bounds_insert=True,level_world_activation=True)
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work/"index.json").write_text(json.dumps(index))
            (work/"full.json").write_text(json.dumps(layout))
            (work/"full.jsonl").write_text("".join(json.dumps(r)+"\n" for r in [*game_rows,*core_rows,*clr_rows]))
            common = ["--type-index",str(work/"index.json"),"--method","0x060012cc","--cc",cc,
                      "--original-game-assembly",str(work/"fixture.dll")]
            full_args = [str(work/"full.jsonl"),"--layout",str(work/"full.json"),"--output",str(work/"full.o")]
            if install_assembly:
                aot.main([*full_args,*common[:-1],install_assembly])
            else:
                # A legacy audit can exercise the real builder and untouched IL
                # without pretending that the mocked gates verify the raw DLL.
                with patch.object(aot,"prove_setup_layer_names",return_value=PROBE_NAMES), \
                     patch.object(aot,"prove_setup_bounds_add",side_effect=lambda p,r:aot.setup_bounds_add_site(r)), \
                     patch.object(aot,"prove_setup_activation",side_effect=lambda p,r:aot.setup_activation_site(r)):
                    aot.main([*full_args,*common])
            from elftools.elf.elffile import ELFFile
            with (work/"full.o").open("rb") as stream:
                elf = ELFFile(stream)
                self.assertEqual(elf.header["e_machine"],"EM_ARM")
                symbols = elf.get_section_by_name(".symtab")
                for n in ("cup_aot_060012cc","cup_aot_06001312","cup_aot_06001315","cup_aot_06000a1a"):
                    self.assertTrue(any(s["st_shndx"]!="SHN_UNDEF" for s in symbols.get_symbol_by_name(n)))
                self.assertTrue(any(s["st_shndx"]=="SHN_UNDEF" for s in
                                    symbols.get_symbol_by_name("cup_u_set_gameobject_active_world")))
            # Link and execute only the genuine original activation call
            # slice. A synthetic typed field supplies an already live object.
            field = dict(kind="metadata_token",table="Field",rid=0x1c01,symbol="Level::fixtureGameObject",
                         declaring_type_token="0x02000491")
            intro = [dict(opcode=op,operand=arg) for op,arg in
                     (("ldarg.0",None),("ldfld",field),("stloc.s",9))]
            trailer = [dict(opcode=op,operand=None) for op in ("ldnull","ret")]
            orig_slice = original["instructions"][site-5:site+1]
            fixture = dict(original,instructions=[dict(r,offset=i) for i,r in enumerate(intro+orig_slice+trailer)],
                           local_signature_hex="070a"+"08"*9+"1249")
            subset = dict(assembly=GAME,unity_registry=True,level_world_activation=True,
                          ref_types=REFS,external_types=EXT,fields=dict(fields))
            subset["fields"]["0x04001c01"] = dict(owner="Level",owner_token="0x02000491",symbol=field["symbol"],
                                                   offset=0,object_size=8,signature_hex="061249")
            del subset["fields"]["0x04001c06"] # no collidersRoot field in this fixture
            (work/"fixture.json").write_text(json.dumps(subset))
            (work/"fixture.jsonl").write_text("".join(json.dumps(r)+"\n" for r in [fixture,game[0x06001315],core[0x06000489]]))
            with patch.object(aot,"prove_setup_layer_names",return_value=None), \
                 patch.object(aot,"prove_setup_activation",side_effect=lambda p,r:aot.setup_activation_site(r)):
                aot.main([str(work/"fixture.jsonl"),"--layout",str(work/"fixture.json"),
                          "--output",str(work/"fixture.o"),*common])
            (work/"main.c").write_text("""
#include <stdint.h>
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
#define GO 0x02fffff9u
#define BOUNDS 0x02000494u
static _Alignas(8) unsigned char arena[512];
static unsigned char *box_owner;
static unsigned calls;
extern unsigned char *cup_aot_060012cc(unsigned char *,uint32_t);
int cup_u_set_gameobject_active_world(unsigned char *go,uint32_t active) {
    /* Observe actual original CLR bool only; no false registry setter success. */
    if (go!=box_owner || active!=(calls==0)) return 0;
    ++calls;
    return 1;
}
int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *level=cup_rt_new(0x02000491u,8), *bounds=cup_rt_new(BOUNDS,24);
    box_owner=cup_rt_new(GO,4);
    CHECK(level && bounds && box_owner && cup_u_register(box_owner,box_owner)
          && cup_rt_store_ref(level,box_owner,GO) && cup_rt_store_ref(level+4,bounds,BOUNDS));
    bounds[18]=1; /* left enabled */
    bounds[19]=0; /* right disabled */
    CHECK(!cup_aot_060012cc(level,0) && calls==1);
    CHECK(!cup_aot_060012cc(level,1) && calls==2);
#if REJECT
    cup_aot_060012cc(level,0); /* Provider refuses this activation. */
    return 99;
#endif
    return 0;
}
""")
            (work/"test.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            command = [*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                       "-ffreestanding","-fno-sanitize=all","-nostdlib","-O2",f"-I{NATIVE}",
                       f"-Wl,-e,main,-T,{work/'test.ld'}",str(work/"fixture.o"),str(work/"main.c"),
                       *[str(NATIVE/n) for n in ("cuphead_object_arena.c","cuphead_unity_objects.c")]]
            from unicorn import UcError, UC_ERR_INSN_INVALID
            for reject in (0,1):
                exe = work/f"test{reject}.elf"
                subprocess.run([*command,f"-DREJECT={reject}","-o",str(exe)],check=True)
                if reject:
                    with self.assertRaises(UcError) as trapped:
                        arm.FixedTimeTests.run_elf(self,exe)
                    self.assertEqual(trapped.exception.errno,UC_ERR_INSN_INVALID)
                else:
                    arm.FixedTimeTests.run_elf(self,exe)
