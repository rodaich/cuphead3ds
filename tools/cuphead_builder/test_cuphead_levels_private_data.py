"""Compile a synthetic receipt-matched data unit and check fresh native clones."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

try:
    from . import cuphead_levels_private_data as data
    from . import test_cuphead_fixed_time as arm
except ImportError:
    from tools.cuphead_builder import cuphead_levels_private_data as data
    import test_cuphead_fixed_time as arm


NATIVE=Path(__file__).with_name("native")
DIGESTS={"runtime":"a"*64,"game":"b"*64,"corlib":"c"*64}
WORDS=tuple([1,1]+list(range(2,68))+[0x80000000,0xffffffff])
CHECK=r"""
#include "cuphead_levels_values.h"
#include "cuphead_object_arena.h"

static _Alignas(8) unsigned char arena[704], tiny[64], second[352];

static unsigned read32(const unsigned char *p)
{
    uint32_t v=0;
    for (unsigned i=0;i<4;++i)
        v |= (uint32_t)p[i] << (8*i);
    return v;
}
int main(void)
{
    if (cup_levels_clone_bound() || !cup_rt_bind_arena(arena,sizeof arena))
        return 1;
    unsigned char *a=cup_levels_clone_bound();
    unsigned char *b=cup_levels_clone_bound();
    if (!a || !b || a==b || cup_rt_typeof(a)!=CUP_LEVELS_ARRAY_TAG
        || cup_rt_typeof(b)!=CUP_LEVELS_ARRAY_TAG)
        return 2;
    for (unsigned i=0;i<CUP_LEVELS_ARRAY_COUNT;++i)
        if (read32(cup_rt_array_element(a,CUP_LEVELS_ARRAY_TAG,i))!=cup_levels_verified_source[i]
            || read32(cup_rt_array_element(b,CUP_LEVELS_ARRAY_TAG,i))!=cup_levels_verified_source[i])
            return 3;
    unsigned char *first=cup_rt_array_element(a,CUP_LEVELS_ARRAY_TAG,0);
    first[0]=3;
    if (read32(first)!=3 || read32(cup_rt_array_element(b,CUP_LEVELS_ARRAY_TAG,0))!=1
        || cup_rt_array_element(a,CUP_LEVELS_ARRAY_TAG,CUP_LEVELS_ARRAY_COUNT))
        return 4;
    if (!cup_rt_bind_arena(tiny,sizeof tiny) || cup_levels_clone_bound()
        || !cup_rt_bind_arena(second,sizeof second))
        return 5;
    unsigned char *r=cup_levels_clone_bound();
    if (!r || read32(cup_rt_array_element(r,CUP_LEVELS_ARRAY_TAG,0))!=1
        || cup_rt_array_element(a,CUP_LEVELS_ARRAY_TAG,0))
        return 6;
    return 0;
}
"""


class LevelsPrivateDataTests(unittest.TestCase):
    def receipt(self):
        return data.receipt_record(DIGESTS,WORDS,"v2.0.50727")

    def test_mismatched_exact_source_jit_receipt_never_supplies_values(self):
        valid = self.receipt()
        for k,v in {"count":True,"cloned_exact_enum_arrays":1,"framework":"unknown",
                    "schema":"bad","ordered_data_sha256":"0"*64}.items():
            with self.subTest(k=k),self.assertRaises(ValueError):
                data.render_source({**valid,k:v},DIGESTS,WORDS)
        for source in DIGESTS:
            with self.subTest(source=source),self.assertRaises(ValueError):
                data.render_source(valid,{**DIGESTS,source:"0"*64},WORDS)
        with self.assertRaises(ValueError):
            data.render_source(valid,DIGESTS,WORDS[:-1]+(0xfffffffe,))
        with self.assertRaises(ValueError):
            data.render_source(valid,DIGESTS,WORDS[::-1])

    def test_exclusive_private_generated_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"levels-private.c"
            data.exclusive_write(out,data.render_source(self.receipt(),DIGESTS,WORDS))
            self.assertIn(b"DO NOT DISTRIBUTE",out.read_bytes().upper())
            with self.assertRaises(FileExistsError):
                data.exclusive_write(out,b"no replacement")
            if os.name!="nt":
                self.assertEqual(out.stat().st_mode&0o077,0)

    def build(self,tmp,compiler,flags,exe):
        main=Path(tmp)/"check.c"
        source=Path(tmp)/"private-data.c"
        data.exclusive_write(source,data.render_source(self.receipt(),DIGESTS,WORDS))
        main.write_text(CHECK,encoding="ascii")
        subprocess.run([*compiler,*flags,"-O2",f"-I{NATIVE}",str(main),str(source),
                        str(NATIVE/"cuphead_levels_values.c"),str(NATIVE/"cuphead_object_arena.c"),
                        "-o",str(exe)],check=True)

    def test_real_native_clone_on_host(self):
        cc=shutil.which("gcc") or shutil.which("clang")
        if not cc or os.name=="nt":
            self.skipTest("requires a Unix native C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/"check"
            self.build(tmp,[cc],["-std=c11","-Wall","-Wextra","-Werror","-fsanitize=undefined"],exe)
            subprocess.run([str(exe)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_real_native_clone_on_arm11(self):
        with tempfile.TemporaryDirectory() as tmp:
            ld=Path(tmp)/"script.ld"
            elf=Path(tmp)/"check.elf"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            self.build(tmp,shlex.split(os.environ["ARM11_CC"]),
                       ["-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                        "-ffreestanding","-nostdlib",f"-Wl,-e,main,-T,{ld}"],elf)
            arm.FixedTimeTests.run_elf(self,elf)
