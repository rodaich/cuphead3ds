"""Exact source bits, no camera or sound service implementation claims."""
import os
import unittest

from tools.cuphead_builder.cuphead_stage_view_state import view_words, verify_arm11, StageViewStateError


CAMERA={"m_Enabled":True,"orthographic":0,"orthographic size":-0.0,"field of view":60.0,
        "near clip plane":1.0,"far clip plane":1000.0,"m_Depth":0.0,"m_CullingMask":{"m_Bits":0x80000001}}


class StageViewStateTests(unittest.TestCase):
    def test_source_bits_and_no_fallback_for_partial_or_noncanonical_fields(self):
        words=view_words("Camera",CAMERA)
        self.assertEqual(words,(1,0,0x80000000,0x42700000,0x3f800000,0x447a0000,0,0x80000001))
        self.assertEqual(view_words("AudioListener",{"m_Enabled":False}),(0,))
        for mutation in ({"m_Enabled":2},{"m_CullingMask":{"m_Bits":True}},
                         {"near clip plane":0.1},{"m_Depth":float("nan")}):
            with self.subTest(mutation=mutation),self.assertRaises(StageViewStateError):
                view_words("Camera",dict(CAMERA,**mutation))

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_stage_source_words_reach_real_native_payload(self):
        verify_arm11({"Camera":view_words("Camera",CAMERA),"AudioListener":(0,)},os.environ["ARM11_CC"])
