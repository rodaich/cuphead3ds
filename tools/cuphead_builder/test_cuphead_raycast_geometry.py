"""Original collider size field borrows and exact CoreModule direction vectors."""
import copy
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

try:
    from . import cuphead_arm11_aot as aot
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import cuphead_arm11_aot as aot
    import test_cuphead_fixed_time as arm

GAME, CORE = "Assembly-CSharp.dll", "UnityEngine.CoreModule.dll"
VEC = "0x0100000b"
NATIVE = Path(__file__).resolve().with_name("native")


class RaycastGeometryTests(unittest.TestCase):
    def test_rejects_wrong_vector2_scope_and_owner(self):
        op = dict(kind="metadata_token",table="MemberRef",rid=0x980,symbol="UnityEngine.Vector2::get_left",
                  signature_hex="0000112d",scope_assembly="UnityEngine.CoreModule",scope_public_key_token="")
        self.assertEqual(aot.raycast_vector2_direction(op),"left")
        self.assertIsNone(aot.raycast_vector2_direction(dict(op,rid=0x981)))
        self.assertIsNone(aot.raycast_vector2_direction(dict(op,scope_assembly="UnityEngine.Physics2DModule")))

    def test_original_width_height_and_direction_literals_on_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        log = folder/"CUPHEAD-MANAGED-METHODS.jsonl"
        canonical = log.is_file()
        if not canonical:
            log = folder/"methods.jsonl"
        game, core = aot.read_methods(log,GAME), aot.read_methods(log,CORE)
        type_path = folder/("CUPHEAD-MANAGED-TYPE-INDEX.json" if canonical else "types.json")
        raw = json.loads(type_path.read_text())
        owner_names = {"0x02000a19":"LevelPlayerColliderManager","0x02000a1c":"ColliderPropertiesGroup",
                       "0x02000a1b":"ColliderProperties"}
        classes = [c for c in raw["classes"] if c["assembly"]==GAME and c["metadata_token"] in owner_names]
        vec = [c for c in raw["classes"] if c["assembly"]==CORE and c["full_name"]=="UnityEngine.Vector2"]
        self.assertEqual(len(vec),1)
        classes += vec if canonical else [dict(v,layout_kind=v.get("layout_kind","sequential")) for v in vec]
        refs = [dict(assembly=GAME,metadata_token=VEC,full_name="UnityEngine.Vector2",scope_assembly="UnityEngine.CoreModule")]
        if canonical or "type_references" in raw:
            refs = [r for r in raw["type_references"] if r["assembly"]==GAME and r["metadata_token"]==VEC]
        index = dict(classes=classes,type_references=refs)
        words = aot.audit_raycast_directions(index,core,VEC)
        self.assertEqual(words,{"addition":(0,1),"up":(0,0x3f800000),"down":(0,0xbf800000),"left":(0xbf800000,0),"right":(0x3f800000,0)})
        bindings = {}
        for owner, name, offset, size in (
                ("0x02000a19","colliders",0,4),("0x02000a1c","default",0,4),("0x02000a1b","size",8,16)):
            row = next(c for c in classes if c["assembly"]==GAME and c["metadata_token"]==owner)
            f = next(c for c in row["field_metadata"] if c["name"]==name)
            bindings[f["metadata_token"]] = dict(owner=owner_names[owner],owner_token=owner,symbol=owner_names[owner]+"::"+name,
                                                 object_size=size,offset=offset,signature_hex=f["signature_hex"])
        roots = [0x06003d47,0x06003d48]
        records = [game[t] for t in roots]
        broken = copy.deepcopy(records[0])
        broken["instructions"][3]["operand"]["declaring_type_token"] = "0x020009db" # Same short name, wrong nested type.
        with self.assertRaisesRegex(aot.Unsupported,"immediately read exact ColliderProperties"):
            aot.emit_c({roots[0]:broken},[roots[0]],fields=bindings,ref_types=owner_names,
                external_types={VEC:"UnityEngine.Vector2"},value_types={VEC:8},vector2_math=VEC,raycast_geometry=words)
        original = game[0x06003dae]
        operands = {aot.raycast_vector2_direction(i.get("operand")):i["operand"] for i in original["instructions"]
                    if aot.raycast_vector2_direction(i.get("operand"))}
        for pos,name in enumerate(("left","right","up","down")):
            token = 0x0600ff00+pos
            records.append(dict(assembly=GAME,metadata_token=f"0x{token:08x}",type="Fixture",name=name,
                                body_status="decoded",exception_handlers=[],signature_hex="0000112d",
                                instructions=[dict(opcode="call",operand=operands[name],offset=0),
                                              dict(opcode="ret",operand=None,offset=1)]))
            roots.append(token)
        root_add = 0x0600ff04
        original_add = next(i["operand"] for i in original["instructions"]
                            if aot.raycast_vector2_addition(i.get("operand")))
        records.append(dict(assembly=GAME,metadata_token=f"0x{root_add:08x}",type="Fixture",name="add",
                            signature_hex="0002112d112d112d",body_status="decoded",exception_handlers=[],
                            instructions=[dict(opcode=op,operand=operand,offset=i) for i,(op,operand) in enumerate(
                                (("ldarg.0",None),("ldarg.1",None),("call",original_add),("ret",None)))]))
        roots.append(root_add)
        records += [core[t] for t in (0x060016ce,0x060016fc,0x060016ea,*[v[1] for v in aot.RAYCAST_DIRECTIONS.values()])]
        layout = dict(assembly=GAME,fields=bindings,ref_types=owner_names,external_types={VEC:"UnityEngine.Vector2"},
                      value_types={VEC:8},unity_vector2_math=True,raycast_geometry=True)
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work/"types.json").write_text(json.dumps(index))
            (work/"layout.json").write_text(json.dumps(layout))
            (work/"methods.jsonl").write_text("".join(json.dumps(r)+"\n" for r in records))
            subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/"builder_cli.py"),"cuphead","arm11-aot",
                            str(work/"methods.jsonl"),"--type-index",str(work/"types.json"),"--layout",str(work/"layout.json"),
                            "--cc",cc,"--output",str(work/"geometry.o"),
                            *[x for t in roots for x in ("--method",hex(t))]],check=True)
            (work/"main.c").write_text("""
#include <stdint.h>
#include "cuphead_object_arena.h"
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
typedef struct {uint32_t x,y;} Vec;
extern float cup_aot_06003d47(unsigned char *),cup_aot_06003d48(unsigned char *);
extern Vec cup_aot_0600ff00(void),cup_aot_0600ff01(void),cup_aot_0600ff02(void),cup_aot_0600ff03(void);
extern Vec cup_aot_0600ff04(Vec,Vec);
static _Alignas(8) unsigned char arena[256];
static uint32_t bits(float f) {union {float f;uint32_t u;} v = {.f=f}; return v.u;}
int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *manager=cup_rt_new(0x02000a19u,4), *group=cup_rt_new(0x02000a1cu,4);
    unsigned char *props=cup_rt_new(0x02000a1bu,16);
    CHECK(manager && group && props && cup_rt_store_ref(manager,group,0x02000a1cu)
          && cup_rt_store_ref(group,props,0x02000a1bu));
    uint32_t *words=(uint32_t *)props;
    words[0]=0x41100000u; words[1]=0x41200000u;
    words[2]=0x80000000u; words[3]=0x40500000u;
    CHECK(bits(cup_aot_06003d47(manager))==0x80000000u && bits(cup_aot_06003d48(manager))==0x40500000u);
    Vec left=cup_aot_0600ff00(),right=cup_aot_0600ff01(),up=cup_aot_0600ff02(),down=cup_aot_0600ff03();
    CHECK(left.x==0xbf800000u && left.y==0 && right.x==0x3f800000u && right.y==0);
    CHECK(up.x==0 && up.y==0x3f800000u && down.x==0 && down.y==0xbf800000u);
    Vec mixed=cup_aot_0600ff04((Vec){0x4b800000u,0x80000000u},(Vec){0x3f800000u,0x80000000u});
    CHECK(mixed.x==0x4b800000u && mixed.y==0x80000000u);
    mixed=cup_aot_0600ff04((Vec){0x3f800000u,0xc0000000u},(Vec){0xbf800000u,0x3f800000u});
    CHECK(mixed.x==0 && mixed.y==0xbf800000u);
    return 0;
}
""")
            (work/"test.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-fno-sanitize=all","-nostdlib","-O2",f"-I{NATIVE}",
                            f"-Wl,-e,main,-T,{work/'test.ld'}",str(work/"geometry.o"),str(work/"main.c"),
                            str(NATIVE/"cuphead_object_arena.c"),"-o",str(work/"test.elf")],check=True)
            arm.FixedTimeTests.run_elf(self,work/"test.elf")
