"""Test the original managed Unity Euler wrapper with an explicit radians fixture."""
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
    from .test_cuphead_camera_values import CAMERA, EXT, SIZES, TWO, camera_index
    from .test_cuphead_vector2_math import member, method
    from .cuphead_arm11_aot import Unsupported, core_euler_source, read_methods, unity_camera_member
except ImportError:
    import test_cuphead_fixed_time as fixed_test
    from test_cuphead_camera_values import CAMERA, EXT, SIZES, TWO, camera_index
    from test_cuphead_vector2_math import member, method
    from cuphead_arm11_aot import Unsupported, core_euler_source, read_methods, unity_camera_member

CORE = "UnityEngine.CoreModule.dll"
EULER = member("UnityEngine.Quaternion::get_eulerAngles", "20001109")


class EulerWrapperTests(unittest.TestCase):
    def test_scoped_signature_is_exact(self):
        self.assertEqual(unity_camera_member(EULER, CAMERA, TWO, SIZES)[0], "euler")
        self.assertIsNone(unity_camera_member(dict(EULER, signature_hex="00001109"), CAMERA, TWO, SIZES))
        self.assertIsNone(unity_camera_member(dict(EULER, scope_assembly="Other"), CAMERA, TWO, SIZES))

    def test_actual_managed_wrapper_with_fixture_radians_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        idx_path, source_path = folder / "types.json", folder / "methods.jsonl"
        index = json.loads(idx_path.read_text())
        selected = [r for r in index["classes"] if r["assembly"] == CORE and r["full_name"] in
                    ("UnityEngine.Quaternion", "UnityEngine.Vector3")]
        self.assertEqual(len(selected), 2)
        legacy = any("layout_kind" not in r for r in selected)
        if legacy:
            with self.assertRaisesRegex(Unsupported, "audited CoreModule sequential"):
                core_euler_source({}, index)
        # Audit compiled helper's proof against modified internal method flags.
        scope_fixture = {"classes": [dict(r, layout_kind="sequential") if legacy else r for r in selected]}
        methods = read_methods(source_path, CORE)
        internal = next(m for m in methods.values() if m["name"] == "INTERNAL_CALL_Internal_ToEulerRad")
        saved = internal["implementation_flags"]
        internal["implementation_flags"] = ""
        with self.assertRaisesRegex(Unsupported, "not an original Unity internal call"):
            core_euler_source(methods, scope_fixture)
        internal["implementation_flags"] = saved
        self.assertIn("if (!cup_u_quaternion_to_euler_rad(", core_euler_source(methods, scope_fixture))
        cli = Path(__file__).resolve().parents[1] / "builder_cli.py"
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            if legacy:
                idx_path = work / "legacy-layout-fixture.json"
                idx_path.write_text(json.dumps(scope_fixture))
            subprocess.run([sys.executable, str(cli), "cuphead", "arm11-aot", str(source_path),
                            "--assembly", CORE, "--type-index", str(idx_path), "--cc", cc,
                            "--unity-quaternion-euler-helper", "--output", str(work / "core.o")], check=True)

            call = method(0x0600091e, "00011109110d", [
                ("ldarg.0",), ("stloc.0",), ("ldloca.s", 0), ("call", EULER), ("ret",),
            ], "0701110d")
            (work / "index.json").write_text(json.dumps(camera_index()))
            (work / "layout.json").write_text(json.dumps(dict(assembly="Assembly-CSharp.dll", fields={},
                external_types=EXT, value_types=SIZES, unity_vector2_math=True, unity_camera_values=True)))
            (work / "body.jsonl").write_text(json.dumps(call) + "\n")
            subprocess.run([sys.executable, str(cli), "cuphead", "arm11-aot", str(work / "body.jsonl"),
                            "--type-index", str(work / "index.json"), "--layout", str(work / "layout.json"),
                            "--cc", cc, "--output", str(work / "game.o"),
                            "--method", call["metadata_token"]], check=True)

            # These are injected deterministic radians, not recorded
            # results from a Unity engine or an Euler implementation.
            (work / "main.c").write_text("""
typedef unsigned int u32;
typedef struct {u32 w[4];} Q;
typedef struct {u32 w[3];} V;
extern V cup_aot_0600091e(Q);
static unsigned calls;
static u32 bits(float f) { union {float f;u32 u;} v = {.f=f}; return v.u; }
static float as_float(u32 u) { union {float f;u32 u;} v = {.u=u}; return v.f; }
int cup_u_quaternion_to_euler_rad(const u32 *q, u32 *v) {
    ++calls;
    if (q[0] || q[1]!=0x80000000u || q[2]!=0x3f000000u || q[3]!=0x3f800000u) return 0;
    v[0]=0xbfc90fdbu; /* -pi/2: expect 270 degrees */
    v[1]=0x40c90fdbu; /* 2pi: expect 0 degrees */
    v[2]=bits(-0.00001f); /* original threshold permits a small negative angle */
    return 1;
}
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
int main(void) {
    Q q = {{0,0x80000000u,0x3f000000u,0x3f800000u}};
    V result = cup_aot_0600091e(q);
    CHECK(calls == 1 && result.w[0] == bits(270.f) && result.w[1] == 0);
    float z=as_float(result.w[2]);
    CHECK(z < -.0005f && z > -.0006f);
    return 0;
}
""")
            (work / "test.ld").write_text("SECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*shlex.split(cc), "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                            "-ffreestanding", "-fno-sanitize=all", "-O2", "-nostdlib",
                            f"-Wl,-e,main,-T,{work / 'test.ld'}", str(work / "core.o"),
                            str(work / "game.o"), str(work / "main.c"), "-o", str(work / "test.elf")], check=True)
            fixed_test.FixedTimeTests.run_elf(self, work / "test.elf")


if __name__ == "__main__":
    unittest.main()
