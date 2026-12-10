"""Compiler tests for scoped aggregate borrows and signed conv.r4."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from .cuphead_arm11_aot import Unsupported, compile_object, emit_c, read_methods
    from . import test_cuphead_fixed_time as fixed_test
except ImportError:
    from cuphead_arm11_aot import Unsupported, compile_object, emit_c, read_methods
    import test_cuphead_fixed_time as fixed_test

METHOD = 0x06000001
CONVERT = 0x06000002
PAIR, WORD = "0x02000002", "0x02000003"
LAYOUT = {"0x04000001": {"owner": "Pair", "owner_token": PAIR, "symbol": "Pair::y",
                         "signature_hex": "0608", "offset": 4, "object_size": 8}}


def operand(owner=PAIR):
    return {"kind": "metadata_token", "table": "Field", "rid": 1, "symbol": "Pair::y",
            "declaring_type_token": owner}


def body(signature, ops, local="", initialized=False):
    return {"type": "Fixture", "signature_hex": signature, "body_status": "decoded",
            "local_signature_hex": local, "init_locals": initialized, "exception_handlers": [],
            "instructions": [{"offset": i, "opcode": op, "operand": arg}
                             for i, (op, arg) in enumerate(ops)]}


def signed_conversion():
    return body("00010c08", [("ldarg.0", None), ("conv.r4", None), ("ret", None)])


class ValueAddressTests(unittest.TestCase):
    def test_local_load_is_typed_and_definitely_initialized(self):
        head = [("ldarg.0", None), ("stloc.0", None)]
        tail = [("ldloca.s", "local(0x0000)"), ("ldfld", operand()), ("ret", None)]
        args = dict(fields=LAYOUT, value_types={PAIR: 8, WORD: 4})
        source = emit_c({METHOD: body("0001081108", head + tail, "07011108")}, [METHOD], **args)
        self.assertIn("&local_0", source)
        with self.assertRaisesRegex(Unsupported, "not definitely initialized"):
            emit_c({METHOD: body("0001081108", tail, "07011108")}, [METHOD], **args)
        wrong = [("ldloca.s", 0), ("ldfld", operand(WORD)), ("ret", None)]
        with self.assertRaisesRegex(Unsupported, "same TypeDef"):
            emit_c({METHOD: body("0001081108", head + wrong, "07011108")}, [METHOD], **args)

    def test_address_does_not_escape_store_branch_or_return(self):
        for ops in ([("ret", None)],
                    [("stloc.0", None), ("ldloc.0", None), ("ret", None)],
                    [("br", 2), ("ldfld", operand()), ("ret", None)]):
            with self.subTest(ops=ops), self.assertRaisesRegex(Unsupported, "immediate field read"):
                f = body("000008", [("ldloca.s", 0)] + ops, "07011108", initialized=True)
                emit_c({METHOD: f}, [METHOD], fields=LAYOUT, value_types={PAIR: 8})

    def test_borrowed_field_and_value_getter_never_use_inflated_layout_size(self):
        local = body("0001081108", [("ldarg.0", None), ("stloc.0", None), ("ldloca.s", 0),
                                  ("ldfld", operand()), ("ret", None)], "07011108")
        getter = dict(body("200008", [("ldarg.0", None), ("ldfld", operand()), ("ret", None)]),
                      type="Pair", declaring_type_token=PAIR, is_static=False, is_virtual=False)
        call = {"kind": "metadata_token", "table": "MethodDef", "rid": 2}
        via_getter = body("0001081108", [("ldarga.s", 0), ("call", call), ("ret", None)])
        for offset, size, reason in ((8, 12, "exceeds the bound value-type aggregate"),
                                     (4, 12, "size conflicts")):
            bad = {"0x04000001": dict(LAYOUT["0x04000001"], offset=offset, object_size=size)}
            for f in (local, via_getter):
                with self.subTest(offset=offset, size=size, borrow=f["instructions"][0]["opcode"]):
                    with self.assertRaisesRegex(Unsupported, reason):
                        emit_c({METHOD: f, CONVERT: getter}, [METHOD], fields=bad, value_types={PAIR: 8})

    def test_conversion_only_accepts_int32_stack_values(self):
        source = emit_c({CONVERT: signed_conversion()}, [CONVERT])
        self.assertIn("cup_i32_to_f32(s_0)", source)
        for sig in ("00010c0c", "00010c1108"):
            with self.assertRaisesRegex(Unsupported, "signed-interpreted int32"):
                f = body(sig, [("ldarg.0", None), ("conv.r4", None), ("ret", None)])
                emit_c({CONVERT: f}, [CONVERT], value_types={PAIR: 8})

    def test_original_ducking_and_signed_conversion_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC to test original code")
        audit = Path(audit)
        source = audit / "CUPHEAD-MANAGED-METHODS.jsonl"
        if not source.is_file():
            source = audit / "methods.jsonl"
        methods = read_methods(source, "Assembly-CSharp.dll")
        index = json.loads((audit / "types.json").read_text())
        find = lambda name: next(r for r in index["classes"] if
                                 r["assembly"] == "Assembly-CSharp.dll" and r["full_name"] == name)
        lookup = {name: find(name) for name in ("LevelPlayerMotor", "Trilean", "Trilean2")}
        fields = {}
        # Explicit fixture offsets, not assertions about the native managed
        # object layout. The aggregate shape is two single-word Trileans.
        for name, field, offset, size in (
                ("Trilean", "value", 0, 4), ("Trilean2", "y", 4, 8),
                ("LevelPlayerMotor", "<LookDirection>k__BackingField", 0, 16),
                ("LevelPlayerMotor", "<Locked>k__BackingField", 8, 16),
                ("LevelPlayerMotor", "<Grounded>k__BackingField", 9, 16),
                ("LevelPlayerMotor", "<GravityReversed>k__BackingField", 10, 16)):
            row = lookup[name]
            f = next(f for f in row["field_metadata"] if f["name"] == field)
            fields[f["metadata_token"]] = dict(owner=name, owner_token=row["metadata_token"],
                                              symbol=f"{name}::{field}", offset=offset,
                                              object_size=size, signature_hex=f["signature_hex"])
        roots = [token for token, row in methods.items()
                 if row["type"] == "LevelPlayerMotor" and row["name"] in
                 ("get_Ducking", "get_GravityReversalMultiplier")]
        self.assertEqual(len(roots), 2)
        duck = next(token for token in roots if methods[token]["name"] == "get_Ducking")
        gravity = next(token for token in roots if token != duck)
        methods[CONVERT] = signed_conversion()
        source = emit_c(methods, roots + [CONVERT], fields=fields,
                        value_types={lookup["Trilean"]["metadata_token"]: 4, lookup["Trilean2"]["metadata_token"]: 8})
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            cc = shlex.split(cc)
            compile_object(source, work / "game.o", cc)
            (work / "main.c").write_text(f"""
