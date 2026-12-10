"""Test private Animator settings readback, not animation playback."""
import os
import unittest

try:
    from .cuphead_prefab_animator_source import (
        animator_setting_words, AnimatorSourceError, verify_animator_settings_arm11, SERIALIZED_FIELDS)
    from .cuphead_player_template import plan_private_player_template
    from .test_player_template import fixture, node, ref
except ImportError:
    from cuphead_prefab_animator_source import (
        animator_setting_words, AnimatorSourceError, verify_animator_settings_arm11, SERIALIZED_FIELDS)
    from cuphead_player_template import plan_private_player_template
    from test_player_template import fixture, node, ref


FIELDS = dict(zip(SERIALIZED_FIELDS,(True,0,True,False,1,-2**31,2**31-1)))


def prefab():
    graph, game, _ = fixture()
    animator = node(64, "Animator",[ref("/m_GameObject",game["path_id"],"GameObject")],
                    file=game["file"],**FIELDS)
    graph["external_closure"]["nodes"].append(animator)
    game["references"].append(ref(f"/m_Component/{len(game['references'])}/component",64,"Animator"))
    return graph,animator


class AnimatorSettingsTests(unittest.TestCase):
    def test_exact_signed_modes_and_flags(self):
        self.assertEqual(animator_setting_words(FIELDS),(1,0,1,0,1,0x80000000,0x7fffffff))

    def test_refuses_missing_non_boolean_or_wrong_mode_width(self):
        for key in SERIALIZED_FIELDS:
            bad = FIELDS.copy()
            del bad[key]
            with self.subTest(key=key), self.assertRaises(AnimatorSourceError):
                animator_setting_words(bad)
        for change in ({"m_CullingMode":True},{"m_UpdateMode":2**31},{"m_UpdateMode":1.0},
                       {"m_Enabled":2},{"m_LinearVelocityBlending":-1}):
            with self.subTest(change=change), self.assertRaises(AnimatorSourceError):
                animator_setting_words(FIELDS | change)

    def test_uses_only_verified_decoded_template_component(self):
        graph,animator=prefab()
        def member():
            return plan_private_player_template(graph)["owners"][0]["components"][-1]
        self.assertEqual(member()["private_animator_settings"], animator_setting_words(FIELDS))
        animator["status"]="script_header"
        self.assertNotIn("private_animator_settings",member())
        animator["status"]="decoded"
        del animator["fields"]["m_HasTransformHierarchy"]
        self.assertNotIn("private_animator_settings",member())

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_original_shape_values_round_trip_arm11(self):
        graph,animator=prefab()
        def checks():
            return verify_animator_settings_arm11(plan_private_player_template(graph),os.environ["ARM11_CC"])
        self.assertEqual(checks(), {"total_animator_rows":1,"verified_authored_settings_rows":1,
                                  "covers_controller_binding":False,"covers_playback":False})
        del animator["fields"]["m_AllowConstantClipSamplingOptimization"]
        self.assertEqual(checks()["verified_authored_settings_rows"],0)
