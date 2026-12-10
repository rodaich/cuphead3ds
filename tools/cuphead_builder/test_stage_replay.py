import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


CLI = Path(__file__).with_name("cuphead_stage_replay.py")


def fixture(platform, clock=None):
    rows = [
        {"kind": "header", "version": 1, "platform": platform, "stage": "fixture",
         "game_revision": "fixture-r1", "input_sha256": "b" * 64, "tick_hz": 60,
         "start_tick": 7, "tick_count": 2},
        {"kind": "tick", "tick": 7, "state": {"position": [0.0, 5.0], "grounded": True, "x/y": 2.5},
         "events": [{"type": "jump", "payload": 4}, {"type": "dash", "payload": 5}]},
        {"kind": "tick", "tick": 8, "state": {"position": [1.0, 5.0], "grounded": False, "x/y": 2.5}, "events": []},
        {"kind": "end", "ticks": 2},
    ]
    if clock is not None:
        rows[0].update(version=2, fixed_seconds_binary32=clock)
    return rows


class ReplayTests(unittest.TestCase):
    def invoke(self, edit=lambda rows: None, *flags, suffix="", clock=None):
        with TemporaryDirectory() as tmp:
            a, b = (Path(tmp) / n for n in ("win.jsonl", "arm.jsonl"))
            arm = fixture("arm11", clock)
            edit(arm)
            for path, rows in ((a, fixture("windows", clock)), (b, arm)):
                data = "".join(json.dumps(r) + "\n" for r in rows)
                path.write_text(data + (suffix if path == b else ""), encoding="utf-8")
            return subprocess.run([sys.executable, str(CLI), str(a), str(b), *flags],
                                  text=True, capture_output=True, check=False)

    def mismatch(self, result, hint):
        self.assertEqual(result.returncode, 1, result)
        self.assertIn(hint, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_exact(self):
        result = self.invoke()
        self.assertEqual(result.returncode, 0, result)
        self.assertIn("2 ticks", result.stdout)

    def test_original_clock_rejects_nominal_rate_and_computationally_close_clock(self):
        flags = ("--original-clock-bits", "0x3c88888a")
        self.mismatch(self.invoke(lambda _: None, *flags), "independently verified original clock")
        self.mismatch(self.invoke(lambda _: None, *flags, clock="0x3c888889"),
                      "independently verified original clock")
        self.assertEqual(self.invoke(lambda _: None, *flags, clock="0x3c88888a").returncode, 0)
        self.mismatch(self.invoke(lambda r: r[0].update(fixed_seconds_binary32="0x3c888889"),
                                  clock="0x3c88888a"), "/header/fixed_seconds_binary32")
        self.mismatch(self.invoke(lambda r: r[0].update(fixed_seconds_binary32="0x7fc00000"),
                                  clock="0x3c88888a"), "invalid binary32")

    def test_out_of_order_and_truncated_ticks(self):
        self.mismatch(self.invoke(lambda r: r[1].update(tick=8)), "expected tick 7")
        self.mismatch(self.invoke(lambda r: r.pop(2)), "tick 8: arm11")
        self.mismatch(self.invoke(lambda r: r.pop()), "missing end row")
        self.mismatch(self.invoke(suffix="\n"), "unexpected row after end")

    def test_trace_provenance_must_match(self):
        self.mismatch(self.invoke(lambda r: r[0].update(input_sha256="f" * 64)), "/header/input_sha256")

    def test_missing_and_out_of_order_events_are_not_tolerated(self):
        self.mismatch(self.invoke(lambda r: r[1]["events"].pop()), "tick 7: /events: Windows length")
        self.mismatch(self.invoke(lambda r: r[1]["events"].reverse()), "tick 7: /events/0/payload")
        self.mismatch(self.invoke(lambda r: r[1]["events"][0].update(payload=4.0)), "tick 7: /events/0/payload")

    def test_state_tolerance_must_be_explicit_and_all_numerical(self):
        def change(rows):
            rows[1]["state"]["position"][0] = 0.01
        self.mismatch(self.invoke(change), "tick 7: /state/position/0")
        self.mismatch(self.invoke(change, "--abs-tol", "/state/position=0.009"), "/state/position/0")
        self.assertEqual(self.invoke(change, "--abs-tol", "/state/position=0.01").returncode, 0)
        self.mismatch(self.invoke(lambda r: r[1]["state"].update(grounded=1)), "/state/grounded")
        self.mismatch(self.invoke(lambda r: None, "--abs-tol", "/state/grounded=0.5"), "wholly numerical")
        self.mismatch(self.invoke(lambda r: None, "--abs-tol", "/state/missing=0"), "did not match")
        self.assertEqual(self.invoke(lambda r: r[1]["state"].update({"x/y": 2.51}),
                                     "--abs-tol", "/state/x~1y=0.01").returncode, 0)

    def test_invalid_json_and_strict_zero(self):
        self.mismatch(self.invoke(lambda r: r[1]["state"].update(position=[float("nan"), 5])), "nonfinite")
        self.mismatch(self.invoke(lambda r: r[1]["state"].update(position=[-0.0, 5.0])), "/state/position/0")
        self.assertEqual(self.invoke(lambda r: r[1]["state"].update(position=[-0.0, 5.0]),
                                     "--abs-tol", "/state/position=0").returncode, 0)


if __name__ == "__main__":
    unittest.main()
