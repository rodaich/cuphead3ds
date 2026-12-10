"""Known Unity 2017 frame-word records and strict typed sprite tracks."""
from copy import deepcopy
import unittest

try:
    from . import cuphead_animation_clip_channels as anim
except ImportError:
    import cuphead_animation_clip_channels as anim


def ptr(fid, pid):
    return {"m_FileID": fid, "m_PathID": pid}


def float_curve():
    return {"attribute": "m_Test", "classID": 212, "path": "private-path-test",
            "script": ptr(0, 0), "curve": {"m_PreInfinity": 2, "m_PostInfinity": 2,
                "m_RotationOrder": 4, "m_Curve": [
                    {"time": 0.0, "value": -0.0, "inSlope": 0.0, "outSlope": float("inf")},
                    {"time": 0.5, "value": 0.25, "inSlope": float("-inf"), "outSlope": 1.0}]}}


def sprite_curve():
    return {"attribute": "m_Sprite", "classID": 212, "path": "private-path-test",
            "script": ptr(0, 0), "curve": [{"time": 0.0, "value": ptr(0, 100)},
                                        {"time": 1.0, "value": ptr(0, 0)},
                                        {"time": 2.0, "value": ptr(1, -190)}]}


def packed():
    return {"m_StreamedClip": {"curveCount": 3, "data": [
        0xff800000, 1, 2, 1, 0x80000000, 0, 0,
        0x00000000, 2, 0, 0x7f800000, 0x7fc00021, 0x3f800000, 0x80000000,
        2, 0, 0, 0, 0x3f800000,
        0x7f800000, 0]},
        "m_DenseClip": {"m_FrameCount": 2, "m_CurveCount": 2, "m_BeginTime": -0.0,
                        "m_SampleRate": 30.0, "m_SampleArray": [-0.0, 1.0, 0.0, 0.5]},
        "m_ConstantClip": {"data": [0.0, -0.0]}}


class CountSource:
    clip_identity = ("never-print-private.assets", 59, "AnimationClip")
    controller = ("never-print-private.assets", 29, "AnimatorController")
    owner = ("never-print-private.assets", 8, "GameObject")

    def __init__(self, tree):
        self.tree = tree

    def read(self, identity):
        if identity[2] == "Animator":
            return {"m_GameObject": ptr(0, 8), "m_Controller": ptr(0, 29),
                    "m_Avatar": ptr(0, 0)}
        if identity == self.controller:
            return {"m_AnimationClips": [ptr(0, 59), ptr(0, 59)],
                    "m_StateMachineBehaviours": []}
        if identity == self.clip_identity:
            return self.tree
        raise AssertionError("Unexpected identity")

    def resolve(self, identity, pointer, types):
        if types == {"Sprite"}:
            return {0: ("null",None),100: ("local",object()),-190: ("external",object())}[pointer["m_PathID"]]
        targets = {8: self.owner, 29: self.controller, 59: self.clip_identity}
        target = targets.get(pointer["m_PathID"])
        return ("local",target) if target and target[2] in types else ("null",None)


