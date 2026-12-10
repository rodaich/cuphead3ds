"""Original Bounds constructors and side accessors through the ARM11 builder."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as arm
    from .cuphead_arm11_aot import BOUNDS_ABI as ABI, BOUNDS_INIT_FIELDS, BOUNDS_CTORS, BOUNDS_ACCESSORS, bounds_member, read_methods
except ImportError:
    import test_cuphead_fixed_time as arm
    from cuphead_arm11_aot import BOUNDS_ABI as ABI, BOUNDS_INIT_FIELDS, BOUNDS_CTORS, BOUNDS_ACCESSORS, bounds_member, read_methods


GAME = "Assembly-CSharp.dll"
NATIVE = Path(__file__).resolve().with_name("native")
CTOR = dict(kind="metadata_token", table="MemberRef", rid=0x7d8, signature_hex="200001",
            scope_assembly="mscorlib", scope_public_key_token="b77a5c561934e089",
            declaring_symbol="System.Collections.Generic.Dictionary`2::.ctor",
            owner_type_spec_hex=ABI["spec"])


class BoundsSetupTests(unittest.TestCase):
    def test_constructor_requires_exact_closed_dictionary(self):
        self.assertEqual(bounds_member(CTOR), ".ctor")
        self.assertIsNone(bounds_member(dict(CTOR, owner_type_spec_hex=ABI["spec"][:-2]+"2d")))
        self.assertIsNone(bounds_member(dict(CTOR, rid=0x7d7)))
        self.assertIsNone(bounds_member(dict(CTOR, scope_public_key_token="")))

    def test_exact_original_constructors_and_accessors_on_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        wanted = {**BOUNDS_CTORS, **BOUNDS_ACCESSORS}
        bodies = read_methods(folder/"methods.jsonl", GAME)
        rows = []
        for token in wanted:
            row = bodies[token]
            # Supplement missing legacy scope, not the IL or actual member token.
            for i in row["instructions"]:
                if i["opcode"] == "newobj":
                    op = i["operand"]
                    self.assertEqual((op["rid"],op["signature_hex"]), (CTOR["rid"],CTOR["signature_hex"]))
                    for k,v in CTOR.items():
                        op.setdefault(k,v)
            rows.append(row)
        classes = [row for row in json.loads((folder/"types.json").read_text())["classes"]
                   if row["assembly"] == GAME and row["metadata_token"] in (ABI["owner"],"0x02000495")]
        # Explicit independent native payload binding, not Unity object bytes.
        fields = {}
        bool_index = 16
        for name,(rid,sig) in BOUNDS_INIT_FIELDS.items():
            offset = 20 if name == "colliders" else bool_index if sig == "0602" else (rid-0x1c34)*4
            fields[f"0x04{rid:06x}"] = dict(owner="Bounds",owner_token=ABI["owner"],
                                         symbol=f"Bounds::{name}",signature_hex=sig,offset=offset,object_size=24)
            bool_index += sig == "0602"
        layout = dict(assembly=GAME,fields=fields,ref_types={ABI["owner"]:"Bounds"},
                      object_sizes={ABI["owner"]:24},arena_ref_writes=True,bounds_slots_setup=True)
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work/"methods.jsonl").write_text("".join(json.dumps(r)+"\n" for r in rows))
            (work/"types.json").write_text(json.dumps({"classes":classes}))
            (work/"layout.json").write_text(json.dumps(layout))
            cli = Path(__file__).resolve().parents[1] / "builder_cli.py"
            subprocess.run([sys.executable,str(cli),"cuphead","arm11-aot",str(work/"methods.jsonl"),
                            "--type-index",str(work/"types.json"),"--layout",str(work/"layout.json"),
                            "--cc",cc,"--output",str(work/"bounds.o"),
                            *[x for t in BOUNDS_CTORS for x in ("--factory",hex(t))],
                            *[x for t in BOUNDS_ACCESSORS for x in ("--method",hex(t))]],check=True)
            (work/"main.c").write_text("""
#include <stdint.h>
#include "cuphead_object_arena.h"
#include "cuphead_bounds_slots.h"
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
static _Alignas(8) unsigned char arena[2048];
extern unsigned char *cup_new_06001310(void);
extern unsigned char *cup_new_06001311(uint32_t,uint32_t,uint32_t,uint32_t);
extern uint32_t cup_aot_06001313(unsigned char *,uint32_t);
extern void cup_aot_06001314(unsigned char *,uint32_t,uint32_t);
extern uint32_t cup_aot_06001315(unsigned char *,uint32_t);
extern void cup_aot_06001316(unsigned char *,uint32_t,uint32_t);

static unsigned char *slots(unsigned char *x) {
    return (unsigned char *)(uintptr_t)((uint32_t)x[20] | ((uint32_t)x[21]<<8) |
                ((uint32_t)x[22]<<16) | ((uint32_t)x[23]<<24));
}
int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *a = cup_new_06001310(), *b = cup_new_06001311(12,234,3456,45678);
    const uint32_t extents[4]={12,234,3456,45678};
    CHECK(a && b && a != b && slots(a) != slots(b));
    CHECK(cup_rt_typeof(slots(a)) == CUP_BOUNDS_SLOTS_TAG && cup_rt_typeof(slots(b)) == CUP_BOUNDS_SLOTS_TAG);
    for (uint32_t i=0;i<4;++i) {
        uint32_t present=99;
        CHECK(cup_rt_bounds_slots_contains(slots(a),i,&present) && !present);
        CHECK(cup_rt_bounds_slots_contains(slots(b),i,&present) && !present);
        CHECK(cup_aot_06001313(a,i)==0 && cup_aot_06001313(b,i)==extents[i]);
        CHECK(cup_aot_06001315(a,i)==1 && cup_aot_06001315(b,i)==1);
        cup_aot_06001314(a,i,0xffffff00u+i);
        cup_aot_06001316(a,i,i&1);
    }
    for (uint32_t i=0;i<4;++i) {
        CHECK(cup_aot_06001313(a,i)==0xffffff00u+i && cup_aot_06001313(b,i)==extents[i]);
        CHECK(cup_aot_06001315(a,i)==(i&1) && cup_aot_06001315(b,i)==1);
    }
    CHECK(cup_aot_06001313(b,0xfffffff0u)==extents[3]);
    cup_aot_06001316(b,4,0);
    CHECK(cup_aot_06001315(b,3)==0 && cup_aot_06001315(b,5)==0 && cup_aot_06001315(b,2)==1);
    CHECK(cup_rt_bounds_slots_add(slots(a),0,0));
    uint32_t present=99;
    CHECK(cup_rt_bounds_slots_contains(slots(a),0,&present) && present);
    CHECK(cup_rt_bounds_slots_contains(slots(b),0,&present) && !present);
    return 0;
}
""")
            (work/"test.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-fno-sanitize=all","-nostdlib","-O2",f"-I{NATIVE}",
                            f"-Wl,-e,main,-T,{work/'test.ld'}",str(work/"bounds.o"),str(work/"main.c"),
                            *[str(NATIVE/n) for n in ("cuphead_bounds_slots.c","cuphead_object_arena.c",
                                                       "cuphead_unity_objects.c")],"-o",str(work/"test.elf")],check=True)
            arm.FixedTimeTests.run_elf(self,work/"test.elf")
