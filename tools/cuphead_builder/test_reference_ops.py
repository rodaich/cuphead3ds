"""Synthetic CIL regression tests; no existing game data is used."""
import importlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

aot = importlib.import_module(os.environ.get("AOT_MODULE", "cuphead_arm11_aot"))
TOKEN = 0x06000001
CLASS = "0x02000001"
REFS = {CLASS: "Fixture.Object"}


def record(signature, ops, **metadata):
    return {"signature_hex": signature, "body_status": "decoded",
            "exception_handlers": [], **metadata,
            "instructions": [{"offset": i, "opcode": op, "operand": operand}
                             for i, (op, operand) in enumerate(ops)]}


def branch(opcode, loader):
    return [(loader, None), (opcode, 4), ("ldc.i4.0", None),
            ("ret", None), ("ldc.i4.1", None), ("ret", None)]


class ReferenceOps(unittest.TestCase):
    def run_c(self, signature, ops, assertions, **metadata):
        source = aot.emit_c({TOKEN: record(signature, ops, **metadata)}, [TOKEN], ref_types=REFS)
        self.compile_and_run(source, assertions)

    def compile_and_run(self, source, assertions):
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


    def test_reference_equality(self):
        self.run_c("00020812041204", [("ldarg.0", None), ("ldarg.1", None),
                                          ("ceq", None), ("ret", None)],
                   "unsigned char other = 0; if (!cup_aot_06000001(&obj, &obj) || "
                   "cup_aot_06000001(&obj, &other) || !cup_aot_06000001(0, 0)) return 1;")

    def test_reference_compare_branch(self):
        for op, same in (("beq", 1), ("bne.un", 0)):
            with self.subTest(op=op):
                self.run_c("0001081204", [("ldarg.0", None), ("ldnull", None),
                         (op, 5), ("ldc.i4.0", None), ("ret", None),
                         ("ldc.i4.1", None), ("ret", None)],
                         f"if (cup_aot_06000001(0) != {same} || cup_aot_06000001(&obj) != {1-same}) return 1;")

    def test_reference_local_roundtrip(self):
        self.run_c("000112041204", [("ldarg.0", None), ("stloc.0", None),
                                     ("ldloc.0", None), ("ret", None)],
                   "if (cup_aot_06000001(&obj) != &obj || cup_aot_06000001(0)) return 1;",
                   local_signature_hex="07011204")

    def test_reference_local_null_store(self):
        self.run_c("00001204", [("ldnull", None), ("stloc.0", None),
                                ("ldloc.0", None), ("ret", None)],
                   "if (cup_aot_06000001()) return 1;", local_signature_hex="07011204")

    def test_reference_local_init(self):
        ops = [("ldloc.0", None), ("ret", None)]
        self.run_c("00001204", ops, "if (cup_aot_06000001()) return 1;",
                   local_signature_hex="07011204", init_locals=True)
        with self.assertRaises(aot.Unsupported):
            aot.emit_c({TOKEN: record("00001204", ops, local_signature_hex="07011204")},
                       [TOKEN], ref_types=REFS)

    def test_reject_unbound_reference_local(self):
        with self.assertRaises(aot.Unsupported):
            aot.emit_c({TOKEN: record("000001", [("ret", None)], local_signature_hex="07011208")},
                       [TOKEN], ref_types=REFS)

    def test_reject_ordered_reference_comparison(self):
        with self.assertRaises(aot.Unsupported):
            aot.emit_c({TOKEN: record("00020812041204", [("ldarg.0", None),
                             ("ldarg.1", None), ("cgt", None), ("ret", None)])},
                       [TOKEN], ref_types=REFS)

    def test_final_virtual_call(self):
        caller = record("0001081204", [("ldarg.0", None),
                        ("callvirt", {"kind": "metadata_token", "table": "MethodDef", "rid": 2}),
                        ("ret", None)])
        callee = record("200008", [("ldc.i4.7", None), ("ret", None)],
                        type="Fixture.Object", declaring_type_token=CLASS,
                        is_static=False, is_virtual=True, is_final=True)
        methods = {TOKEN: caller, TOKEN + 1: callee}
        src = aot.emit_c(methods, [TOKEN], ref_types=REFS)
        self.assertIn("if (!p_0) __builtin_trap()", src)
        self.compile_and_run(src, "if (cup_aot_06000001(&obj) != 7) return 1;")
        for attrs in ({"is_final": False}, {"is_final": None}, {"is_static": True},
                      {"method_flags": "mdFinal False"}, {"is_virtual": None}):
            with self.subTest(attrs=attrs), self.assertRaises(aot.Unsupported):
                aot.emit_c({TOKEN: caller, TOKEN + 1: dict(callee, **attrs)}, [TOKEN], ref_types=REFS)
        legacy = {k:v for k,v in callee.items() if k not in {"is_static", "is_virtual", "is_final"}}
        legacy["method_flags"] = "mdStatic False\nmdVirtual True\nmdFinal True"
        self.compile_and_run(aot.emit_c({TOKEN:caller,TOKEN+1:legacy},[TOKEN],ref_types=REFS),
                             "if (cup_aot_06000001(&obj) != 7) return 1;")

    def test_explicit_virtual_dispatch(self):
        derived = "0x02000002"
        refs = {**REFS, derived: "Fixture.Derived"}
        caller = record("0001081204", [("ldarg.0", None),
                        ("callvirt", {"kind": "metadata_token", "table": "MethodDef", "rid": 2}),
                        ("ret", None)])
        base = record("200008", [("ldc.i4.2", None), ("ret", None)],
                      type="Fixture.Object", declaring_type_token=CLASS, name="Read",
                      is_static=False, is_virtual=True, is_final=False)
        override = record("200008", [("ldc.i4.7", None), ("ret", None)],
                          type="Fixture.Derived", declaring_type_token=derived, name="Read",
                          is_static=False, is_virtual=True, is_final=False)
        methods = {TOKEN:caller,TOKEN+1:base,TOKEN+2:override}
        kwargs = dict(ref_types=refs,base_prefixes={derived:CLASS})
        dispatch = {TOKEN+1: {CLASS:TOKEN+1,derived:TOKEN+2}}
        with self.assertRaises(aot.Unsupported):
            aot.emit_c(methods,[TOKEN],**kwargs)
        src = aot.emit_c(methods,[TOKEN],virtual_dispatch=dispatch,**kwargs)
        src += "\nu32 cup_rt_typeof(const unsigned char *p) { return p ? (*p == 1 ? 0x02000001u : *p == 2 ? 0x02000002u : 0x02000003u) : 0; }\n"
        with tempfile.TemporaryDirectory() as tmp:
            c,exe=Path(tmp)/"fixture.c",Path(tmp)/"fixture"
            c.write_text(src+"\nint main(int argc, char **argv) { (void)argv; unsigned char a=1,b=2,c=3; "
                         "if (argc==2) return cup_aot_06000001(&c); "
                         "if (argc==3) return cup_aot_06000001(0); "
                         "return cup_aot_06000001(&a)!=2 || cup_aot_06000001(&b)!=7; }")
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",str(c),"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
            for args in (["unknown"],["null","receiver"]):
                status=subprocess.run([str(exe),*args]).returncode
                if os.name=="nt":
                    self.assertEqual(status & 0xffffffff,0xc000001d)
                else:
                    self.assertLess(status,0)
        for invalid in ({TOKEN+1:{CLASS:TOKEN+2}}, {TOKEN+1:{derived:0x060000ff}},
                        {TOKEN+1:{"0x02000003":TOKEN+1}}, {TOKEN+1:{}}):
            with self.subTest(binding=invalid), self.assertRaises(aot.Unsupported):
                aot.emit_c(methods,[TOKEN],virtual_dispatch=invalid,**kwargs)
        wrong = dict(override, name="Other")
        with self.assertRaises(aot.Unsupported):
            aot.emit_c({**methods,TOKEN+2:wrong},[TOKEN],virtual_dispatch=dispatch,**kwargs)

    def test_direct_typeof_declaration(self):
        # Isolate header generation from any external engine-specific type binding.
        body = "u32 cup_aot_06000001(unsigned char *arg0) { return cup_rt_typeof(arg0); }"
        with patch.object(aot, "lower_method", return_value=(body, set())):
            source = aot.emit_c({TOKEN: record("0001081204", [("ret", None)])},
                                [TOKEN], ref_types=REFS)
        self.compile_and_run(source, "if (cup_aot_06000001(&obj) != 0x02000001u) return 1;")

if __name__ == "__main__":
    unittest.main()
