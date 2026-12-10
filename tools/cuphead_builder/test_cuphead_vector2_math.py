"""Verify bounded Vector2 operations and identify the original camera dependency."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as fixed_test
    from .cuphead_arm11_aot import Unsupported, audit_vector2_math, emit_c, read_methods, unity_vector2_member
except ImportError:
    import test_cuphead_fixed_time as fixed_test
    from cuphead_arm11_aot import Unsupported, audit_vector2_math, emit_c, read_methods, unity_vector2_member

ASM = "Assembly-CSharp.dll"
VEC = "0x01000001"
EXT = {VEC: "UnityEngine.Vector2"}
SIZES = {VEC: 8}
LOCAL = "07011105"


def member(name, signature):
    return {"kind": "metadata_token", "table": "MemberRef", "symbol": name, "signature_hex": signature,
            "scope_assembly": "UnityEngine.CoreModule", "scope_public_key_token": ""}


CTOR = member("UnityEngine.Vector2::.ctor", "2002010c0c")
MAG = member("UnityEngine.Vector2::get_magnitude", "20000c")
X = member("UnityEngine.Vector2::x", "060c")
Y = member("UnityEngine.Vector2::y", "060c")
ABS = member("UnityEngine.Mathf::Abs", "00010c0c")
SQRT = member("UnityEngine.Mathf::Sqrt", "00010c0c")


def method(token, signature, raw, local=LOCAL):
    return dict(assembly=ASM, metadata_token=f"0x{token:08x}", type="Fixture", signature_hex=signature,
                body_status="decoded", exception_handlers=[], init_locals=False, local_signature_hex=local,
                instructions=[dict(offset=i, opcode=e[0], operand=e[1] if len(e) > 1 else None)
                              for i, e in enumerate(raw)])


def fixture_index():
    return {"classes": [{"assembly": "UnityEngine.CoreModule.dll", "full_name": "UnityEngine.Vector2",
                         "metadata_token": "0x02000010", "layout_kind": "sequential",
                         "base_type": "System.ValueType", "field_metadata": [
                             {"name": "x", "signature_hex": "060c", "static": False},
                             {"name": "y", "signature_hex": "060c", "static": False}]}],
            "type_references": [{"assembly": ASM, "metadata_token": VEC, "scope_assembly": "UnityEngine.CoreModule",
                                 "full_name": "UnityEngine.Vector2"}]}


class Vector2Tests(unittest.TestCase):
    def test_metadata_and_wrong_scope(self):
        index = fixture_index()
        self.assertEqual(audit_vector2_math(index, EXT, SIZES), VEC)
        index["classes"][0]["field_metadata"].reverse()
        with self.assertRaisesRegex(Unsupported, "x/y binary32"):
            audit_vector2_math(index, EXT, SIZES)
        index = fixture_index()
        index["classes"][0]["layout_kind"] = "explicit"
        with self.assertRaisesRegex(Unsupported, "sequential layout"):
            audit_vector2_math(index, EXT, SIZES)
        self.assertIsNone(unity_vector2_member(dict(CTOR, scope_assembly="SomeOtherAssembly")))
        self.assertIsNone(unity_vector2_member(dict(MAG, signature_hex="200008")))

    def test_constructor_and_non_escaping_borrow(self):
        init = [("ldloca.s", 0), ("ldarg.0",), ("ldarg.1",), ("call", CTOR)]
        get = [("ldloca.s", 0), ("ldfld", X), ("ret",)]
        knobs = dict(value_types=SIZES, external_types=EXT, vector2_math=VEC)
        token = 0x06000001
        good = method(token, "00020c0c0c", init + get)
        out = emit_c({token: good}, [token], **knobs)
        self.assertIn("local_0.w[0] = cup_u32", out)
        for code, hint in ((get, "not definitely initialized"),
                           ([("ldloca.s", 0), ("ldarg.0",), ("stfld", X), *get], "not definitely initialized"),
                           ([("ldloca.s", 0), ("br", 2), *get], "immediate field read"),
                           ([("ldloca.s", 0), ("ret",)], "immediate field read")):
            with self.subTest(code=code), self.assertRaisesRegex(Unsupported, hint):
                emit_c({token: method(token, "00020c0c0c", code)}, [token], **knobs)

    def test_original_axis_int_camera_frontier(self):
        folder = os.getenv("CUPHEAD_PRIVATE_AUDIT")
        if not folder:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT to audit the original compiler frontier")
        methods = read_methods(Path(folder) / "methods.jsonl", ASM)
        root = next(token for token, m in methods.items() if m["type"] == "PlayerInput" and m["name"] == "GetAxisInt")
        # The known local value TypeRef and axis enum can be classified, but
        # no fake layout for the Quaternion/Vector3 camera locals is supplied.
        ext = {"0x0100000b": "UnityEngine.Vector2"}
        with self.assertRaisesRegex(Unsupported, "no verified.*layout for 0x0100003a"):
            emit_c(methods, [root], enum32={"0x02000aca": "08"}, value_types={"0x0100000b": 8},
                   external_types=ext, vector2_math="0x0100000b")

    def test_original_math_audit_semantics(self):
        folder = os.getenv("CUPHEAD_PRIVATE_AUDIT")
        if not folder:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT to check exact helper semantics")
        path = Path(folder) / "methods.jsonl"
        core = read_methods(path, "UnityEngine.CoreModule.dll")
        clr = read_methods(path, "mscorlib.dll")

        def select(source, owner, method_name, sig):
            matches = [m for m in source.values() if m["type"] == owner and m["name"] == method_name
                       and m["signature_hex"] == sig]
            self.assertEqual(len(matches), 1)
            return matches[0]

        def scope_call(record, name, sig):
            candidates = [i["operand"] for i in record["instructions"] if i["opcode"] == "call"]
            self.assertEqual(len(candidates), 1)
            self.assertEqual(candidates[0]["symbol"], name)
            self.assertEqual(candidates[0]["scope_assembly"], "mscorlib")
            self.assertEqual(candidates[0]["scope_public_key_token"], "b77a5c561934e089")
            self.assertEqual(candidates[0]["signature_hex"], sig)

        constructor = select(core, "UnityEngine.Vector2", ".ctor", "2002010c0c")
        self.assertEqual([i["operand"]["symbol"] for i in constructor["instructions"] if i["opcode"] == "stfld"],
                         ["UnityEngine.Vector2::x", "UnityEngine.Vector2::y"])
        mag = select(core, "UnityEngine.Vector2", "get_magnitude", "20000c")
        self.assertEqual([i["opcode"] for i in mag["instructions"] if i["opcode"] in ("mul", "add", "call")],
                         ["mul", "mul", "add", "call"])
        self.assertEqual([i["operand"]["symbol"] for i in mag["instructions"] if i["opcode"] == "ldfld"],
                         ["UnityEngine.Vector2::x"] * 2 + ["UnityEngine.Vector2::y"] * 2)
        sqrt = select(core, "UnityEngine.Mathf", "Sqrt", "00010c0c")
        scope_call(sqrt, "System.Math::Sqrt", "00010d0d")
        self.assertEqual([i["opcode"] for i in sqrt["instructions"] if i["opcode"].startswith("conv.")],
                         ["conv.r8", "conv.r4"])
        scope_call(select(core, "UnityEngine.Mathf", "Abs", "00010c0c"), "System.Math::Abs", "00010c0c")
        abs_body = select(clr, "System.Math", "Abs", "00010c0c")["instructions"]
        branch = next(i for i in abs_body if i["opcode"] in ("bge.un", "bge.un.s"))
        self.assertEqual(next(i["opcode"] for i in abs_body if i["offset"] == branch["operand"]), "ldarg.0")
        self.assertTrue(any(i["opcode"] == "neg" for i in abs_body if i["offset"] < branch["operand"]))

    def test_cli_primitives_arm11(self):
        cc = os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC")
        compiler = shlex.split(cc)
        rows = [
            method(0x06000001, "00020c0c0c", [("ldloca.s", 0), ("ldarg.0",), ("ldarg.1",), ("call", CTOR),
                                              ("ldloca.s", 0), ("call", MAG), ("ret",)]),
            method(0x06000002, "00030c0c0c0c", [("ldarg.0",), ("ldarg.1",), ("newobj", CTOR), ("stloc.0",),
                                                ("ldloca.s", 0), ("ldarg.2",), ("stfld", Y),
                                                ("ldloca.s", 0), ("ldfld", Y), ("ret",)]),
            method(0x06000003, "00010c0c", [("ldarg.0",), ("call", ABS), ("ret",)], ""),
            method(0x06000004, "00010c0c", [("ldarg.0",), ("call", SQRT), ("ret",)], ""),
            method(0x06000005, "00020c0c0c", [("ldarg.0",), ("ldarg.1",), ("div",), ("ret",)], ""),
        ]
        cli = Path(__file__).resolve().parents[1] / "builder_cli.py"
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work / "index.json").write_text(json.dumps(fixture_index()))
            (work / "layout.json").write_text(json.dumps(dict(assembly=ASM, fields={}, external_types=EXT,
                                                            value_types=SIZES, unity_vector2_math=True)))
            (work / "body.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
            subprocess.run([sys.executable, str(cli), "cuphead", "arm11-aot", str(work / "body.jsonl"),
                            "--type-index", str(work / "index.json"), "--layout", str(work / "layout.json"),
                            "--cc", cc, "--output", str(work / "game.o"),
                            *[x for row in rows for x in ("--method", row["metadata_token"])]], check=True)
            (work / "main.c").write_text("""
