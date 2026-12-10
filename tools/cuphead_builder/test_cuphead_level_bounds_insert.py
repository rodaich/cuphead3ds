"""Run the original Level.SetupCollider dictionary insert slice on ARM11."""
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
except ImportError:
    import test_cuphead_fixed_time as arm
    import cuphead_arm11_aot as aot

GAME = "Assembly-CSharp.dll"
NATIVE = Path(__file__).resolve().with_name("native")
TAG = aot.BOUNDS_ABI
ADD = dict(kind="metadata_token",table="MemberRef",rid=0x7d2,signature_hex="20020113001301",
           declaring_symbol="System.Collections.Generic.Dictionary`2::Add",owner_type_spec_hex=TAG["spec"],
           scope_assembly="mscorlib",scope_public_key_token="b77a5c561934e089")


class LevelBoundsInsertTests(unittest.TestCase):
    def test_requires_exact_scope_and_dictionary_value_type(self):
        self.assertEqual(aot.bounds_member(ADD),"Add")
        for patch_fields in (dict(rid=0x7d9),dict(signature_hex="20020113011300"),dict(owner_type_spec_hex=TAG["spec"][:-2]+"2d"),
                             dict(scope_assembly="Other"),dict(scope_public_key_token="")):
            self.assertIsNone(aot.bounds_member(dict(ADD,**patch_fields)))

    def test_exact_insert_slice_and_duplicate_trap_on_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        original = aot.read_methods(folder/"methods.jsonl",GAME)[aot.SETUP_COLLIDER]
        add = next(i["operand"] for i in original["instructions"] if isinstance(i.get("operand"),dict)
                   and i["operand"].get("rid")==ADD["rid"] and i["opcode"]=="callvirt")
        self.assertEqual(add["signature_hex"],ADD["signature_hex"])
        # Only supplement missing legacy scope; production requires raw original
        # proof in addition to matching emitted MemberRef metadata.
        for k,v in ADD.items():
            add.setdefault(k,v)
        site = aot.setup_bounds_add_site(original)
        bad = copy.deepcopy(original)
        bad["instructions"][site-2]["opcode"] = "ldc.i4.0"
        with self.assertRaisesRegex(aot.Unsupported,"original owner"):
            aot.setup_bounds_add_site(bad)
        original_ops = original["instructions"][site-5:site+1]
        box_field = dict(kind="metadata_token",table="Field",symbol="Level::fixtureBox",
                         declaring_type_token="0x02000491",rid=0x1c01)
        # Synthetic initial typed owner references exercise the untouched
        # six original operations (no gameplay/add-component substitution).
        setup = [dict(opcode=op,operand=arg) for op,arg in
                 (("ldarg.0",None),("ldfld",box_field),("stloc.s","local(0x000b)"))]
        end = [dict(opcode=op,operand=None) for op in ("ldnull","ret")]
        fixture = dict(original,
            instructions=[dict(i,offset=n) for n,i in enumerate(setup+original_ops+end)],
            local_signature_hex="070c"+"08"*11+"1229")
        idx = json.loads((folder/"types.json").read_text())
        owners = {"0x02000491":"Level","0x02000494":"Bounds","0x02000495":"Side"}
        classes = [c for c in idx["classes"] if c["assembly"]==GAME and c["metadata_token"] in owners]
        externals = {TAG["box"]:"UnityEngine.BoxCollider2D",TAG["transform"]:"UnityEngine.Transform"}
        refs = [dict(assembly=GAME,metadata_token=t,full_name=n,scope_assembly=aot.EXTERNAL_SCOPES[n])
                for t,n in externals.items()]
        if "type_references" in idx:
            refs = [r for r in idx["type_references"] if r["assembly"]==GAME and r["metadata_token"] in externals]
        level = next(c for c in classes if c["full_name"]=="Level")
        bounds_sig = next(f["signature_hex"] for f in level["field_metadata"] if f["name"]=="bounds")
        def field(owner_token, owner, name, offset, size, sig):
            return dict(owner=owner,owner_token=owner_token,symbol=f"{owner}::{name}",offset=offset,
                        object_size=size,signature_hex=sig)
        layout = dict(assembly=GAME,level_bounds_insert=True,unity_registry=True,
                      ref_types={"0x02000491":"Level","0x02000494":"Bounds",**externals},external_types=externals,
                      fields={"0x04001c00":field("0x02000491","Level","bounds",0,8,bounds_sig),
                              "0x04001c01":field("0x02000491","Level","fixtureBox",4,8,"061229"),
                              "0x04001c3c":field("0x02000494","Bounds","colliders",20,24,"06"+TAG["spec"])})
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work/"method.jsonl").write_text(json.dumps(fixture)+"\n")
            (work/"types.json").write_text(json.dumps(dict(classes=classes,type_references=refs)))
            (work/"layout.json").write_text(json.dumps(layout))
            inputs = [str(work/"method.jsonl"),"--layout",str(work/"layout.json"),"--type-index",str(work/"types.json"),
                      "--method","0x060012cc","--cc",cc,"--output",str(work/"game.o")]
            # No licensed DLL is retained locally. Verify CLI gating and
            # invoke its actual emit/link path with explicitly isolated proof hooks.
            with patch.object(aot,"prove_setup_layer_names",return_value=None):
                with patch.object(aot,"prove_setup_bounds_add",side_effect=lambda p,r:aot.setup_bounds_add_site(r)) as verify:
                    aot.main(inputs+["--original-game-assembly",str(work/"fixture.dll")])
                    self.assertEqual(verify.call_count,1)
            (work/"main.c").write_text("""
#include <stdint.h>
#include "cuphead_object_arena.h"
#include "cuphead_bounds_slots.h"
#include "cuphead_unity_objects.h"
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
#define BOX 0x02fffffcu
#define BOUNDS 0x02000494u
static _Alignas(8) unsigned char arena[2048];
extern unsigned char *cup_aot_060012cc(unsigned char *,uint32_t);
int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *level=cup_rt_new(0x02000491u,8), *bounds=cup_rt_new(BOUNDS,24);
    unsigned char *slots=cup_rt_new_bounds_slots(), *box=cup_rt_new(BOX,4);
    unsigned char *go=cup_rt_new(0x02ffffffu,4);
    CHECK(level && bounds && slots && box && go && cup_u_register(go,go) && cup_u_register(box,go));
    CHECK(cup_rt_store_ref(level,bounds,BOUNDS) && cup_rt_store_ref(bounds+20,slots,CUP_BOUNDS_SLOTS_TAG));
    CHECK(cup_rt_store_ref(level+4,0,BOX));
    uint32_t present=5; unsigned char *value=box;
    CHECK(cup_rt_bounds_slots_contains(slots,0,&present) && !present &&
          !cup_rt_bounds_slots_get(slots,0,&value) && value==box);
    CHECK(!cup_aot_060012cc(level,0));
    CHECK(cup_rt_bounds_slots_contains(slots,0,&present) && present &&
          cup_rt_bounds_slots_get(slots,0,&value) && !value);
    CHECK(cup_rt_store_ref(level+4,box,BOX) && !cup_aot_060012cc(level,1));
    CHECK(cup_u_finalize_destroy(box));
    CHECK(cup_rt_bounds_slots_get(slots,1,&value) && value==box && cup_u_equal(value,0));
    CHECK(!cup_rt_bounds_slots_add(slots,0,box) && cup_rt_bounds_slots_get(slots,0,&value) && !value);
#if REJECT_DUPLICATE
    cup_aot_060012cc(level,0);
    return 99;
#endif
    return 0;
}
""")
            (work/"test.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            command = [*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                       "-ffreestanding","-fno-sanitize=all","-nostdlib","-O2",f"-I{NATIVE}",
                       f"-Wl,-e,main,-T,{work/'test.ld'}",str(work/"game.o"),str(work/"main.c"),
                       *[str(NATIVE/n) for n in ("cuphead_bounds_slots.c","cuphead_object_arena.c",
                                                 "cuphead_unity_objects.c")]]
            from unicorn import UcError, UC_ERR_INSN_INVALID
            for reject in (0,1):
                exe = work/f"test{reject}.elf"
                subprocess.run([*command,f"-DREJECT_DUPLICATE={reject}","-o",str(exe)],check=True)
                if reject:
                    with self.assertRaises(UcError) as trapped:
                        arm.FixedTimeTests.run_elf(self,exe)
                    self.assertEqual(trapped.exception.errno,UC_ERR_INSN_INVALID)
                else:
                    arm.FixedTimeTests.run_elf(self,exe)
