"""Scoped Rewired Player AOT tests, optionally using private audited bodies."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as fixed_test
    from .cuphead_arm11_aot import (REWIRED_PLAYER_TAG, Unsupported, check_external_types,
                                  class_token_at, compile_object, emit_c, rewired_get_axis, read_methods)
except ImportError:
    import test_cuphead_fixed_time as fixed_test
    from cuphead_arm11_aot import (REWIRED_PLAYER_TAG, Unsupported, check_external_types,
                                 class_token_at, compile_object, emit_c, rewired_get_axis, read_methods)

ASM = "Assembly-CSharp.dll"
REWIRED, BOUND = "0x01000001", "0x02000002"
EXTERNAL = {REWIRED: "Rewired.Player"}
MEMBER = {"kind": "metadata_token", "table": "MemberRef", "symbol": "Rewired.Player::GetAxis",
          "signature_hex": "20010c08", "scope_assembly": "Rewired_Core", "scope_public_key_token": ""}


class RewiredAotTests(unittest.TestCase):
    def test_scoped_reference_and_member(self):
        record = dict(assembly=ASM, metadata_token=REWIRED, full_name="Rewired.Player", scope_assembly="Rewired_Core")
        check_external_types(EXTERNAL, {"type_references": [record]}, ASM)
        with self.assertRaisesRegex(Unsupported, "audited supported scoped"):
            check_external_types(EXTERNAL, {"type_references": [dict(record, scope_assembly="Other")]}, ASM)
        self.assertTrue(rewired_get_axis(MEMBER))
        for key, bad in (("scope_assembly", "Other"), ("signature_hex", "20010c09"),
                         ("scope_public_key_token", "ff"), ("table", "MethodDef")):
            self.assertFalse(rewired_get_axis(dict(MEMBER, **{key: bad})))

    def test_lowering_only_accepts_typed_receiver(self):
        def method(ref):
            return dict(type="Fixture", signature_hex="00010c12" + ref,
                        body_status="decoded", exception_handlers=[], instructions=[
                            {"offset": 0, "opcode": "ldarg.0"},
                            {"offset": 1, "opcode": "ldc.i4.0"},
                            {"offset": 2, "opcode": "callvirt", "operand": MEMBER},
                            {"offset": 3, "opcode": "ret"}])
        source = emit_c({0x06000001: method("05")}, [0x06000001],
                        ref_types=EXTERNAL, external_types=EXTERNAL)
        self.assertIn("cup_rt_rewired_get_axis(p_0, s_1, &s_0)", source)
        self.assertIn(f"cup_rt_typeof(p_0) != 0x{REWIRED_PLAYER_TAG:08x}u", source)
        with self.assertRaisesRegex(Unsupported, "scoped Rewired.Player receiver"):
            emit_c({0x06000001: method("08")}, [0x06000001], ref_types={BOUND: "Fixture"})

    def test_original_get_axis_replay_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC to test original code")
        audit = Path(audit)
        source_path = audit / "CUPHEAD-MANAGED-METHODS.jsonl"
        if not source_path.is_file():
            source_path = audit / "methods.jsonl"
        methods = read_methods(source_path, ASM)
        index = json.loads((audit / "types.json").read_text())
        motor_input = next(c for c in index["classes"] if c["assembly"] == ASM and c["full_name"] == "PlayerInput")
        owner = motor_input["metadata_token"]
        owner_name = motor_input["full_name"]
        field = next(f for f in motor_input["field_metadata"] if f["name"] == "<actions>k__BackingField")
        bind = {field["metadata_token"]: dict(owner=owner_name, owner_token=owner,
                                             symbol=owner_name + "::" + field["name"],
                                             signature_hex=field["signature_hex"], offset=0, object_size=4)}
        blob = bytes.fromhex(field["signature_hex"])
        self.assertEqual(blob[:2], b"\x06\x12")
        ref, end = class_token_at(blob, 2, allow_external=True)
        self.assertEqual(end, len(blob))
        # Old private audits lack TypeRef scope rows. Require independent
        # TypeRef identity evidence in another original method in that case.
        # The original GetAxis MemberRef's scope is always compiler-verified.
        external = {ref: "Rewired.Player"}
        if index.get("type_references"):
            check_external_types(external, index, ASM)
        else:
            identity_sites = [ins["operand"] for body in methods.values() for ins in body.get("instructions", [])
                              if isinstance(ins.get("operand"), dict) and ins["operand"].get("table") == "TypeRef"
                              and ins["operand"].get("rid") == (int(ref, 16) & 0xffffff)]
            self.assertTrue(identity_sites)
            self.assertEqual({row["symbol"] for row in identity_sites}, {"Rewired.Player"})
        roots = [t for t, row in methods.items() if row["type"] == owner_name and row["name"] == "GetAxis"]
        self.assertEqual(len(roots), 1)
        method = methods[roots[0]]
        blob = bytes.fromhex(method["signature_hex"])
        self.assertEqual(blob[:4], b"\x20\x01\x0c\x11")
        enum_type, end = class_token_at(blob, 4)
        self.assertEqual(end, len(blob))
        enum = next(c for c in index["classes"] if c["assembly"] == ASM and c["metadata_token"] == enum_type)
        self.assertEqual(enum["base_type"], "System.Enum")
        self.assertEqual(next(f for f in enum["field_metadata"] if f["name"] == "value__")["signature_hex"], "0608")
        source = emit_c(methods, roots, fields=bind, enum32={enum_type: "08"},
                        ref_types={owner: owner_name, **external}, external_types=external)
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            cc = shlex.split(cc)
            compile_object(source, work / "game.o", cc)
            api = f"cup_aot_{roots[0]:08x}"
            (work / "main.c").write_text(f"""
