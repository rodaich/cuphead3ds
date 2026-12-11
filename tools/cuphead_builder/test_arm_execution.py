"""Execute synthetic AOT output under an ARM1176 CPU emulator."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest

import cuphead_arm11_aot as aot
from test_arm_object import fixture_source
from test_reference_ops import REFS


def harness_source(methods):
    prototypes = "\n".join(aot.declaration(token, aot.signature(method, ref_types=REFS)) + ";"
                           for token, method in methods.items())
    return "typedef unsigned int u32;\n" + prototypes + r"""
u32 cup_rt_typeof(const unsigned char *object) {
    return object ? (*object == 1 ? 0x02000001u : *object == 3 ? 0x02000003u : 0x02000002u) : 0;
}
int run(void) {
    unsigned char good = 1, bad = 2, derived = 3;
    union {float f; u32 bits;} negzero = {.f = cup_aot_06000012(0.0f)};
    if (cup_aot_06000001(0xfffffff9u, 3u) != 0xfffffffeu) return 1;
    if (cup_aot_06000002(0xffffffffu, 3u) != 0x55555555u) return 2;
    if (cup_aot_06000003(0xfffffff9u, 3u) != 0xffffffffu) return 3;
    if (cup_aot_06000004(0xffffffffu, 3u) != 0u) return 4;
    if (cup_aot_06000005(0xffffffffu, 2u) != 1u) return 5;
    if (cup_aot_06000006(0u, 1u) != 0xffffffffu) return 6;
    if (cup_aot_06000007(0x80000000u, 2u) != 0u) return 7;
    if (cup_aot_06000008(1u, 33u) != 2u) return 8;
    if (cup_aot_06000009(0x12348180u) != 0xffffff80u) return 9;
    if (cup_aot_0600000a(0x12348180u) != 0x80u) return 10;
    if (cup_aot_0600000b(0x12348180u) != 0xffff8180u) return 11;
    if (cup_aot_0600000c(0x12348180u) != 0x8180u) return 12;
    if (cup_aot_0600000d(0x12348180u) != 0x12348180u) return 13;
    if (cup_aot_0600000e(0x12348180u) != 0x12348180u) return 14;
    if (cup_aot_0600000f(1.5f, 2.0f) != 3.5f) return 15;
    if (cup_aot_06000010(1.5f, 2.0f) != -0.5f) return 16;
    if (cup_aot_06000011(1.5f, 2.0f) != 3.0f) return 17;
    if (negzero.bits != 0x80000000u) return 18;
    if (cup_aot_06000013(&good) != &good || cup_aot_06000013(0)) return 19;
    if (!cup_aot_06000014(&good, &good) || cup_aot_06000014(&good, &bad) ||
        !cup_aot_06000014(0, 0)) return 20;
    if (cup_aot_06000015(&good) != &good || cup_aot_06000015(&bad) ||
        cup_aot_06000015(0)) return 21;
    if (cup_aot_06000016(0) != 10 || cup_aot_06000016(1) != 20 ||
        cup_aot_06000016(2) != 10 || cup_aot_06000016(3) != 99 ||
        cup_aot_06000016(0xffffffffu) != 99) return 22;
    if (cup_aot_06000017(&good) != &good || cup_aot_06000017(0)) return 23;
    if (cup_aot_06000018(1u, 7u) != 7u) return 24;
    if (cup_aot_06000019(0xfffffffdu) != -3.0f) return 25;
    if (cup_aot_0600001a(-3.75f) != 0xfffffffdu) return 26;
    if (cup_aot_0600001b(4294967040.0f) != 0xffffff00u) return 27;
    if (cup_aot_0600001c(0x7ffffffeu, 1u) != 0x7fffffffu) return 28;
    if (cup_aot_0600001d(0x80000001u, 1u) != 0x80000000u) return 29;
    if (cup_aot_0600001e(0xfffffffdu, 7u) != 0xffffffebu) return 30;
    if (cup_aot_0600001f(0xfffffffeu, 1u) != 0xffffffffu) return 31;
    if (cup_aot_06000020(0xffffffffu, 1u) != 0xfffffffeu) return 32;
    if (cup_aot_06000021(0xffffu, 0x10001u) != 0xffffffffu) return 33;
    if (cup_aot_06000022(&good) != 7u) return 34;
    if (cup_aot_06000024(&good) != 2u || cup_aot_06000024(&derived) != 7u) return 35;
    return 0;
}
"""


class ArmExecutionTests(unittest.TestCase):
    def test_harness_on_host(self):
        methods, source = fixture_source()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "generated.c").write_text(source)
            (root / "harness.c").write_text(harness_source(methods) + "\nint main(void) { return run(); }\n")
            subprocess.run(["cc", "-std=c11", "-O2", "-fno-fast-math", "-Wall", "-Wextra",
                            "-Werror", str(root/"generated.c"), str(root/"harness.c"),
                            "-o", str(root/"test")], check=True)
            self.assertEqual(subprocess.run([str(root/"test")]).returncode, 0)

    def test_arm1176_execution(self):
        compiler = shlex.split(os.environ.get("ARM_CC", "arm-none-eabi-gcc"))
        emulator = os.environ.get("ARM_QEMU", "qemu-arm")
        if not compiler or not shutil.which(compiler[0]) or not shutil.which(emulator):
            if "ARM_QEMU" in os.environ:
                self.fail("Explicit ARM execution tools are unavailable")
            self.skipTest("ARM cross-compiler or QEMU is not installed")

        methods, source = fixture_source()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            generated, harness, start, exe = [root / f for f in
                                             ("generated.o", "harness.o", "start.S", "test.elf")]
            aot.compile_object(source, generated, compiler)
            # The ARM Linux EABI exit syscall is just a test harness; no
            # application, console runtime or proprietary asset is linked.
            aot.compile_object(harness_source(methods), harness, compiler)
            start.write_text(".text\n.arm\n.global _start\n.type _start,%function\n"
                             "_start:\n bl run\n mov r7,#1\n svc #0\n b .\n"
                             '.section .note.GNU-stack,"",%progbits\n')
            subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard",
                            "-mfpu=vfp", "-nostdlib", "-static", "-Wl,-Ttext=0x10000",
                            "-Wl,-e,_start", str(start), str(generated), str(harness),
                            "-lgcc", "-o", str(exe)], check=True)
            result = subprocess.run([emulator, "-cpu", "arm1176", str(exe)], timeout=30)
            self.assertEqual(result.returncode, 0,
                             f"ARM1176 test failed (fixture index {result.returncode})")
            print("ARM1176 execution: all 38 synthetic functions returned expected results")


if __name__ == "__main__":
    unittest.main()
