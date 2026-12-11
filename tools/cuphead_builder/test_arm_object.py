"""Cross-build synthetic CIL fixtures and verify their ARM ELF object ABI."""
import os
from pathlib import Path
import shlex
import shutil
import struct
import subprocess
import tempfile
import unittest

import cuphead_arm11_aot as aot
from test_reference_ops import record, REFS
from test_scalar_ops import fixture
from test_switch_ops import switch_fixture
from test_starg_ops import starg_fixture


def fixture_source():
    methods = {}
    def add(method):
        methods[0x06000001 + len(methods)] = method

    for op in ("div", "div.un", "rem", "rem.un", "add", "sub", "mul", "shl"):
        add(fixture(op, "0002080808", 2))
    for op in ("conv.i1", "conv.u1", "conv.i2", "conv.u2", "conv.i4", "conv.u4"):
        add(fixture(op, "00010808", 1))
    for op in ("add", "sub", "mul"):
        add(fixture(op, "00020c0c0c", 2))
    add(fixture("neg", "00010c0c", 1))
    add(record("000112041204", [("ldarg.0", None), ("stloc.0", None),
                                ("ldloc.0", None), ("ret", None)],
               local_signature_hex="07011204"))
    add(record("00020812041204", [("ldarg.0", None), ("ldarg.1", None),
                                   ("ceq", None), ("ret", None)]))
    target = {"kind": "metadata_token", "table": "TypeDef", "rid": 1,
              "symbol": "Fixture.Object"}
    add(record("000112041204", [("ldarg.0", None), ("isinst", target), ("ret", None)]))
    add(switch_fixture())
    add(record("000112041204", [("ldarg.0", None), ("castclass", target), ("ret", None)]))
    add(starg_fixture())
    add(fixture("conv.r4", "00010c08", 1))
    add(fixture("conv.i4", "0001080c", 1))
    add(fixture("conv.u4", "0001090c", 1))
    for op in ("add.ovf", "sub.ovf", "mul.ovf", "add.ovf.un", "sub.ovf.un", "mul.ovf.un"):
        add(fixture(op, "0002080808", 2))
    add(record("0001081204", [("ldarg.0", None),
                            ("callvirt", {"kind": "metadata_token", "table": "MethodDef", "rid": 35}),
                            ("ret", None)]))
    add(record("200008", [("ldc.i4.7", None), ("ret", None)],
               type="Fixture.Object", declaring_type_token="0x02000001",
               is_static=False, is_virtual=True, is_final=True))
    add(record("0001081204", [("ldarg.0", None),
                             ("callvirt", {"kind":"metadata_token","table":"MethodDef","rid":37}),
                             ("ret",None)]))
    add(record("200008",[("ldc.i4.2",None),("ret",None)],name="Read",
               type="Fixture.Object",declaring_type_token="0x02000001",
               is_virtual=True,is_static=False,is_final=False))
    add(record("200008",[("ldc.i4.7",None),("ret",None)],name="Read",
               type="Fixture.Derived",declaring_type_token="0x02000003",
               is_virtual=True,is_static=False,is_final=False))
    source = aot.emit_c(methods, list(methods),
                        ref_types={**REFS,"0x02000003":"Fixture.Derived"},
                        base_prefixes={"0x02000003":"0x02000001"},
                        virtual_dispatch={0x06000025:{"0x02000001":0x06000025,
                                                     "0x02000003":0x06000026}})

    return methods, source


class ArmObjectTests(unittest.TestCase):
    def test_combined_fixture_host_compile(self):
        methods, source = fixture_source()
        with tempfile.TemporaryDirectory() as tmp:
            c, obj = Path(tmp) / "synthetic.c", Path(tmp) / "synthetic.o"
            c.write_text(source)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-O2", "-fno-fast-math", "-c", str(c), "-o", str(obj)], check=True)
            self.assertGreater(obj.stat().st_size, 0)
            self.assertEqual(len(methods), 38)

    def test_armv6k_object_abi(self):
        compiler = shlex.split(os.environ.get("ARM_CC", "arm-none-eabi-gcc"))
        if not compiler or not shutil.which(compiler[0]):
            if "ARM_CC" in os.environ:
                self.fail("Explicit ARM_CC is not available")
            self.skipTest("ARM cross-compiler is not installed")

        methods, source = fixture_source()

        with tempfile.TemporaryDirectory() as tmp:
            obj = Path(tmp) / "synthetic.o"
            aot.compile_object(source, obj, compiler)
            data = obj.read_bytes()
            self.assertGreaterEqual(len(data), 52)
            self.assertEqual(data[:7], b"\x7fELF\x01\x01\x01")
            self.assertEqual(struct.unpack_from("<HH", data, 16), (1, 40),
                             "expected ET_REL / EM_ARM")
            flags, = struct.unpack_from("<I", data, 36)
            self.assertEqual(flags & 0xff000000, 0x05000000, "expected ARM EABI5")
            readelf = os.environ.get("ARM_READELF", "readelf")
            self.assertIsNotNone(shutil.which(readelf), "readelf is required")
            attrs = subprocess.check_output([readelf, "-A", str(obj)], text=True)
            self.assertRegex(attrs, r"Tag_CPU_arch:\s*v6K\b")
            self.assertRegex(attrs, r"Tag_ABI_VFP_args:\s*VFP registers")
            symbols = subprocess.check_output([readelf, "-Ws", str(obj)], text=True)
            for token in methods:
                self.assertRegex(symbols, rf"\b{aot.export_name(token)}\b")
            print(f"ARMv6K EABI5/VFP object: {len(methods)} synthetic functions, {len(data)} bytes")


if __name__ == "__main__":
    unittest.main()
