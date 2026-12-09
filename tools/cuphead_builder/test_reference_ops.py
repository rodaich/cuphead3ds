"""Synthetic CIL regression tests; no existing game data is used."""
import importlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

aot = importlib.import_module(os.environ.get("AOT_MODULE", "cuphead_arm11_aot"))
TOKEN = 0x06000001
CLASS = "0x02000001"
REFS = {CLASS: "Fixture.Object"}


def record(signature, ops):
    return {"signature_hex": signature, "body_status": "decoded",
            "exception_handlers": [],
            "instructions": [{"offset": i, "opcode": op, "operand": operand}
                             for i, (op, operand) in enumerate(ops)]}


def branch(opcode, loader):
    return [(loader, None), (opcode, 4), ("ldc.i4.0", None),
            ("ret", None), ("ldc.i4.1", None), ("ret", None)]


class ReferenceOps(unittest.TestCase):
    def run_c(self, signature, ops, assertions):
        source = aot.emit_c({TOKEN: record(signature, ops)}, [TOKEN], ref_types=REFS)
        source += "\nu32 cup_rt_typeof(const unsigned char *p) { return p ? 0x02000001u : 0; }\n"
        source += "\nint main(void) { unsigned char obj = 0; (void)obj; " + assertions + " return 0; }\n"
        with tempfile.TemporaryDirectory() as tmp:
            c = Path(tmp) / "fixture.c"
            exe = Path(tmp) / "fixture"
            c.write_text(source)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", str(c), "-o", str(exe)], check=True)
            subprocess.run([str(exe)], check=True)

    def test_reference_branch(self):
        for op, expected in (("brtrue", 1), ("brfalse", 0)):
            with self.subTest(op=op):
                self.run_c("0001081204", branch(op, "ldarg.0"),
                           f"if (cup_aot_06000001(&obj) != {expected} || cup_aot_06000001(0) != {1-expected}) return 1;")

    def test_null_branch(self):
        self.run_c("000008", branch("brfalse", "ldnull"),
                   "if (cup_aot_06000001() != 1) return 1;")

    def test_integer_branch(self):
        self.run_c("00010808", branch("brtrue", "ldarg.0"),
                   "if (cup_aot_06000001(0) != 0 || cup_aot_06000001(7) != 1) return 1;")

    def test_float_branch_rejected(self):
        with self.assertRaises(aot.Unsupported):
            aot.emit_c({TOKEN: record("0001080c", branch("brtrue", "ldarg.0"))}, [TOKEN])

    def test_null_isinst(self):
        target = {"kind": "metadata_token", "table": "TypeDef", "rid": 1, "symbol": "Fixture.Object"}
        self.run_c("00001204", [("ldnull", None), ("isinst", target), ("ret", None)],
                   "if (cup_aot_06000001() != 0) return 1;")


if __name__ == "__main__":
    unittest.main()
