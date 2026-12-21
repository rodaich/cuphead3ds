import tempfile
import unittest
from pathlib import Path

from .cuphead_opening_effect_observation import GAME_SHA, classify, classify_start, classify_source, sampling_window


class OriginalWindowsEffectOrderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / "identity.private.txt").write_text(
            f"prepatch_managed_sha256={GAME_SHA}\nloaded_engine_sha256={'a'*64}\nmanager_complete=true\n"
        )

    def entry(self, i, frame, kind, src, dst, *, camera=-9, effect=None, fmt=0, srgb=0, filter_=1, wrap_u=1, wrap_v=1, width=1920):
        p = self.root / f"opening-effect-entry-{i:02d}.private.txt"
        p.with_suffix(p.suffix+".entered").touch()
        p.write_text(f"cuphead-opening-effect-entry-v2 {i} {frame} 1 {camera} "
                     f"{effect or 11+kind} {kind} {src} {dst}\nrt {width} 1080 {fmt} {filter_} {wrap_u} {wrap_v} {srgb} 1 0 1 1\nend\n")
        return p

    def pairs(self, order):
        for i in range(3):
            self.entry(i*2, 90+i, order[0], 21+i, -3)
            self.entry(i*2+1, 90+i, order[1], -3, 0)

    def start(self, i, frame, kind, *, camera=-9, receiver=None, prior=0):
        p = self.root / f"opening-effect-start-{i:02d}.private.txt"
        p.with_suffix(p.suffix+".entered").touch()
        p.write_text(f"cuphead-opening-effect-start-v1 {i} {frame} 1 {camera} "
                     f"{receiver or 11+kind} {kind} {prior}\nend\n")
        return p

    def test_start_and_render_orders_are_distinct(self):
        self.pairs((2, 1))
        self.start(0, 90, 1)
        self.start(1, 90, 2)
        self.assertEqual(classify_start(self.root), "same_frame_grain_before_blur")
        self.assertEqual(classify(self.root), ("blur_then_grain", 3))
        self.start(0, 89, 1)
        self.assertEqual(classify_start(self.root), "grain_earlier_frame")

    def test_start_needs_same_receiver_and_precedes_its_render(self):
        self.pairs((2, 1))
        self.start(0, 90, 1)
        self.start(1, 90, 2, prior=1)
        self.assertEqual(classify_start(self.root), "inconsistent_start_time")
        self.start(1, 90, 2, receiver=17)
        self.assertEqual(classify_start(self.root), "wrong_receiver")
        self.start(1, 90, 2, camera=17)
        self.start(0, 90, 1, camera=17)
        self.assertEqual(classify_start(self.root), "wrong_camera")

    def test_incomplete_or_repeated_starts_do_not_publish_order(self):
        self.assertEqual(classify_start(self.root), "not_observed")
        self.start(0, 89, 1)
        self.assertEqual(classify_start(self.root), "one_start_observed")
        p = self.start(1, 89, 2)
        self.assertEqual(classify_start(self.root), "render_link_missing")
        p.with_suffix(p.suffix+".duplicate").touch()
        self.assertEqual(classify_start(self.root), "refused")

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

    def test_entry_sampling_preserves_distinct_wrapper_properties(self):
        self.pairs((2, 1))
        for i in range(3):
            self.entry(2*i+1, 90+i, 1, -3, 0, filter_=0, wrap_u=2, wrap_v=3)
        phase, sample = sampling_window(self.root)
        self.assertEqual(phase, "bounded_profile_observed")
        self.assertEqual((sample.order, sample.first_frame, sample.frame_count), ("blur_then_grain", 90, 3))
        self.assertEqual((sample.source.filter, sample.source.wrap_u, sample.source.wrap_v), (1, 1, 1))
        self.assertEqual((sample.intermediate.filter, sample.intermediate.wrap_u, sample.intermediate.wrap_v), (0, 2, 3))

    def test_later_pair_overrides_initial_stable_sampling(self):
        self.pairs((1, 2))
        self.entry(6, 94, 1, 31, -4)
        self.entry(7, 94, 2, -4, 0, filter_=0)
        self.assertEqual(classify(self.root), ("grain_then_blur", 3))
        self.assertEqual(sampling_window(self.root), ("changing_sample_properties", None))

    def test_requires_supported_same_frame_pair_not_only_blur_input(self):
        self.pairs((1, 2))
        self.entry(4, 92, 1, 23, -3, fmt=9, srgb=1)
        self.assertEqual(classify_source(self.root), "only_scoped_argb32")
        self.assertEqual(sampling_window(self.root), ("unsupported_sample_view", None))
        self.entry(4, 92, 1, 23, -3, width=1921)
        self.assertEqual(sampling_window(self.root), ("mismatched_sample_extents", None))

    def test_sampling_window_refuses_unlinked_or_gapped_evidence(self):
        self.pairs((1, 2))
        self.entry(5, 92, 2, 99, 0)
        self.assertEqual(sampling_window(self.root), ("unlinked_callbacks", None))
        self.entry(4, 94, 1, 23, -3)
        self.entry(5, 94, 2, -3, 0)
        self.assertEqual(sampling_window(self.root), ("insufficient_paired_frames", None))

    def test_sampling_window_refuses_final_source_alias(self):
        self.pairs((1, 2))
        self.entry(5, 92, 2, -3, 23)
        self.assertEqual(sampling_window(self.root), ("aliased_final_target", None))
