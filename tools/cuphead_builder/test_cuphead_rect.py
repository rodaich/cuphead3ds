"""Compile the exact managed CoreModule Rect helpers through the builder CLI."""
import copy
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
    from .cuphead_arm11_aot import Unsupported, core_rect_source
except ImportError:
    import test_cuphead_fixed_time as fixed_test
    from cuphead_arm11_aot import Unsupported, core_rect_source

CORE = "UnityEngine.CoreModule.dll"


class RectTests(unittest.TestCase):
    def test_rejects_unauthoritative_scope_and_layout(self):
        for row in (dict(assembly="Other.dll", layout_kind="sequential"),
                    dict(assembly=CORE, layout_kind="explicit")):
            with self.assertRaisesRegex(Unsupported, "missing scoped sequential UnityEngine.Rect"):
                core_rect_source({}, {"classes": [dict(row, full_name="UnityEngine.Rect",
                                                       base_type="System.ValueType")]})

    def test_original_rect_helper_on_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder, compiler = Path(audit), shlex.split(cc)
        index_path = folder / "types.json"
        selected = [r for r in json.loads(index_path.read_text())["classes"]
                    if r["assembly"] == CORE and r["full_name"] in ("UnityEngine.Rect", "UnityEngine.Vector2")]
        self.assertEqual(len(selected), 2)
        cli = Path(__file__).resolve().parents[1] / "builder_cli.py"
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            if any("layout_kind" not in r for r in selected):
                with self.assertRaisesRegex(Unsupported, "missing scoped sequential"):
                    core_rect_source({}, {"classes": selected})
                # Original IL is untouched; legacy index is supplemented
                # solely for this test. Production CLI requires fresh flags.
                index_path = work / "fixture-core-layout.json"
                index_path.write_text(json.dumps({"classes": [dict(r, layout_kind="sequential") for r in selected]}))
            wrong = copy.deepcopy(json.loads(index_path.read_text()))
            rect = next(r for r in wrong["classes"] if r["full_name"] == "UnityEngine.Rect" and r["assembly"] == CORE)
            rect["field_metadata"][0], rect["field_metadata"][1] = rect["field_metadata"][1], rect["field_metadata"][0]
            with self.assertRaisesRegex(Unsupported, "expected exact ordered"):
                core_rect_source({}, wrong)
            subprocess.run([sys.executable, str(cli), "cuphead", "arm11-aot", str(folder / "methods.jsonl"),
                            "--assembly", CORE, "--type-index", str(index_path), "--cc", cc,
                            "--unity-rect-helper", "--output", str(work / "core.o")], check=True)
            (work / "main.c").write_text("""
typedef unsigned int u32;
typedef unsigned char u8;
extern u32 cup_u_rect_get_xMin(u8 *), cup_u_rect_get_yMin(u8 *),
           cup_u_rect_get_xMax(u8 *), cup_u_rect_get_yMax(u8 *);
extern void cup_u_rect_set_xMin(u8 *, u32), cup_u_rect_set_yMin(u8 *, u32),
            cup_u_rect_set_xMax(u8 *, u32), cup_u_rect_set_yMax(u8 *, u32),
            cup_u_rect_get_center(u32 *, u8 *);
static u32 bits(float f) { union {float f;u32 u;} v = {.f=f}; return v.u; }
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
int main(void) {
    u32 enclosing[] = {0x1234,0,0,0,0,0x5678}, out[2];
    u32 *words = enclosing+1;
    u8 *r = (u8 *)words;
    /* Same ordered Rect updates as original SetColliderPositions; no scene. */
    cup_u_rect_set_xMin(r, bits(-2.f));
    cup_u_rect_set_xMax(r, bits(4.f));
    cup_u_rect_set_yMin(r, bits(-3.f));
    cup_u_rect_set_yMax(r, bits(1.f));
    CHECK(cup_u_rect_get_xMin(r) == bits(-2.f) && cup_u_rect_get_yMin(r) == bits(-3.f));
    CHECK(cup_u_rect_get_xMax(r) == bits(4.f) && cup_u_rect_get_yMax(r) == bits(1.f));
    CHECK(words[2] == bits(6.f) && words[3] == bits(4.f));
    cup_u_rect_get_center(out, r);
    CHECK(out[0] == bits(1.f) && out[1] == bits(-1.f));
    cup_u_rect_set_xMin(r, bits(6.f));
    cup_u_rect_set_yMin(r, bits(5.f));
    CHECK(words[2] == bits(-2.f) && words[3] == bits(-4.f));
    CHECK(cup_u_rect_get_xMax(r) == bits(4.f) && cup_u_rect_get_yMax(r) == bits(1.f));
    cup_u_rect_get_center(out, r);
    CHECK(out[0] == bits(5.f) && out[1] == bits(3.f));
    words[0] = bits(16777216.f); words[2] = bits(1.f);
    cup_u_rect_get_center(out, r);
    CHECK(out[0] == bits(16777216.f));
    cup_u_rect_set_xMin(r, bits(-0.f));
    CHECK(cup_u_rect_get_xMin(r) == bits(-0.f));
    CHECK(words[2] == bits(16777216.f));
    CHECK(enclosing[0] == 0x1234 && enclosing[5] == 0x5678);
    return 0;
}
""")
            (work / "test.ld").write_text("SECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                            "-ffreestanding", "-fno-sanitize=all", "-O2", "-nostdlib",
                            f"-Wl,-e,main,-T,{work / 'test.ld'}", str(work / "core.o"),
                            str(work / "main.c"), "-o", str(work / "test.elf")], check=True)
            fixed_test.FixedTimeTests.run_elf(self, work / "test.elf")
