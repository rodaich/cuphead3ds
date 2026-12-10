"""Test scoped camera value ABI without replacing camera rotation/Euler behavior."""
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
    from .test_cuphead_vector2_math import fixture_index, member, method, CTOR, X
    from .cuphead_arm11_aot import (Unsupported, audit_camera_values, class_token_at, emit_c,
                                  read_methods, unity_camera_member, unity_transform_rotation)
except ImportError:
    import test_cuphead_fixed_time as fixed_test
    from test_cuphead_vector2_math import fixture_index, member, method, CTOR, X
    from cuphead_arm11_aot import (Unsupported, audit_camera_values, class_token_at, emit_c,
                                 read_methods, unity_camera_member, unity_transform_rotation)

ASM = "Assembly-CSharp.dll"
TWO, THREE, QUAT, TRANSFORM = "0x01000001", "0x01000002", "0x01000003", "0x01000004"
N3, NQ = "UnityEngine.Vector3", "UnityEngine.Quaternion"
CAMERA = {N3: THREE, NQ: QUAT}
EXT = {TWO: "UnityEngine.Vector2", THREE: N3, QUAT: NQ}
SIZES = {TWO: 8, THREE: 12, QUAT: 16}
TO3 = member("UnityEngine.Vector2::op_Implicit", "000111091105")
TO2 = member("UnityEngine.Vector2::op_Implicit", "000111051109")
Z = member(N3 + "::z", "060c")
W = member(NQ + "::w", "060c")
QCTOR = member(NQ + "::.ctor", "2004010c0c0c0c")
ROTATION = member("UnityEngine.Transform::get_rotation", "2000110d")


def camera_index():
    data = fixture_index()
    for j, (name, tref, fields) in enumerate(((N3, THREE, "xyz"), (NQ, QUAT, "xyzw")), 17):
        data["classes"].append(dict(assembly="UnityEngine.CoreModule.dll", full_name=name,
                                    base_type="System.ValueType", layout_kind="sequential",
                                    metadata_token=f"0x020000{j:02x}", field_metadata=[
                                        dict(name=f, signature_hex="060c", static=False) for f in fields]))
        data["type_references"].append(dict(assembly=ASM, full_name=name,
                                            scope_assembly="UnityEngine.CoreModule", metadata_token=tref))
    data["type_references"].append(dict(assembly=ASM, full_name="UnityEngine.Transform",
                                        scope_assembly="UnityEngine.CoreModule", metadata_token=TRANSFORM))
    return data


