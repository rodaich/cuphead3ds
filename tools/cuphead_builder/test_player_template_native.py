"""Synthetic structural fixture; optional execution on an ARM11 CPU emulator."""
import os
import unittest

try:
    from .cuphead_player_template_native import (check_player_template_native, fixture_tables,
                                                  PlayerTemplateNativeError, source_for)
    from .cuphead_player_template import plan_private_player_template
    from .test_player_template import fixture
except ImportError:
    from cuphead_player_template_native import (check_player_template_native, fixture_tables,
                                                 PlayerTemplateNativeError, source_for)
    from cuphead_player_template import plan_private_player_template
    from test_player_template import fixture


class PlayerTemplateNativeTests(unittest.TestCase):
    def plan(self):
        return plan_private_player_template(fixture()[0])

    def test_preflight_order_binary32_signed_zero_and_private_source(self):
        parents, self_flags, kinds, layers, poses, comps = fixture_tables(self.plan())
        self.assertEqual((parents,self_flags,kinds),([0xffffffff,0],[1,0],[1,1]))
        self.assertEqual(poses[0][0][0],0x80000000)
        self.assertEqual(comps[0],(0,0x02fffffe))
        self.assertEqual(comps[-1],(1,0x02fffffe))
        code, summary = source_for(self.plan())
        self.assertIn("0x80000000u",code)
        self.assertNotIn("resources.assets",code)
        self.assertNotIn("LevelPlayerMotor",code)
        self.assertFalse(summary["covers_runtime_instantiation"])
        self.assertFalse(summary["covers_reference_materialization"])

    def test_wrong_parent_slot_and_nonfinite_pose_fail(self):
        data = self.plan()
        data["owners"][0]["components"][0]["ordinal"] = 1
        with self.assertRaisesRegex(PlayerTemplateNativeError,"component_order"):
            fixture_tables(data)
        data = self.plan()
        data["owners"][1]["parent_transform"] = None
        with self.assertRaisesRegex(PlayerTemplateNativeError,"parent_order"):
            fixture_tables(data)
        data = self.plan()
        data["owners"][0]["local_pose_words"]["m_LocalScale"] = (1, 0x7fc00000, 1)
        with self.assertRaisesRegex(PlayerTemplateNativeError,"template_pose"):
            fixture_tables(data)

    @unittest.skipUnless(os.getenv("ARM11_CC"), "set ARM11_CC")
    def test_exact_structural_plan_on_arm11(self):
        result = check_player_template_native(self.plan(), os.environ["ARM11_CC"],
                                               os.getenv("CUPHEAD_PREFAB_FIXTURE_NATIVE"))
        self.assertEqual(result["verified_native_owner_rows"],2)
        self.assertEqual(result["verified_native_component_rows"],11)
        self.assertEqual(result["verified_native_activity_pose_rows"],2)


if __name__=="__main__":
    unittest.main()
