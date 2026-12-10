"""Independent CIL switch control-flow regression tests."""
import importlib
import os
from pathlib import Path
import subprocess
import shlex
import shutil
import tempfile
import unittest

aot = importlib.import_module(os.environ.get("AOT_MODULE", "cuphead_arm11_aot"))
TOKEN = 0x06000001


def switch_fixture(table=None, signature="00010808"):
    # Nonuniform offsets intentionally distinguish IL addresses from indices.
    ops = [(0, "ldarg.0", None), (1, "switch", [20, 30, 20] if table is None else table),
           (14, "ldc.i4", 99), (19, "ret", None), (20, "ldc.i4", 10), (25, "ret", None),
           (30, "ldc.i4", 20), (35, "ret", None)]
    return {"body_status": "decoded", "exception_handlers": [], "signature_hex": signature,
            "instructions": [{"offset": offset, "opcode": op, "operand": operand}
                             for offset, op, operand in ops]}


class SwitchOps(unittest.TestCase):
    def test_switch_default_and_duplicate_targets(self):
        c = aot.emit_c({TOKEN: switch_fixture()}, [TOKEN])
        main = """
int main(void) {
    return cup_aot_06000001(0) != 10 ||
           cup_aot_06000001(1) != 20 ||
           cup_aot_06000001(2) != 10 ||
           cup_aot_06000001(3) != 99 ||
           cup_aot_06000001(0xffffffffu) != 99;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            source, exe = Path(tmp)/"fixture.c", Path(tmp)/"fixture"
            source.write_text(c + main)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                            str(source), "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True)

    def test_switch_arm_execution(self):
        compiler = shlex.split(os.environ.get("ARM_CC", "arm-none-eabi-gcc"))
        emulator = os.environ.get("ARM_QEMU", "qemu-arm")
        if not compiler or not shutil.which(compiler[0]) or not shutil.which(emulator):
            if "ARM_QEMU" in os.environ:
                self.fail("Required ARM execution tools unavailable")
            self.skipTest("ARM execution tools are not installed")
        source = aot.emit_c({TOKEN: switch_fixture()}, [TOKEN])
        source += """
int run(void) {
    return cup_aot_06000001(0) != 10 || cup_aot_06000001(1) != 20 ||
           cup_aot_06000001(2) != 10 || cup_aot_06000001(3) != 99 ||
           cup_aot_06000001(0xffffffffu) != 99;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            obj, start, exe = root/"test.o", root/"start.S", root/"test.elf"
            aot.compile_object(source, obj, compiler)
            start.write_text(".text\n.arm\n.global _start\n.type _start,%function\n"
                             "_start:\n bl run\n mov r7,#1\n svc #0\n b .\n"
                             '.section .note.GNU-stack,"",%progbits\n')
            subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard",
                            "-mfpu=vfp", "-nostdlib", "-static", "-Wl,-Ttext=0x10000",
                            "-Wl,-e,_start", str(start), str(obj), "-lgcc", "-o", str(exe)], check=True)
            subprocess.run([emulator, "-cpu", "arm1176", str(exe)], check=True, timeout=30)

    def test_reject_bad_target_tables(self):
        for table in ([999], [True], ["20"], "20", [20]*4097):
            with self.subTest(table_type=type(table).__name__):
                with self.assertRaises(aot.Unsupported):
                    aot.emit_c({TOKEN: switch_fixture(table)}, [TOKEN])

    def test_reject_float_selector(self):
        with self.assertRaises(aot.Unsupported):
            aot.emit_c({TOKEN: switch_fixture(signature="0001080c")}, [TOKEN])

    def test_empty_switch_falls_through(self):
        method = switch_fixture([])
        method["instructions"] = method["instructions"][:4]
        c = aot.emit_c({TOKEN: method}, [TOKEN])
        self.assertIn("default: break;", c)

    def test_reject_inconsistent_stack_merge(self):
        method = switch_fixture([20])
        method["instructions"] = [
            {"offset": 0, "opcode": "ldarg.0"},
            {"offset": 1, "opcode": "switch", "operand": [20]},
            {"offset": 14, "opcode": "ldc.i4.0"},
            {"offset": 15, "opcode": "br", "operand": 20},
            {"offset": 20, "opcode": "ldc.i4.1"},
            {"offset": 21, "opcode": "ret"},
        ]
        with self.assertRaises(aot.Unsupported):
            aot.emit_c({TOKEN: method}, [TOKEN])


if __name__ == "__main__":
    unittest.main()
