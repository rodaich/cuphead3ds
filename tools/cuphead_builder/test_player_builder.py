import unittest

from tools.cuphead_builder.cuphead_player_builder import sprite_group, EXPECTED


class PlayerBuilderTests(unittest.TestCase):
    def test_only_verified_player_animation_patterns_are_selected(self):
        self.assertEqual(sprite_group("cuphead_idle_0005"), ("idle", 5))
        self.assertEqual(sprite_group("cuphead_run_0016"), ("run", 16))
        self.assertEqual(sprite_group("cuphead_jump_0008"), ("jump", 8))
        self.assertEqual(sprite_group("cuphead_shoot_straight_0003"), ("shoot", 3))

    def test_effects_and_other_characters_are_not_misclassified(self):
        for name in ("mugman_run_0001", "cuphead_jump_dust_b_0001",
                     "cuphead_run_shoot_0001", "cuphead_shoot_up_0001"):
            self.assertEqual(sprite_group(name), (None, None))

    def test_expected_inventory_matches_diagnostic(self):
        self.assertEqual(EXPECTED, {"idle": 5, "run": 16, "jump": 8, "shoot": 3})


if __name__ == "__main__":
    unittest.main()
