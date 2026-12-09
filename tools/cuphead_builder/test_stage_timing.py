import pathlib
import tempfile
import unittest
from types import SimpleNamespace

try:
    from .cuphead_stage_timing import StageIndexError, fixed_bits, stage_timing
except ImportError:
    from cuphead_stage_timing import StageIndexError, fixed_bits, stage_timing


class StageTimingTests(unittest.TestCase):
    def test_exact_original_float_representation(self):
        self.assertEqual(fixed_bits({"Fixed Timestep": 0.02}), 0x3ca3d70a)
        self.assertEqual(fixed_bits({"Fixed Timestep": 0.03125}), 0x3d000000)

    def test_rejects_unproven_fallbacks_and_nonpositive_values(self):
        for value in (0, -0.0, -0.02, float("inf"), float("nan"), 1.1, "0.02"):
            with self.subTest(value=value), self.assertRaises(StageIndexError):
                fixed_bits({"Fixed Timestep": value})
        with self.assertRaises(StageIndexError):
            fixed_bits({"m_FixedDeltaTime": 0.02})

    def test_gets_only_the_unique_time_manager(self):
        with tempfile.TemporaryDirectory() as directory:
            root = pathlib.Path(directory)
            path = root / "globalgamemanagers"
            path.write_bytes(b"x")
            assert path.is_file()
            tm = SimpleNamespace(type=SimpleNamespace(name="TimeManager"),
                                 parse_as_dict=lambda: {"Fixed Timestep": 0.02})
            self.assertEqual(stage_timing(root, lambda p: SimpleNamespace(objects=[tm])),
                             {"schema": 1, "time_manager_container": "globalgamemanagers",
                              "fixed_seconds_binary32": "0x3ca3d70a"})
            with self.assertRaisesRegex(StageIndexError, "found 2"):
                stage_timing(root, lambda p: SimpleNamespace(objects=[tm, tm]))