class CameraValueTests(unittest.TestCase):
    def test_rejects_shape_width_and_non_scoped_conversions(self):
        self.assertEqual(audit_camera_values(camera_index(), EXT, SIZES), CAMERA)
        with self.assertRaisesRegex(Unsupported, "correctly sized"):
            audit_camera_values(camera_index(), EXT, dict(SIZES, **{QUAT: 12}))
        data = camera_index()
        data["classes"][2]["field_metadata"].reverse()
        with self.assertRaisesRegex(Unsupported, "ordered binary32 payload"):
            audit_camera_values(data, EXT, SIZES)
        self.assertEqual(unity_camera_member(TO3, CAMERA, TWO, SIZES),
                         ("convert", "val:" + TWO, "val:" + THREE))
        self.assertIsNone(unity_camera_member(dict(TO3, scope_assembly="UnityEngine.Physics2DModule"),
                                              CAMERA, TWO, SIZES))
        self.assertIsNone(unity_camera_member(dict(TO3, signature_hex="0001110d1105"), CAMERA, TWO, SIZES))

    def test_rotation_signature_binds_exact_external_quaternion(self):
        self.assertTrue(unity_transform_rotation(ROTATION, QUAT))
        self.assertFalse(unity_transform_rotation(ROTATION, THREE))
        self.assertFalse(unity_transform_rotation(dict(ROTATION, scope_assembly="Other"), QUAT))
        self.assertFalse(unity_transform_rotation(dict(ROTATION, signature_hex="2000110d00"), QUAT))

    def test_original_camera_axis_still_needs_real_transform_rotation(self):
        audit = os.getenv("CUPHEAD_PRIVATE_AUDIT")
        if not audit:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT")
        folder = Path(audit)
        methods = read_methods(folder / "methods.jsonl", ASM)
        index = json.loads((folder / "types.json").read_text())
        classes = {row["full_name"]: row for row in index["classes"] if row["assembly"] == ASM}
        motor = classes["PlayerInput"]
        settings = classes["SettingsData"]
        owner, settings_owner = motor["metadata_token"], settings["metadata_token"]
        layout = {}
        ref_map = {owner: "PlayerInput", settings_owner: "SettingsData"}
        external = {"0x0100000b": "UnityEngine.Vector2", "0x01000008": N3, "0x0100003a": NQ}
        sizes = {"0x0100000b": 8, "0x01000008": 12, "0x0100003a": 16}
        for cls, name, offset, size, ref_name in [
            (motor, "<actions>k__BackingField", 0, 12, "Rewired.Player"),
            (motor, "canRotateInput", 4, 12, None),
            (motor, "cameraTransform", 8, 12, "UnityEngine.Transform"),
            (settings, "rotateControlsWithCamera", 0, 4, None),
        ]:
            field = next(f for f in cls["field_metadata"] if f["name"] == name)
            sig = field["signature_hex"]
            layout[field["metadata_token"]] = dict(owner=cls["full_name"], owner_token=cls["metadata_token"],
                                                   symbol=f"{cls['full_name']}::{name}", signature_hex=sig,
                                                   offset=offset, object_size=size)
            if ref_name:
                tref, _ = class_token_at(bytes.fromhex(sig), 2, allow_external=True)
                ref_map[tref] = external[tref] = ref_name
        token = next(t for t, m in methods.items() if m["type"] == "PlayerInput" and m["name"] == "GetAxisInt")
        # The private legacy audit lacks TypeRef scopes/layout flags. These
        # explicit fixture bindings only check the original lowering frontier.
        with self.assertRaisesRegex(Unsupported, "UnityEngine.Transform::get_rotation"):
            emit_c(methods, [token], fields=layout, enum32={"0x02000aca": "08"}, ref_types=ref_map,
                   external_types=external, value_types=sizes, vector2_math="0x0100000b",
                   camera_values={N3: "0x01000008", NQ: "0x0100003a"})

    def test_cli_conversions_and_quaternion_abi_arm11(self):
        cc = os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC")
        roots = [
            method(0x06000001, "00020c0c0c",
                   [("ldarg.0",), ("ldarg.1",), ("newobj", CTOR), ("call", TO3), ("stloc.0",),
                    ("ldloca.s", 0), ("ldfld", Z), ("ret",)], "07011109"),
            method(0x06000002, "00020c0c0c",
                   [("ldarg.0",), ("ldarg.1",), ("newobj", CTOR), ("call", TO3), ("call", TO2),
                    ("stloc.0",), ("ldloca.s", 0), ("ldfld", X), ("ret",)]),
            method(0x06000003, "00040c0c0c0c0c",
                   [("ldarg.0",), ("ldarg.1",), ("ldarg.2",), ("ldarg.3",), ("newobj", QCTOR),
                    ("stloc.0",), ("ldloca.s", 0), ("ldfld", W), ("ret",)], "0701110d"),
            method(0x06000004, "00010c1211",
                   [("ldarg.0",), ("callvirt", ROTATION), ("stloc.0",), ("ldloca.s", 0),
                    ("ldfld", W), ("ret",)], "0701110d"),
        ]
        cli = Path(__file__).resolve().parents[1] / "builder_cli.py"
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work / "index.json").write_text(json.dumps(camera_index()))
            (work / "layout.json").write_text(json.dumps(dict(assembly=ASM, fields={},
                                                            external_types=EXT | {TRANSFORM: "UnityEngine.Transform"},
                                                            ref_types={TRANSFORM: "UnityEngine.Transform"},
                                                            unity_registry=True, value_types=SIZES,
                                                            unity_vector2_math=True, unity_camera_values=True)))
            (work / "body.jsonl").write_text("".join(json.dumps(row) + "\n" for row in roots))
            subprocess.run([sys.executable, str(cli), "cuphead", "arm11-aot", str(work / "body.jsonl"),
                            "--type-index", str(work / "index.json"), "--layout", str(work / "layout.json"),
                            "--cc", cc, "--output", str(work / "game.o"),
                            *[x for row in roots for x in ("--method", row["metadata_token"])]], check=True)
            (work / "main.c").write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
typedef unsigned int u32;
extern float cup_aot_06000004(unsigned char *);
extern float cup_aot_06000001(float, float), cup_aot_06000002(float, float);
extern float cup_aot_06000003(float, float, float, float);
static u32 bits(float f) { union {float f;u32 u;} v = {.f=f}; return v.u; }
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
int main(void) {
   CHECK(bits(cup_aot_06000001(-5.f,4.f)) == 0);
   CHECK(bits(cup_aot_06000002(-0.f,4.f)) == 0x80000000u);
   CHECK(cup_aot_06000002(3.f,4.f) == 3.f);
   CHECK(cup_aot_06000003(1.f,2.f,3.f,4.f) == 4.f);
   CHECK(bits(cup_aot_06000003(1.f,2.f,3.f,-0.f)) == 0x80000000u);
   unsigned char storage[96] __attribute__((aligned(8)));
   CHECK(cup_rt_bind_arena(storage, sizeof storage));
   unsigned char *owner = cup_rt_new(0x02000001u, 4);
   unsigned char *transform = cup_rt_new(0x02fffffeu, 4);
   CHECK(owner && transform && cup_u_register(owner, owner) && cup_u_register(transform, owner));
   const u32 actual_world[4] = {0, 0, 0x3f800000u, 0x80000000u};
   CHECK(cup_u_publish_transform_rotation(transform, 0x02fffffeu, actual_world));
   CHECK(bits(cup_aot_06000004(transform)) == 0x80000000u);
   return 0;
}
""")
            (work / "test.ld").write_text("SECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            native = Path(__file__).resolve().with_name("native")
            subprocess.run([*shlex.split(cc), "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                            "-ffreestanding", "-fno-sanitize=all", "-O2", "-nostdlib",
                            f"-Wl,-e,main,-T,{work / 'test.ld'}", "-I", str(native), str(work / "game.o"),
                            str(work / "main.c"), str(native / "cuphead_object_arena.c"),
                            str(native / "cuphead_unity_objects.c"), "-o", str(work / "test.elf")], check=True)
            fixed_test.FixedTimeTests.run_elf(self, work / "test.elf")


if __name__ == "__main__":
    unittest.main()
