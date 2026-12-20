import tempfile
import unittest
from pathlib import Path

from .cuphead_opening_effect_observation import GAME_SHA, classify, classify_source


class OriginalWindowsEffectOrderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "identity.private.txt").write_text(
            f"prepatch_managed_sha256={GAME_SHA}\nloaded_engine_sha256={'a'*64}\nmanager_complete=true\n"
        )

    def entry(self, i, frame, kind, src, dst, *, camera=-9, effect=None, fmt=0, srgb=0):
        p = self.root / f"opening-effect-entry-{i:02d}.private.txt"
        p.with_suffix(p.suffix+".entered").touch()
        p.write_text(f"cuphead-opening-effect-entry-v2 {i} {frame} 1 {camera} "
                     f"{effect or 11+kind} {kind} {src} {dst}\nrt 1920 1080 {fmt} 1 1 1 {srgb} 1 0 1 1\nend\n")
        return p

    def pairs(self, order):
        for i in range(3):
            self.entry(i*2, 90+i, order[0], 21+i, -3)
            self.entry(i*2+1, 90+i, order[1], -3, 0)

    def test_grain_then_blur(self):
        self.pairs((1, 2))
        self.assertEqual(classify(self.root), ("grain_then_blur", 3))

    def test_blur_then_grain(self):
        self.pairs((2, 1))
        self.assertEqual(classify(self.root), ("blur_then_grain", 3))

    def test_blur_view_is_independent_of_order_verdict(self):
        self.pairs((1,2))
        self.assertEqual(classify_source(self.root), "only_scoped_argb32")
        self.entry(5,92,2,-3,0,fmt=9,srgb=1)
        self.assertEqual(classify_source(self.root), "other_view_observed")
        self.assertEqual(classify(self.root), ("grain_then_blur",3))

    def test_changing_order_overrides_long_run(self):
        self.pairs((2, 1))
        self.entry(6, 93, 1, 100, -4)
        self.entry(7, 93, 2, -4, 0)
        self.assertEqual(classify(self.root), ("changing_order", 0))

    def test_separate_camera_and_unlinked_target(self):
        self.pairs((1, 2))
        self.entry(5, 92, 2, -3, 0, camera=8)
        self.assertEqual(classify(self.root), ("multiple_camera_scopes", 0))
        self.entry(5, 92, 2, -7, 0)
        self.assertEqual(classify(self.root), ("unlinked_callbacks", 0))

    def test_disjoint_frames_and_unterminated_single(self):
        self.pairs((1, 2))
        self.entry(4, 94, 1, 27, -3)
        self.entry(5, 94, 2, -3, 0)
        self.entry(6, 95, 1, 27, -3)
        self.assertEqual(classify(self.root), ("insufficient_paired_frames", 2))

    def test_different_effect_instances_and_repeated_frame(self):
        self.pairs((1, 2))
        self.entry(5, 92, 2, -3, 0, effect=24)
        self.assertEqual(classify(self.root), ("multiple_effect_instances", 0))
        self.entry(5, 92, 2, -3, 0)
        self.entry(6, 92, 2, -3, 0)
        self.assertEqual(classify(self.root), ("ambiguous_frame", 0))

    def test_missing_and_ambiguous(self):
        self.assertEqual(classify(self.root), ("not_observed", 0))
        self.pairs((1, 2))
        p = self.entry(6, 93, 1, 25, -4)
        p.unlink()
        self.assertEqual(classify(self.root), ("refused", 0))
        p = self.entry(6, 93, 1, 25, -4)
        p.with_suffix(p.suffix+".duplicate").touch()
        self.assertEqual(classify(self.root), ("refused", 0))
