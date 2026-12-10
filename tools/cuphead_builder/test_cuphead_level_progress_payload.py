"""Original coin/progress storage, without loading or writing real saves."""
import os
from pathlib import Path
import shlex
import struct
import subprocess
import tempfile
import unittest

try:
    from . import cuphead_level_progress_payload as p, cuphead_arm11_aot as aot
    from . import test_cuphead_fixed_time as arm
    from .cuphead_collision_layout import Metadata
    from .cuphead_playerdata_save_index_proof import body
except ImportError:
    import cuphead_level_progress_payload as p
    import cuphead_arm11_aot as aot
    import test_cuphead_fixed_time as arm
    from cuphead_collision_layout import Metadata
    from cuphead_playerdata_save_index_proof import body


class LevelProgressPayloadTests(unittest.TestCase):
    def test_wrong_field_order_cannot_enroll(self):
        with self.assertRaisesRegex(p.ProgressLayoutError, "field_order_changed"):
            p.pack(0x413, [], self.fail)

    @unittest.skipUnless(all(os.getenv(k) for k in (
        "CUPHEAD_ORIGINAL_GAME_ASSEMBLY","CUPHEAD_PRIVATE_AUDIT","ARM11_CC")),
        "needs untouched assemblies and ARM11 fixture")
    def test_exact_linked_records_and_original_constructors(self):
        try:
            audit = Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
            methods = aot.read_methods(audit,p.GAME)
            md = Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
            try:
                tables = md.game.net.mdtables
                proof = p.prove_progress_payloads(md,tables)
                roots, times = [], []
                raws = p.rows(tables,"MethodDef")
                for _,mrid,sig,_ in p.SPECS.values():
                    tok = 0x06000000+mrid
                    roots.append(tok)
                    raw = body(md.game,methods[tok],raws[mrid-1],p.GAME,".ctor",sig)
                    if mrid == 0xf12:
                        for before, after in zip(raw,raw[1:]):
                            if (before.opcode.name=="ldc.r4" and after.opcode.name=="stfld"
                                    and getattr(after.operand,"value",None)==0x0400182c):
                                times.append(struct.unpack("<I",before.get_bytes()[1:])[0])
                if len(times)!=1 or proof["object_sizes"]!={"0x02000413":12,"0x02000419":28}:
                    self.fail("level_progress_original_shape_changed")
                refs = {f"0x{0x02000000+r:08x}":spec[0] for r,spec in p.SPECS.items()}
                enums = {f"0x{0x02000000+r:08x}":"08" for r in p.ENUMS}
                src = aot.emit_c(methods,roots,fields=proof["fields"],ref_types=refs,enum32=enums,
                                 factories=roots,object_sizes=proof["object_sizes"])
            finally:
                md.close()
            self.run_linked(src,times[0])
        except Exception:
            self.fail("level_progress_original_arm11_execution_unverified")

    def run_linked(self, source, time_bits):
        cc = shlex.split(os.environ["ARM11_CC"])
        native = Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            obj, script, main, exe = [tmp/x for x in ("record.o","link.ld","main.c","test.elf")]
            aot.compile_object(source,obj,cc)
            script.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            main.write_text(r"""
#include "cuphead_object_arena.h"
extern unsigned char *cup_new_06000f08(void), *cup_new_06000f12(uint32_t);
static _Alignas(8) unsigned char arena[256];
static uint32_t word(const unsigned char *p) {
    return (uint32_t)p[0] | ((uint32_t)p[1]<<8) | ((uint32_t)p[2]<<16) | ((uint32_t)p[3]<<24);
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *coin = cup_new_06000f08();
    if (!cup_rt_matches_payload(coin,0x02000413u,12)) return 2;
    for (unsigned i=0;i<12;++i) if (coin[i]) return 3;
    unsigned char *progress = cup_new_06000f12(0x87654321u);
    if (!cup_rt_matches_payload(progress,0x02000419u,28)) return 4;
    if (word(progress)!=0x87654321u || word(progress+16)!=@time@) return 5;
    for (unsigned i=4;i<28;++i)
        if ((i<16 || i>=20) && progress[i]) return 6;
    return 0;
}
""".replace("@time@",f"0x{time_bits:08x}u"),encoding="ascii")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{script}",
                            str(main),str(obj),str(native/"cuphead_object_arena.c"),"-o",str(exe)],
                           capture_output=True,check=True)
            arm.FixedTimeTests.run_elf(self,exe)
