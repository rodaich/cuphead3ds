"""Verify private authored simple-mode SpriteRenderer decoding and ARM storage."""
import os
import unittest

try:
    from .cuphead_player_template import plan_private_player_template
    from .cuphead_prefab_sprite_source import (appearance_words, SpriteSourceError,
                                               verify_sprite_appearance_arm11)
    from .test_player_template import fixture, node, ref
except ImportError:
    from cuphead_player_template import plan_private_player_template
    from cuphead_prefab_sprite_source import (appearance_words, SpriteSourceError,
                                              verify_sprite_appearance_arm11)
    from test_player_template import fixture, node, ref


def renderer_fields():
    return {"m_Enabled": True, "m_FlipX": 0, "m_FlipY": 1, "m_DrawMode": 0,
            "m_SortingLayerID": 0xabcdef01-2**32, "m_SortingOrder": -2,
            "m_Color": dict(r=-0.0,g=4.0,b=1.0,a=0.5)}


def add_renderer():
    graph, game, _ = fixture()
    renderer = node(62, "SpriteRenderer", [ref("/m_GameObject", 20, "GameObject")],
                    file=game["file"], **renderer_fields())
    ordinal = len(game["references"])
    game["references"].append(ref(f"/m_Component/{ordinal}/component", 62, "SpriteRenderer"))
    graph["external_closure"]["nodes"].append(renderer)
    return graph, renderer


class SpriteSourceTests(unittest.TestCase):
    def test_preserves_exact_f32_words_sorting_and_flags(self):
        actual = appearance_words(renderer_fields())
        self.assertEqual(actual, (1,0,1,0,0xabcdef01,0xfffffffe,
                                  (0x80000000,0x40800000,0x3f800000,0x3f000000)))

    def test_refuses_absent_nonfinite_wrong_mode_or_malformed_fields(self):
        for changes in ({"m_DrawMode": 1}, {"m_DrawMode": False}, {"m_Enabled": 2},
                        {"m_Color": dict(r=float("inf"),g=1.0,b=1.0,a=1.0)},
                        {"m_Color": dict(r=0.1,g=1.0,b=1.0,a=1.0)},
                        {"m_Color": dict(r=0,g=1.0,b=1.0,a=1.0)},
                        {"m_SortingOrder": -32769}, {"m_SortingLayerID": 2**32}):
            with self.subTest(changes=changes), self.assertRaises(SpriteSourceError):
                appearance_words(renderer_fields() | changes)
        for key in renderer_fields():
            fields = renderer_fields()
            del fields[key]
            with self.subTest(key=key), self.assertRaises(SpriteSourceError):
                appearance_words(fields)

    def test_only_exact_structural_member_gets_private_words(self):
        graph, renderer = add_renderer()
        def member():
            return plan_private_player_template(graph)["owners"][0]["components"][-1]
        self.assertEqual(member()["simple_sprite_appearance"], appearance_words(renderer_fields()))
        renderer["fields"]["m_DrawMode"] = 2
        self.assertNotIn("simple_sprite_appearance", member())
        renderer["fields"]["m_DrawMode"] = 0
        renderer["status"] = "script_header"
        self.assertNotIn("simple_sprite_appearance", member())

    @unittest.skipUnless(os.getenv("ARM11_CC"), "set ARM11_CC")
    def test_arm11_round_trips_extracted_authored_bits(self):
        graph, renderer = add_renderer()
        result = verify_sprite_appearance_arm11(plan_private_player_template(graph), os.environ["ARM11_CC"])
        self.assertEqual(result["verified_simple_appearance_rows"], 1)
        self.assertEqual(result["total_renderer_rows"], 1)
        self.assertFalse(result["covers_rendering"])
        renderer["fields"]["m_DrawMode"] = 2
        self.assertEqual(verify_sprite_appearance_arm11(
            plan_private_player_template(graph),"notneeded")["verified_simple_appearance_rows"], 0)