class AnimationClipChannelsTests(unittest.TestCase):
    def test_explicit_float_words_and_smart_refusal(self):
        track = anim.explicit_float(float_curve())
        self.assertEqual(track.keys, ((0, 0x80000000, 0, 0x7f800000),
            (0x3f000000, 0x3e800000, 0xff800000, 0x3f800000)))
        self.assertEqual(track.rotation_order, 4)
        for key in ("weightedMode", "inWeight", "outWeight"):
            invalid = float_curve()
            invalid["curve"]["m_Curve"][0][key] = 0
            with self.assertRaises(anim.ChannelError):
                anim.explicit_float(invalid)
        invalid = float_curve()
        invalid["curve"]["m_Curve"][0]["value"] = float("inf")
        with self.assertRaises(anim.ChannelError):
            anim.explicit_float(invalid)

    def test_sprite_preserves_null_and_namespace_and_rejects_bad_time(self):
        track = anim.explicit_sprite(sprite_curve())
        self.assertEqual(track.keys, ((0,(0,100)),(0x3f800000,(0,0)),(0x40000000,(1,-190))))
        malformed = sprite_curve()
        malformed["curve"][2]["time"] = 1.0
        with self.assertRaises(anim.ChannelError):
            anim.explicit_sprite(malformed)
        malformed["curve"][2] = {"time": 2.0, "value": ptr(1, 0)}
        with self.assertRaises(anim.ChannelError):
            anim.explicit_sprite(malformed)

    def test_streamed_frames_preserve_binary32_words_and_sentinels(self):
        count, discrete, frames = anim.streamed(packed()["m_StreamedClip"])
        self.assertEqual((count, discrete), (3, None))
        self.assertEqual([f.time_bits for f in frames], [0xff800000, 0, 0x7f800000])
        self.assertEqual(frames[1].coefficients[0],
                         (0, (0x7f800000, 0x7fc00021, 0x3f800000, 0x80000000)))
        invalid = packed()["m_StreamedClip"]
        invalid["data"][14] = 0
        with self.assertRaisesRegex(anim.ChannelError, "duplicate"):
            anim.streamed(invalid)
        invalid = packed()["m_StreamedClip"]
        invalid["data"].pop()
        with self.assertRaises(anim.ChannelError):
            anim.streamed(invalid)

    def test_dense_shape_and_binary32_only(self):
        section = packed()["m_DenseClip"]
        self.assertEqual(anim.dense(section),
                         (2, 2, 0x80000000, 0x41f00000, (0x80000000,0x3f800000,0,0x3f000000)))
        section["m_SampleArray"].append(0.0)
        with self.assertRaisesRegex(anim.ChannelError, "sample_shape"):
            anim.dense(section)

    def test_authored_clip_traversal_deduplicates_and_outputs_only_counts(self):
        tree = {"m_FloatCurves": [float_curve()], "m_PPtrCurves": [sprite_curve()],
                "m_MuscleClip": {"m_Clip": {"data": packed()}},
                "m_ClipBindingConstant": {
                    "genericBindings": [{"path": 10, "attribute": 1, "script": ptr(0, 0),
                                         "typeID": 212, "customType": 0, "isPPtrCurve": 1}],
                    "pptrCurveMapping": [ptr(0, 100), ptr(1, -190), ptr(0, 0)]}}
        plan = {"status": "verified_original_player_template_structure",
                "covers_runtime_instantiation": False,
                "owners": [{"owner": CountSource.owner, "components": [
                    {"identity": ("never-print-private.assets", 12, "Animator"),
                     "metadata_status": "decoded"}]}]}
        report = anim.inspect(plan, CountSource(tree))
        self.assertEqual(report["clip_typetrees_decoded"], 1)
        self.assertEqual(report["float_keys_decoded"], 2)
        self.assertEqual(report["sprite_key_null"], 1)
        self.assertEqual(report["sprite_key_local"], 1)
        self.assertEqual(report["sprite_key_external"], 1)
        self.assertEqual(report["streamed_key_records"], 3)
        self.assertEqual(report["dense_samples"], 4)
        self.assertEqual(report["constant_samples"], 2)
        self.assertEqual(report["generic_pptr_binding_rows"], 1)
        self.assertEqual(report["pptr_remap_sprite_local"], 1)
        self.assertEqual(report["pptr_remap_sprite_external"], 1)
        self.assertEqual(report["pptr_remap_null"], 1)
        self.assertFalse(report["covers_playback"])
        self.assertNotIn("private", repr(report))
        changed = deepcopy(tree)
        changed["m_MuscleClip"]["m_Clip"]["data"]["m_DenseClip"]["m_FrameCount"] = 3
        report = anim.inspect(plan, CountSource(changed))
        self.assertEqual(report["dense_sections_unverified"], 1)
        self.assertEqual(report["streamed_key_records"], 3)
