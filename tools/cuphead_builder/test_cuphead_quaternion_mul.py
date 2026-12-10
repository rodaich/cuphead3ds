"""Link the exact audited original CoreModule body into a game-side ABI fixture."""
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
    from .test_cuphead_vector2_math import member, method
    from .test_cuphead_camera_values import CAMERA, EXT, SIZES, THREE, TWO, camera_index
    from .cuphead_arm11_aot import Unsupported, core_quaternion_source, unity_camera_member
except ImportError:
    import test_cuphead_fixed_time as fixed_test
    from test_cuphead_vector2_math import member, method
    from test_cuphead_camera_values import CAMERA, EXT, SIZES, THREE, TWO, camera_index
    from cuphead_arm11_aot import Unsupported, core_quaternion_source, unity_camera_member

CORE = "UnityEngine.CoreModule.dll"
MUL = member("UnityEngine.Quaternion::op_Multiply", "00021109110d1109")
X = member("UnityEngine.Vector3::x", "060c")
Y = member("UnityEngine.Vector3::y", "060c")


class QuaternionTests(unittest.TestCase):
    def test_rejects_other_quaternion_overloads(self):
        self.assertEqual(unity_camera_member(MUL, CAMERA, TWO, SIZES)[0], "rotate")
        self.assertIsNone(unity_camera_member(dict(MUL, signature_hex="0002110d110d110d"),
                                              CAMERA, TWO, SIZES))
        self.assertIsNone(unity_camera_member(dict(MUL, scope_assembly="Other"),
                                              CAMERA, TWO, SIZES))

    def test_actual_quaternion_body_and_linked_call_on_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        index_path = folder / "types.json"
        input_path = folder / "methods.jsonl"
        compiler = shlex.split(cc)
        index = json.loads(index_path.read_text())
        selected = [r for r in index["classes"] if r["assembly"] == CORE and
                    r["full_name"] in ("UnityEngine.Quaternion", "UnityEngine.Vector3")]
        self.assertEqual(len(selected), 2)
        # A legacy audit can validate and execute the untouched original
        # body with the explicit test ABI, but cannot prove layout flags
        # for production. The standalone production helper CLI never
        # manufactures/mends such metadata.
        legacy = any("layout_kind" not in r for r in selected)
        if legacy:
            with self.assertRaisesRegex(Unsupported, "audited CoreModule sequential"):
                core_quaternion_source({}, index)
        cli = Path(__file__).resolve().parents[1] / "builder_cli.py"
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            if legacy:
                fixture = {"classes": [dict(r, layout_kind="sequential") for r in selected]}
                index_path = work / "fixture-core-layout.json"
                index_path.write_text(json.dumps(fixture))
            subprocess.run([sys.executable, str(cli), "cuphead", "arm11-aot", str(input_path),
                            "--assembly", CORE, "--type-index", str(index_path), "--cc", cc,
                            "--unity-quaternion-vector-helper", "--output", str(work / "core.o")], check=True)

            # Caller-side methods use synthetic game TypeRefs and link
            # only through the emitted named adapter, never by module RID.
            roots = [method(t, "00020c110d1109", [("ldarg.0",), ("ldarg.1",), ("call", MUL), ("stloc.0",),
                                                  ("ldloca.s", 0), ("ldfld", field), ("ret",)], "07011109")
                     for t, field in ((0x0600093c, X), (0x06000001, Y))]
            (work / "index.json").write_text(json.dumps(camera_index()))
            (work / "layout.json").write_text(json.dumps(dict(assembly="Assembly-CSharp.dll", fields={},
               external_types=EXT, value_types=SIZES, unity_vector2_math=True, unity_camera_values=True)))
            (work / "body.jsonl").write_text("".join(json.dumps(row) + "\n" for row in roots))
            subprocess.run([sys.executable, str(cli), "cuphead", "arm11-aot", str(work / "body.jsonl"),
                            "--type-index", str(work / "index.json"), "--layout", str(work / "layout.json"),
                            "--cc", cc, "--output", str(work / "game.o"),
                            *[x for row in roots for x in ("--method", row["metadata_token"])]], check=True)
            (work / "main.c").write_text("""
typedef unsigned int u32;
typedef struct {u32 w[4];} Q;
typedef struct {u32 w[3];} V;
extern float cup_aot_0600093c(Q,V), cup_aot_06000001(Q,V);
extern void cup_u_quaternion_mul_vector3(u32 *, const u32 *, const u32 *);
static u32 bits(float f) { union {float f;u32 u;} v = {.f=f}; return v.u; }
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
int main(void) {
    Q q = {{0,0,0,0x3f800000u}};
    V v = {{0x3f800000u,0,0x40400000u}}, out;
    CHECK(cup_aot_0600093c(q,v) == 1.f && cup_aot_06000001(q,v) == 0.f);
    cup_u_quaternion_mul_vector3(out.w,q.w,v.w);
    CHECK(out.w[0] == v.w[0] && out.w[1] == v.w[1] && out.w[2] == v.w[2]);
    q.w[2] = 0x3f800000u; q.w[3] = 0; /* 180-degree rotation about z */
    CHECK(cup_aot_0600093c(q,v) == -1.f && cup_aot_06000001(q,v) == 0.f);
    q.w[2] = q.w[3] = 0x3f3504f3u; /* normalized 90 degrees to binary32 precision */
    float x = cup_aot_0600093c(q,v), y = cup_aot_06000001(q,v);
    CHECK(x > -.000001f && x < .000001f && y > .999999f && y < 1.000001f);
    q.w[2] = q.w[3] = 0x3f000000u; /* original helper doesn't normalize */
    CHECK(bits(cup_aot_0600093c(q,v)) == 0x3f000000u);
    CHECK(bits(cup_aot_06000001(q,v)) == 0x3f000000u);
    return 0;
}
""")
            (work / "test.ld").write_text("SECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                            "-ffreestanding", "-fno-sanitize=all", "-O2", "-nostdlib",
                            f"-Wl,-e,main,-T,{work / 'test.ld'}", str(work / "core.o"),
                            str(work / "game.o"), str(work / "main.c"), "-o", str(work / "test.elf")], check=True)
            fixed_test.FixedTimeTests.run_elf(self, work / "test.elf")


if __name__ == "__main__":
    unittest.main()