typedef unsigned int u32;
extern float cup_aot_06000001(float, float), cup_aot_06000002(float, float, float);
extern float cup_aot_06000003(float), cup_aot_06000004(float), cup_aot_06000005(float,float);
static u32 bits(float f) { union {float f;u32 u;} v = {.f=f}; return v.u; }
static float as_float(u32 u) { union {float f;u32 u;} v = {.u=u}; return v.f; }
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
int main(void) {
   CHECK(cup_aot_06000001(3.f,4.f)==5.f);
   CHECK(cup_aot_06000001(-3.f,-4.f)==5.f);
   CHECK(bits(cup_aot_06000001(-0.f,0.f))==0);
   CHECK(bits(cup_aot_06000002(7.f,8.f,-0.f))==0x80000000u);
   CHECK(cup_aot_06000003(-3.f)==3.f);
   CHECK(bits(cup_aot_06000003(-0.f))==0x80000000u);
   CHECK(bits(cup_aot_06000003(as_float(0xffc00001u)))==0xffc00001u);
   CHECK(bits(cup_aot_06000004(2.f))==0x3fb504f3u);
   CHECK(bits(cup_aot_06000004(-0.f))==0x80000000u);
   CHECK((bits(cup_aot_06000004(-1.f))&0x7fffffffu)>0x7f800000u);
   CHECK(cup_aot_06000005(-.5f,.25f)==-2.f);
   CHECK(bits(cup_aot_06000005(1.f,0.f))==0x7f800000u);
   return 0;
}
""")
            (work / "test.ld").write_text("SECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                            "-ffreestanding", "-fno-sanitize=all", "-O2", "-nostdlib",
                            f"-Wl,-e,main,-T,{work / 'test.ld'}", str(work / "game.o"),
                            str(work / "main.c"), "-o", str(work / "test.elf")], check=True)
            fixed_test.FixedTimeTests.run_elf(self, work / "test.elf")


if __name__ == "__main__":
    unittest.main()
