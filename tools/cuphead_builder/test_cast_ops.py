"""Synthetic CIL castclass tests with audited local type bindings."""
import importlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

aot = importlib.import_module(os.environ.get("AOT_MODULE", "cuphead_arm11_aot"))
from test_reference_ops import record
TOKEN = 0x06000001
BASE = "0x02000001"
CHILD = "0x02000002"
OTHER = "0x02000003"
REFS = {BASE: "Fixture.Base", CHILD: "Fixture.Child", OTHER: "Fixture.Other"}
PREFIXES = {CHILD: BASE}

def target(rid, name):
    return {"kind": "metadata_token", "table": "TypeDef", "rid": rid, "symbol": name}

def cast_fixture():
    return record("000112081204", [("ldarg.0", None),
                  ("castclass", target(2, "Fixture.Child")), ("ret", None)])

class CastOps(unittest.TestCase):
    def check(self, method, assertions, trap=False):
        source = aot.emit_c({TOKEN: method}, [TOKEN], ref_types=REFS, base_prefixes=PREFIXES)
        source += "\nu32 cup_rt_typeof(const unsigned char *p) { return p ? (0x02000000u | *p) : 0; }\n"
        source += "\nint main(void) { unsigned char child = 2, base = 1, other = 3; (void)child; (void)base; (void)other; " + assertions + " }"
        with tempfile.TemporaryDirectory() as tmp:
            c, exe = Path(tmp)/"fixture.c", Path(tmp)/"fixture"
            c.write_text(source)
            subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                            str(c), "-o", str(exe)], check=True)
            status = subprocess.run([str(exe)]).returncode
            if trap:
                if os.name == "nt":
                    # Windows reports __builtin_trap as STATUS_ILLEGAL_INSTRUCTION.
                    self.assertEqual(status & 0xffffffff, 0xc000001d)
                else:
                    self.assertLess(status, 0)
            else:
                self.assertEqual(status, 0)

    def test_downcast_and_null(self):
        self.check(cast_fixture(), "return cup_aot_06000001(&child) != &child || cup_aot_06000001(0) != 0;")

    def test_invalid_downcast_traps(self):
        for obj in ("base", "other"):
            with self.subTest(obj=obj):
                self.check(cast_fixture(), f"cup_aot_06000001(&{obj}); return 0;", trap=True)

    def test_subtype_accepted_by_base_cast(self):
        method = record("000112041208", [("ldarg.0", None),
                        ("castclass", target(1, "Fixture.Base")), ("ret", None)])
        self.check(method, "return cup_aot_06000001(&child) != &child;")

    def test_null_literal(self):
        method = record("00001208", [("ldnull", None),
                        ("castclass", target(2, "Fixture.Child")), ("ret", None)])
        self.check(method, "return cup_aot_06000001() != 0;")

    def test_reject_unbound_or_inconsistent_token(self):
        for tok in (target(4, "Fixture.Unknown"), target(2, "Fixture.Other"),
                    dict(target(2, "Fixture.Child"), table="TypeRef")):
            with self.subTest(tok=tok):
                method = record("000112081204", [("ldarg.0", None), ("castclass", tok), ("ret", None)])
                with self.assertRaises(aot.Unsupported):
                    aot.emit_c({TOKEN: method}, [TOKEN], ref_types=REFS, base_prefixes=PREFIXES)

if __name__ == "__main__":
    unittest.main()
