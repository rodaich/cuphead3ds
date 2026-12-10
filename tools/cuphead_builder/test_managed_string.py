"""Exact UTF-16 literal transport on the native arena."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as arm
    from .cuphead_arm11_aot import Unsupported, compile_object, emit_c
except ImportError:
    import test_cuphead_fixed_time as arm
    from cuphead_arm11_aot import Unsupported, compile_object, emit_c

NATIVE = Path(__file__).resolve().with_name("native")
SOURCES = tuple(str(NATIVE / n) for n in ("cuphead_managed_string_test.c",
                                         "cuphead_managed_string.c", "cuphead_object_arena.c"))


class ManagedStringTests(unittest.TestCase):
    def test_native_interning(self):
        if not shutil.which("cc"):
            self.skipTest("C compiler unavailable")
        with tempfile.TemporaryDirectory() as temp:
            exe = Path(temp)/("test.exe" if os.name == "nt" else "test")
            subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                            *SOURCES, "-o", str(exe)], check=True)
            self.assertEqual(subprocess.run([str(exe)], timeout=10).returncode, 0)

    def test_native_interning_arm11(self):
        cc = os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            ld = root/"entry.ld"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            elf = root/"test.elf"
            subprocess.run([*shlex.split(cc), "-march=armv6k", "-marm", "-mfloat-abi=hard",
                            "-mfpu=vfp", "-ffreestanding", "-nostdlib", "-O2", "-Wall",
                            "-Wextra", "-Werror", f"-Wl,-e,main,-T,{ld}",
                            *SOURCES, "-o", str(elf)], check=True)
            arm.FixedTimeTests.run_elf(self, elf)


    def test_generated_literal_preserves_exact_utf16_and_identity_on_arm11(self):
        def record(text):
            return {"signature_hex": "00000e", "body_status": "decoded", "exception_handlers": [],
                    "local_signature_hex": "07010e",
                    "instructions": [{"offset": 0, "opcode": "ldstr", "operand": {"kind": "string", "value": text}},
                                     {"offset": 1, "opcode": "stloc.0"}, {"offset": 2, "opcode": "ldloc.0"},
                                     {"offset": 3, "opcode": "ret"}]}
        roots = {0x06000001: record("A\0\U0001f3a4\ud800"),
                 0x06000002: record("A\0\U0001f3a4\ud800"), 0x06000003: record("")}
        with self.assertRaises(Unsupported):
            emit_c(roots, list(roots))
        generated = emit_c(roots, list(roots), managed_strings=True)
        self.assertIn("0xd83cu, 0xdfa4u, 0xd800u", generated)
        cc = os.getenv("ARM11_CC")
        if not cc:
            return
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            compiler = shlex.split(cc)
            compile_object(generated, root/"code.o", compiler)
            (root/"entry.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            (root/"main.c").write_text("""
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
extern unsigned char *cup_aot_06000001(void), *cup_aot_06000002(void), *cup_aot_06000003(void);
static _Alignas(8) unsigned char storage[256];
int main(void) {
    if (!cup_rt_bind_arena(storage,sizeof(storage))) return 1;
    unsigned char *p = cup_aot_06000001();
    uint32_t n;
    uint16_t unit;
    if (!p || p != cup_aot_06000002() || !cup_rt_string_length(p,&n) || n != 5) return 2;
    if (!cup_rt_string_char_at(p,1,&unit) || unit != 0) return 3;
    if (!cup_rt_string_char_at(p,2,&unit) || unit != 0xd83c) return 4;
    if (!cup_rt_string_char_at(p,4,&unit) || unit != 0xd800) return 5;
    unsigned char *empty = cup_aot_06000003();
    if (!empty || empty == p || !cup_rt_string_length(empty,&n) || n != 0) return 6;
    return 0;
}
""")
            elf = root/"test.elf"
            subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                            "-ffreestanding", "-nostdlib", "-O2", "-Wall", "-Wextra", "-Werror",
                            f"-Wl,-e,main,-T,{root/'entry.ld'}", "-I", str(NATIVE), str(root/"code.o"),
                            str(root/"main.c"), *SOURCES[1:], "-o", str(elf)], check=True)
            arm.FixedTimeTests.run_elf(self, elf)