#include "cuphead_rewired_axes.h"
#include "cuphead_object_arena.h"
#include <stddef.h>
/* Some ARM GCC versions emit this for aggregate zero initialization, even
 * freestanding. The 3DS application uses newlib; this -nostdlib fixture
 * provides only the byte fill the compiler is allowed to require. */
void *memset(void *dst, int value, size_t len) {{
    volatile unsigned char *p = dst;
    while (len--) *p++ = (unsigned char)value;
    return dst;
}}
extern float {api}(unsigned char *, uint32_t);
static CupReplayAxes *active;
static uint32_t tick;
static uint32_t bits(float f) {{ union {{float f; uint32_t u;}} v = {{.f = f}}; return v.u; }}
int cup_rt_rewired_get_axis(const unsigned char *p, uint32_t action, uint32_t *out) {{
    return cup_replay_axes_get(active, p, tick, action, out);
}}
static int game(void *owner, CupReplayAxes *axes, uint32_t frame,
                uint32_t fixed, const CupFixedInput *input) {{
    if (fixed != 0x3c88888au) return 0;
    active = axes;
    tick = frame;
    uint32_t a = bits({api}(owner, 0)), b = bits({api}(owner, 1));
    active = 0;
    return a == input->horizontal_bits && b == input->vertical_bits;
}}
#define CHECK(pred) do {{if (!(pred)) return __LINE__;}} while (0)
int main(void) {{
    _Alignas(8) unsigned char storage[128];
    CupReplayAxes axes = {{0}};
    CupFixedReplay replay;
    CHECK(cup_rt_bind_arena(storage, sizeof storage));
    unsigned char *receiver = cup_rt_new(0x{REWIRED_PLAYER_TAG:08x}u, 4);
    unsigned char *owner = cup_rt_new(0x{int(owner, 16):08x}u, 4);
    CHECK(receiver && owner && cup_rt_store_ref(owner, receiver, 0x{REWIRED_PLAYER_TAG:08x}u));
    CHECK(cup_replay_axes_bind(&axes, receiver, 0x{REWIRED_PLAYER_TAG:08x}u));
    CHECK(cup_fixed_replay_init(&replay, 7, 3, 0x3c88888au));
    CupFixedInput input = {{.horizontal_bits = 0xbf800000u, .vertical_bits = 0x80000000u}};
    CHECK(cup_replay_axes_step(&axes, &replay, 7, &input, game, owner));
    input.horizontal_bits = 0x3f800000u; input.vertical_bits = 0xbf000000u;
    CHECK(cup_replay_axes_step(&axes, &replay, 8, &input, game, owner));
    input.horizontal_bits = 0; input.vertical_bits = 0x3f000000u;
    CHECK(cup_replay_axes_step(&axes, &replay, 9, &input, game, owner));
    CHECK(cup_fixed_replay_finish(&replay));
    return 0;
}}
""")
            native = Path(__file__).resolve().with_name("native")
            (work / "test.ld").write_text("SECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*cc, "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                            "-ffreestanding", "-fno-sanitize=all", "-O2", "-fno-fast-math", "-nostdlib",
                            f"-Wl,-e,main,-T,{work / 'test.ld'}", "-I", str(native),
                            str(work / "game.o"), str(work / "main.c"),
                            *(str(native / n) for n in ("cuphead_object_arena.c",
                               "cuphead_fixed_replay.c", "cuphead_rewired_axes.c")),
                            "-o", str(work / "test.elf")], check=True)
            fixed_test.FixedTimeTests.run_elf(self, work / "test.elf")


if __name__ == "__main__":
    unittest.main()
