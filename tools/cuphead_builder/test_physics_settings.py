import unittest

try:
    from .cuphead_physics_settings import settings, StageIndexError
except ImportError:
    from cuphead_physics_settings import settings, StageIndexError


class PhysicsSettingsTests(unittest.TestCase):
    def fixture(self):
        return ({"m_QueriesHitTriggers": False, "m_QueriesStartInColliders": True,
                 "m_AutoSyncTransforms": True, "m_AutoSimulation": True,
                 "m_Gravity": {"x": -0.0, "y": -10.0}},
                {"layers": [""]*20 + ["OriginalCollisionLayer"] + [""]*11})

    def test_preserves_queried_values_no_default(self):
        result = settings(*self.fixture())
        self.assertFalse(result["scene_physics_query_flags"]["m_QueriesHitTriggers"])
        self.assertEqual(result["ground_layer_name"], "OriginalCollisionLayer")
        self.assertEqual(result["project_gravity_xy_binary32"], ["0x80000000", "0xc1200000"])

    def test_missing_scene_settings_fail_closed(self):
        p, t = self.fixture()
        p.pop("m_QueriesHitTriggers")
        with self.assertRaisesRegex(StageIndexError, "flags"):
            settings(p, t)
        p, t = self.fixture()
        t["layers"][20] = ""
        with self.assertRaisesRegex(StageIndexError, "layer names"):
            settings(p, t)
        p, t = self.fixture()
        p["m_Gravity"]["x"] = float("inf")
        with self.assertRaisesRegex(StageIndexError, "nonfinite"):
            settings(p, t)
