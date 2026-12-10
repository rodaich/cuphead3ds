"""Validate PlayerData child ARM32 layouts without accessing save files."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import cuphead_playerdata_child_layout as child, cuphead_arm11_aot as aot
    from .cuphead_playerdata_save_index_proof import body
    from . import test_cuphead_fixed_time as arm
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_playerdata_child_layout as child
    import cuphead_arm11_aot as aot
    from cuphead_playerdata_save_index_proof import body
    import test_cuphead_fixed_time as arm
    from cuphead_collision_layout import Metadata


class ChildLayoutTests(unittest.TestCase):
    def test_class_reference_slots_and_abi_alignment(self):
        rows = [("0x04001830","dummy",bytes.fromhex("0608")),
                ("0x04001831","playerOne",bytes.fromhex("0612906c")),
                ("0x04001832","playerTwo",bytes.fromhex("0612906c"))]
        size, fields, refs = child.payload(0x41a, rows, self.fail)
        self.assertEqual(size,12)
        self.assertEqual([f["offset"] for f in fields.values()], [0,4,8])
        self.assertEqual(refs,{"0x04001831":"0x0200041b","0x04001832":"0x0200041b"})
        rows[2] = (rows[2][0],rows[2][1],bytes.fromhex("0612906d"))
        with self.assertRaisesRegex(child.ChildLayoutError,"field_order_changed"):
            child.payload(0x41a, rows, self.fail)

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "needs untouched linked original assemblies")
    def test_raw_child_types_and_constructor_ownership(self):
        md = Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            proof = child.prove_playerdata_child_layouts(md,md.game.net.mdtables)
        finally:
            md.close()
        self.assertEqual(proof["object_sizes"],
                         {"0x0200040e":8,"0x0200040f":20,"0x0200041a":12,"0x0200041b":8})
        self.assertEqual(len(proof["reference_slots"]),4)
        self.assertEqual(len(proof["fields"]),15)


    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and
                         os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("ARM11_CC"),
                         "needs original linked constructor bodies, GNU ARM and Unicorn")
    def test_original_loadout_and_stat_constructors_execute_on_arm11(self):
        try:
            audit = Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
            methods = aot.read_methods(audit, child.GAME)
            md = Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
            try:
                tables = md.game.net.mdtables
                proof = child.prove_playerdata_child_layouts(md,tables)
                refs = {f"0x{0x02000000+r:08x}":t[0] for r,t in child.TYPES.items()}
                enums = {f"0x{0x02000000+r:08x}":"08" for r in child.ENUMS}
                roots = [0x06000ee2,0x06000f13]
                rows = child.rows(tables,"MethodDef")
                original_values = {}
                for _, rid, _ in child.TYPES.values():
                    tok = 0x06000000+rid
                    b = body(md.game,methods[tok],rows[rid-1],child.GAME,".ctor","200001")
                    if tok==0x06000ee5:
                        original_values = {int(b[i+1].operand.value):int(x.operand)
                                           for i,x in enumerate(b[:-1])
                                           if x.opcode.name=="ldc.i4" and b[i+1].opcode.name=="stfld"}
                if len(original_values)!=4:
                    self.fail("original_child_constructor_expected_writes_changed")
                source = aot.emit_c(methods,roots,fields=proof["fields"],enum32=enums,
                                    ref_types=refs,factories=roots,object_sizes=proof["object_sizes"],
                                    arena_ref_writes=True)
            finally:
                md.close()
            self.run_original_constructors(source,proof["fields"],original_values)
        except Exception:
            self.fail("original_child_arm11_constructor_not_verified")

    def run_original_constructors(self, source, fields, original_values):
        cc = shlex.split(os.environ["ARM11_CC"])
        native = Path(__file__).with_name("native")
        exact_writes = "\n".join(
            f"if (read32(a+{fields[f'0x{token:08x}']['offset']}) != 0x{value & 0xffffffff:08x}u || "
            f"read32(b+{fields[f'0x{token:08x}']['offset']}) != 0x{value & 0xffffffff:08x}u) return 5;"
            for token,value in original_values.items())
        with tempfile.TemporaryDirectory() as work:
            work=Path(work)
            obj, main, script, elf = [work/name for name in ("original.o","main.c","fixture.ld","test.elf")]
            aot.compile_object(source,obj,cc)
            script.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            main.write_text(r"""
#include <stdint.h>
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char arena[512];
extern unsigned char *cup_new_06000ee2(void), *cup_new_06000f13(void);
static uint32_t read32(const unsigned char *p) {
    return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
}
static unsigned char *ref(const unsigned char *p) { return (unsigned char *)(uintptr_t)read32(p); }
int main(void) {
    unsigned char *root, *a, *b;
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    root=cup_new_06000ee2();
    if (!cup_rt_matches_payload(root,0x0200040eu,8)) return 2;
    a=ref(root); b=ref(root+4);
    if (a==b || !cup_rt_matches_payload(a,0x0200040fu,20) ||
        !cup_rt_matches_payload(b,0x0200040fu,20)) return 3;
    if (read32(a+16) || read32(b+16)) return 4;
""" + exact_writes + r"""
    root=cup_new_06000f13();
    if (!cup_rt_matches_payload(root,0x0200041au,12) || read32(root)) return 6;
    a=ref(root+4); b=ref(root+8);
    if (a==b || !cup_rt_matches_payload(a,0x0200041bu,8) ||
        !cup_rt_matches_payload(b,0x0200041bu,8)) return 7;
    if (read32(a) || read32(a+4) || read32(b) || read32(b+4)) return 8;
    return 0;
}
""",encoding="ascii")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{script}",
                            str(main),str(obj),str(native/"cuphead_object_arena.c"),"-o",str(elf)],
                           capture_output=True,check=True)
            arm.FixedTimeTests.run_elf(self,elf)

if __name__=="__main__":
    unittest.main()
