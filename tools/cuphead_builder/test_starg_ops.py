"""Synthetic CIL argument assignment tests."""
import importlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

aot = importlib.import_module(os.environ.get("AOT_MODULE", "cuphead_arm11_aot"))
from test_reference_ops import record, REFS
TOKEN = 0x06000001

def starg_fixture():
    return record("0002080808", [("ldarg.1", None), ("starg.s", "argument(0x0000)"),
                                 ("ldarg.0", None), ("ret", None)])

class StargOps(unittest.TestCase):
    def check(self, method, assertions):
        source = aot.emit_c({TOKEN: method}, [TOKEN], ref_types=REFS)
        source += "\nint main(void) { " + assertions + " }\n"
        with tempfile.TemporaryDirectory() as tmp:
            c, exe = Path(tmp)/"fixture.c", Path(tmp)/"fixture"
            c.write_text(source)
            subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                            str(c), "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True)

    def test_integer_parameter_reassignment(self):
        self.check(starg_fixture(), "return cup_aot_06000001(1u, 7u) != 7u;")

    def test_float_parameter_reassignment(self):
        method = record("00020c0c0c", [("ldarg.1", None), ("starg", 0),
                                       ("ldarg.0", None), ("ret", None)])
        self.check(method, "return cup_aot_06000001(1.0f, -3.5f) != -3.5f;")

    def test_reference_parameter_reassignment(self):
        method = record("0002120412041204", [("ldarg.1", None), ("starg", 0),
                                             ("ldarg.0", None), ("ret", None)])
        self.check(method, "unsigned char a=1, b=2; return cup_aot_06000001(&a,&b)!=&b;")

    def test_reference_parameter_null(self):
        method = record("000112041204", [("ldnull", None), ("starg", 0),
                                         ("ldarg.0", None), ("ret", None)])
        self.check(method, "unsigned char a=1; return cup_aot_06000001(&a)!=0;")

    def test_invalid_argument_indices(self):
        for index in (-1, 2, True, "argument(not-a-number)"):
            with self.subTest(index=index):
                method = starg_fixture()
                method["instructions"][1]["operand"] = index
                with self.assertRaises(aot.Unsupported):
                    aot.emit_c({TOKEN: method}, [TOKEN])

    def test_invalid_argument_types_and_receiver(self):
        fixtures = [
            record("0001080c", [("ldc.i4.1", None), ("starg", 0), ("ldc.i4.0", None), ("ret", None)]),
            record("200001", [("ldarg.0", None), ("starg", 0), ("ret", None)]),
            record("00010102", [("ldc.i4.1", None), ("starg", 0), ("ret", None)]),
        ]
        for method in fixtures:
            with self.assertRaises(aot.Unsupported):
                aot.emit_c({TOKEN: method}, [TOKEN])

if __name__ == "__main__":
    unittest.main()