typedef unsigned int u32;
extern u32 cup_aot_{duck:08x}(unsigned char *);
extern float cup_aot_{gravity:08x}(unsigned char *);
extern float cup_aot_{CONVERT:08x}(u32);
static u32 bits(float f) {{ union {{ float f; u32 b; }} v = {{.f = f}}; return v.b; }}
#define CHECK(p) do {{ if (!(p)) return __LINE__; }} while (0)
int main(void) {{
    unsigned char motor[16] = {{0}};
    motor[9] = 1;
    CHECK(cup_aot_{duck:08x}(motor) == 0);
    for (unsigned i = 4; i < 8; ++i) motor[i] = 255;
    CHECK(cup_aot_{duck:08x}(motor) == 1);
    motor[8] = 1;
    CHECK(cup_aot_{duck:08x}(motor) == 0);
    motor[8] = motor[9] = 0;
    CHECK(cup_aot_{duck:08x}(motor) == 0);
    CHECK(cup_aot_{gravity:08x}(motor) == 1.0f);
    motor[10] = 1;
    CHECK(cup_aot_{gravity:08x}(motor) == -1.0f);
    CHECK(bits(cup_aot_{CONVERT:08x}(0x80000000u)) == 0xcf000000u);
    CHECK(bits(cup_aot_{CONVERT:08x}(0x7fffffffu)) == 0x4f000000u);
    CHECK(bits(cup_aot_{CONVERT:08x}(0xffffffffu)) == 0xbf800000u);
    CHECK(bits(cup_aot_{CONVERT:08x}(0x01000001u)) == 0x4b800000u);
    CHECK(bits(cup_aot_{CONVERT:08x}(0x01000003u)) == 0x4b800002u);
    return 0;
}}
""")
            (work / "test.ld").write_text("SECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*cc, "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                            "-ffreestanding", "-fno-sanitize=all", "-O2", "-fno-fast-math", "-nostdlib",
                            f"-Wl,-e,main,-T,{work / 'test.ld'}",
                            str(work / "game.o"), str(work / "main.c"), "-o", str(work / "test.elf")], check=True)
            fixed_test.FixedTimeTests.run_elf(self, work / "test.elf")


if __name__ == "__main__":
    unittest.main()
