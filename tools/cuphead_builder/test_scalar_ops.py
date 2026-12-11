"""Synthetic arithmetic tests for the generic scalar CIL backend."""
import importlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

aot = importlib.import_module(os.environ.get("AOT_MODULE", "cuphead_arm11_aot"))
TOKEN = 0x06000001


def fixture(op, signature, nargs):
    ops = [f"ldarg.{i}" for i in range(nargs)] + [op, "ret"]
    return {"signature_hex": signature, "body_status": "decoded",
            "exception_handlers": [], "instructions": [
                {"offset": i, "opcode": opcode} for i, opcode in enumerate(ops)]}


class ScalarOps(unittest.TestCase):
    def check(self, op, signature, nargs, program, trap=False):
        source = aot.emit_c({TOKEN: fixture(op, signature, nargs)}, [TOKEN])
        with tempfile.TemporaryDirectory() as tmp:
            c, exe = Path(tmp)/"fixture.c", Path(tmp)/"fixture"
            c.write_text(source + "\nint main(void) { " + program + " }\n")
            subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                            "-fno-fast-math", str(c), "-o", str(exe)], check=True)
            result = subprocess.run([str(exe)])
            if trap:
                if os.name == "nt":
                    # Windows reports __builtin_trap as STATUS_ILLEGAL_INSTRUCTION.
                    self.assertEqual(result.returncode & 0xffffffff, 0xc000001d)
                else:
                    self.assertLess(result.returncode, 0)
            else:
                self.assertEqual(result.returncode, 0)

    def test_narrowing_conversions(self):
        for op, expected in (("conv.i1", "0xffffff80u"), ("conv.u1", "0x80u"),
                             ("conv.i2", "0xffff8180u"), ("conv.u2", "0x8180u"),
                             ("conv.i4", "0x12348180u"), ("conv.u4", "0x12348180u")):
            with self.subTest(op=op):
                self.check(op, "00010808", 1,
                           f"return cup_aot_06000001(0x12348180u) != {expected};")

    def test_float_binary(self):
        for op, expected in (("add", "3.5f"), ("sub", "-0.5f"), ("mul", "3.0f")):
            with self.subTest(op=op):
                self.check(op, "00020c0c0c", 2,
                           f"return cup_aot_06000001(1.5f, 2.0f) != {expected};")

    def test_float_negation(self):
        self.check("neg", "00010c0c", 1,
                   "union {float f; u32 bits;} v = {.f = cup_aot_06000001(0.0f)}; "
                   "return v.bits != 0x80000000u || cup_aot_06000001(2.5f) != -2.5f;")

    def test_signed_division_and_remainder(self):
        for op, results in (("div", ["0xfffffffeu", "0xfffffffeu", "2u", "0x80000000u"]),
                            ("rem", ["0xffffffffu", "1u", "0xffffffffu", "0u"])):
            with self.subTest(op=op):
                args = [("0xfffffff9u", "3u"), ("7u", "0xfffffffdu"),
                        ("0xfffffff9u", "0xfffffffdu"), ("0x80000000u", "1u")]
                checks = [f"cup_aot_06000001({a}, {b}) != {expected}"
                          for (a, b), expected in zip(args, results)]
                self.check(op, "0002080808", 2, "return " + " || ".join(checks) + ";")

    def test_unsigned_division_and_remainder(self):
        for op, expected in (("div.un", "0x55555555u"), ("rem.un", "0u")):
            with self.subTest(op=op):
                self.check(op, "0002080808", 2,
                           f"return cup_aot_06000001(0xffffffffu, 3u) != {expected};")

    def test_division_by_zero_traps(self):
        for op in ("div", "div.un", "rem", "rem.un"):
            with self.subTest(op=op):
                self.check(op, "0002080808", 2, "return cup_aot_06000001(7, 0);", trap=True)

    def test_signed_overflow_traps(self):
        for op in ("div", "rem"):
            with self.subTest(op=op):
                self.check(op, "0002080808", 2,
                           "return cup_aot_06000001(0x80000000u, 0xffffffffu);", trap=True)

    def test_signed_integer_to_binary32(self):
        self.check("conv.r4", "00010c08", 1,
                   "return cup_aot_06000001(0xfffffffdu) != -3.0f || "
                   "cup_aot_06000001(0x80000000u) != -2147483648.0f || "
                   "cup_aot_06000001(16777217u) != 16777216.0f;")

    def test_binary32_identity(self):
        self.check("conv.r4", "00010c0c", 1,
                   "union {float f; u32 b;} v = {.f = cup_aot_06000001(-0.0f)}; "
                   "return cup_aot_06000001(2.5f) != 2.5f || v.b != 0x80000000u;")

    def test_binary32_to_signed_integer(self):
        self.check("conv.i4", "0001080c", 1,
                   "return cup_aot_06000001(-3.75f) != 0xfffffffdu || "
                   "cup_aot_06000001(3.75f) != 3u || "
                   "cup_aot_06000001(-2147483648.0f) != 0x80000000u;")

    def test_binary32_to_unsigned_integer(self):
        self.check("conv.u4", "0001090c", 1,
                   "return cup_aot_06000001(-0.75f) != 0u || "
                   "cup_aot_06000001(3.75f) != 3u || "
                   "cup_aot_06000001(4294967040.0f) != 0xffffff00u;")

    def test_binary32_conversion_invalid_values_trap(self):
        for op, value in (("conv.i4", "2147483648.0f"), ("conv.i4", "-2147483904.0f"),
                          ("conv.u4", "-1.0f"), ("conv.u4", "4294967296.0f"),
                          ("conv.i4", "__builtin_nanf(\"\")"), ("conv.u4", "__builtin_inff()")):
            with self.subTest(op=op, value=value):
                self.check(op, "0001080c", 1, f"return cup_aot_06000001({value});", trap=True)

    def test_checked_integer_arithmetic(self):
        cases = {
            "add.ovf": [("0x7ffffffeu", "1u", "0x7fffffffu"), ("0xffffffffu", "2u", "1u"), ("0x80000000u", "0u", "0x80000000u")],
            "sub.ovf": [("0x80000001u", "1u", "0x80000000u"), ("0u", "1u", "0xffffffffu")],
            "mul.ovf": [("0x80000000u", "1u", "0x80000000u"), ("0xfffffffdu", "7u", "0xffffffebu"), ("0xffffffffu", "0xffffffffu", "1u")],
            "add.ovf.un": [("0xfffffffeu", "1u", "0xffffffffu")],
            "sub.ovf.un": [("0xffffffffu", "1u", "0xfffffffeu"), ("1u", "1u", "0u")],
            "mul.ovf.un": [("0xffffu", "0x10001u", "0xffffffffu"), ("0xffffffffu", "0u", "0u")],
        }
        for op, rows in cases.items():
            with self.subTest(op=op):
                checks = [f"cup_aot_06000001({a}, {b}) != {expected}" for a, b, expected in rows]
                self.check(op, "0002080808", 2, "return " + " || ".join(checks) + ";")

    def test_checked_integer_overflow_traps(self):
        cases = {
            "add.ovf": [("0x7fffffffu", "1u"), ("0x80000000u", "0xffffffffu")],
            "sub.ovf": [("0x80000000u", "1u"), ("0x7fffffffu", "0xffffffffu")],
            "mul.ovf": [("0x80000000u", "0xffffffffu"), ("0x40000000u", "2u"), ("0x80000000u", "2u")],
            "add.ovf.un": [("0xffffffffu", "1u")],
            "sub.ovf.un": [("0u", "1u")],
            "mul.ovf.un": [("0x10000u", "0x10000u")],
        }
        for op, rows in cases.items():
            for a, b in rows:
                with self.subTest(op=op, lhs=a, rhs=b):
                    self.check(op, "0002080808", 2, f"return cup_aot_06000001({a}, {b});", trap=True)

    def test_checked_arithmetic_rejects_float_operands(self):
        for op in ("add.ovf", "sub.ovf", "mul.ovf", "add.ovf.un", "sub.ovf.un", "mul.ovf.un"):
            with self.subTest(op=op), self.assertRaises(aot.Unsupported):
                aot.emit_c({TOKEN: fixture(op, "00020c0c0c", 2)}, [TOKEN])

    def test_reject_invalid_types(self):
        for op, signature, nargs in (("and", "00020c0c0c", 2), ("add", "000208080c", 2),
                                     ("conv.i1", "0001080c", 1), ("div", "00020c0c0c", 2)):
            with self.subTest(op=op, signature=signature):
                with self.assertRaises(aot.Unsupported):
                    aot.emit_c({TOKEN: fixture(op, signature, nargs)}, [TOKEN])


if __name__ == "__main__":
    unittest.main()
