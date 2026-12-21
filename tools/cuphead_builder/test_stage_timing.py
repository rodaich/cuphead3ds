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

    def test_interprets_actual_opening_policy_only(self):
        from .cuphead_stage_timing import opening_time_source
        with tempfile.TemporaryDirectory() as directory:
            root=pathlib.Path(directory)
            (root/"globalgamemanagers").write_bytes(b"x")
            original={"Fixed Timestep":0.02,"Maximum Allowed Timestep":0.25,
                      "m_TimeScale":1.0,"Maximum Particle Timestep":0.03125}
            ty=SimpleNamespace(name="TimeManager")
            for name,value in (("m_TimeScale",0.5),("Maximum Allowed Timestep",0.01),
                               ("Maximum Particle Timestep","0.03")):
                with self.subTest(name=name),self.assertRaises(StageIndexError):
                    opening_time_source(root,lambda p: SimpleNamespace(objects=[SimpleNamespace(
                        type=ty,assets_file=SimpleNamespace(unity_version="2017.4.9f1"),
                        parse_as_dict=lambda:original|{name:value})]))
            def factory(version):
                return lambda p:SimpleNamespace(objects=[SimpleNamespace(type=ty,
                    assets_file=SimpleNamespace(unity_version=version),parse_as_dict=lambda:original)])
            with self.assertRaises(StageIndexError):
                opening_time_source(root,factory("2020.3.1f1"))
            self.assertIn("0x3ca3d70a), UINT32_C(0x3e800000), UINT32_C(0x3f800000), UINT32_C(0x3d000000)",
                          opening_time_source(root,factory("2017.4.9f1")))
