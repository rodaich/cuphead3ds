import unittest

try:
    from .cuphead_stage_audio import AudioAuditError, group_sources, select_bank_group
except ImportError:
    from cuphead_stage_audio import AudioAuditError, group_sources, select_bank_group


class Graph:
    types = {"a": "AudioSource", "g": "GameObject", "d": "MonoBehaviour", "clip": "AudioClip"}

    def __init__(self, deferred=False):
        self.trees = {"a": {"m_GameObject": "g", "m_audioClip": "clip"},
                      "g": {"m_Component": [{"component": "a"}]},
                      "d": {"m_GameObject": "g"}}
        if deferred:
            self.trees["g"]["m_Component"].append({"component": "d"})

    def kind(self, n):
        return self.types[n]

    def read(self, n):
        return self.trees[n]

    def ownership(self, n):
        return self.trees[n].get("m_GameObject")

    def follow(self, owner, value, expected=None):
        if value == "unresolved":
            raise AudioAuditError("original_audio_reference_unresolved")
        if value is None:
            return None
        if expected is not None and self.types[value] not in expected:
            raise AudioAuditError("original_audio_reference_type_mismatch")
        return value

    def script(self, n):
        return "DeferredAudioSource" if n == "d" else None


class StageAudioTests(unittest.TestCase):
    def test_last_exact_key_wins_across_groups_without_guessing_case(self):
        old = {"key": "player_jump", "sources": []}
        new = {"key": "player_jump", "sources": [{"audio": "a"}]}
        bank = {"sounds": [old], "bgmPlaylist": [new]}
        self.assertIs(select_bank_group(bank, "player_jump"), new)
        bank["sounds"][0]["key"] = "PLAYER_JUMP"
        with self.assertRaisesRegex(AudioAuditError, "normalization_unverified"):
            select_bank_group(bank, "player_jump")

    def test_sources_preserve_order_and_null_vs_unresolved(self):
        group = {"sources": [{"audio": "a"}, {"audio": None}, {"audio": "unresolved"}, {"audio": "a"}]}
        self.assertEqual(group_sources(Graph(), "bank", group), [
            (0, "original_serialized_clip", "clip"), (1, "explicit_null_source", None),
            (2, "original_audio_reference_unresolved", None), (3, "original_serialized_clip", "clip")])

    def test_deferred_does_not_use_present_static_clip(self):
        group = {"sources": [{"audio": "a"}]}
        self.assertEqual(group_sources(Graph(True), "bank", group), [(0, "unproven_deferred_clip", None)])
