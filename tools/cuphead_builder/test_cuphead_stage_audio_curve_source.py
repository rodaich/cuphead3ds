from copy import deepcopy
from pathlib import Path
import os
from types import SimpleNamespace as NS
import unittest

from tools.cuphead_builder import cuphead_stage_audio_curve_source as source


def curve():
    return {"m_Curve":[{"time":-0.0,"value":0.5,"inSlope":float("-inf"),"outSlope":float("inf")},
                       {"time":1.0,"value":-0.0,"inSlope":0.0,"outSlope":-0.5}],
            "m_PreInfinity":2,"m_PostInfinity":-3,"m_RotationOrder":4}


class AudioCurveSourceTests(unittest.TestCase):
    def test_exact_lanes_preserve_signed_zero_slopes_and_authored_order(self):
        self.assertEqual(source.curve_words(curve()),(2,2,0xfffffffd,4,0x80000000,0x3f000000,
            0xff800000,0x7f800000,0x3f800000,0x80000000,0,0xbf000000))
        empty=curve()
        empty["m_Curve"]=[]
        self.assertEqual(source.curve_words(empty),(0,2,0xfffffffd,4))

    def test_layout_rejection_no_defaults_and_no_version_coercion(self):
        for mutation in ({"m_RotationOrder":True},{"m_PostInfinity":1<<31},{"m_Curve":[],"m_Extra":12},
                         {"m_Curve":curve()["m_Curve"]*(source.MAX_KEYS//2+1)}):
            with self.subTest(keys=mutation.keys()),self.assertRaises(source.AudioCurveSourceError):
                source.curve_words(dict(curve(),**mutation))
        for lane,bad in (("time",float("inf")),("value",float("nan")),("inSlope",float("nan")),
                         ("outSlope",0.1),("time",1),("weightedMode",0)):
            row=curve()
            row["m_Curve"][0][lane]=bad
            with self.subTest(lane=lane),self.assertRaises(source.AudioCurveSourceError):
                source.curve_words(row)

    def test_complete_scene_rows_verify_original_owner_and_only_safe_counts_are_reported(self):
        plan={"roots":[{"owners":[{"game_object":900,"components":[dict(path_id=i,type="AudioSource",
              source_status="decoded") for i in range(1,source.EXPECTED_AUTHORED_ROWS+1)]}]}]}
        serialized=NS(name="level12",unity_version="2017.4.9f1")
        obj_type=NS(name="AudioSource")
        class Obj:
            def __init__(self,i):
                self.path_id=i
                self.assets_file=serialized
                self.type=obj_type
                self.owner=900
            def parse_as_dict(self,check_read):
                if check_read is not True:
                    raise AssertionError("partial typetree reads forbidden")
                return {**{name:curve() for name in source.CURVES},
                        "m_GameObject":{"m_FileID":0,"m_PathID":self.owner}}
        objects=[Obj(i) for i in range(1,source.EXPECTED_AUTHORED_ROWS+1)]
        env=NS(file=serialized,objects=list(reversed(objects)))
        path=Path("level12")
        rows=source.private_curves_from_source(path,plan,lambda _:env)
        self.assertEqual(rows[0],(1,900,(source.curve_words(curve()),)*len(source.CURVES)))
        report=source.private_plan_summary({"rows":rows})
        self.assertEqual(report["rows"],source.EXPECTED_AUTHORED_ROWS)
        self.assertEqual(report["serialized_curve_counts"],4*source.EXPECTED_AUTHORED_ROWS)
        self.assertEqual(set(report["key_counts"].values()),{2*source.EXPECTED_AUTHORED_ROWS})
        self.assertNotIn("serialized_sha256",report)
        self.assertFalse(report["covers_curve_sampling"])
        self.assertFalse(report["covers_audio_playback"])
        objects[0].owner=901
        with self.assertRaisesRegex(source.AudioCurveSourceError,"audio_curve_source_owner_mismatch"):
            source.private_curves_from_source(path,plan,lambda _:env)
        objects[0].owner=900
        objects[0].assets_file=NS(name="other")
        with self.assertRaisesRegex(source.AudioCurveSourceError,"audio_curve_merged_source_namespace"):
            source.private_curves_from_source(path,plan,lambda _:env)
        objects[0].assets_file=serialized
        env.objects.pop()
        with self.assertRaisesRegex(source.AudioCurveSourceError,"audio_curve_source_incomplete"):
            source.private_curves_from_source(path,plan,lambda _:env)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_typed_audio_curve_packet_arm11_word_roundtrip(self):
        exact=source.curve_words(curve())
        empty=(0,0xffffffff,0,1)
        keyful=(source.MAX_KEYS,0,0,0)+exact[4:8]*source.MAX_KEYS
        source.verify_arm11({"rows":((-1,2,(exact,empty,keyful,exact)),
                                     (3,4,(empty,exact,exact,keyful)))},os.environ["ARM11_CC"])

    def test_real_unitypy_typetree_binary32_and_curve_versions(self):
        try:
            from UnityPy.helpers.Tpk import get_typetree_node
            from UnityPy.helpers.TypeTreeHelper import write_typetree,read_typetree
            from UnityPy.helpers.UnityVersion import UnityVersion
            from UnityPy.streams import EndianBinaryWriter,EndianBinaryReader
        except ImportError:
            self.skipTest("UnityPy is not installed")
        original=get_typetree_node(82,UnityVersion.from_str("2017.4.9f1"))
        next_generation=get_typetree_node(82,UnityVersion.from_str("2018.4.38f1"))
        def curve_nodes(node):
            return {c.m_Name:c for c in node.m_Children if c.m_Type=="AnimationCurve"}
        self.assertEqual(set(curve_nodes(original)),set(source.CURVES))
        for name,node in curve_nodes(original).items():
            with self.subTest(name=name):
                writer=EndianBinaryWriter(endian="<")
                write_typetree(curve(),node,writer)
                value=read_typetree(node,EndianBinaryReader(writer.bytes,endian="<"),
                                    as_dict=True,byte_size=len(writer.bytes),check_read=True)
                self.assertEqual(source.curve_words(value),source.curve_words(curve()))
                newer=curve_nodes(next_generation)[name]
                weighted=deepcopy(curve())
                for k in weighted["m_Curve"]:
                    k.update(weightedMode=1,inWeight=0.25,outWeight=0.5)
                writer=EndianBinaryWriter(endian="<")
                write_typetree(weighted,newer,writer)
                new_value=read_typetree(newer,EndianBinaryReader(writer.bytes,endian="<"),
                                        byte_size=len(writer.bytes),check_read=True)
                with self.assertRaisesRegex(source.AudioCurveSourceError,"audio_curve_wrong_key_layout"):
                    source.curve_words(new_value)
