"""Confirmed scalar fields are separate from clip/mixer resolution."""
import os
import unittest

from tools.cuphead_builder import cuphead_stage_audio_source_state as source
from tools.cuphead_builder.cuphead_stage_view_state import StageViewStateError

FIELDS={k:False for k in source.FLAGS}|{"m_Enabled":True,"BypassReverbZones":True,
    "Priority":-1,"rolloffMode":2,"m_Volume":-0.0,"m_Pitch":1.0,"DopplerLevel":0.5,
    "MinDistance":1.0,"MaxDistance":1000.0,"Pan2D":0.0}


class StageAudioSourceStateTests(unittest.TestCase):
    def test_authored_flags_and_modes_do_not_coerce_bits_or_fill_defaults(self):
        self.assertEqual(source.scalar_words(FIELDS),
            (0x101,0xffffffff,2,0x80000000,0x3f800000,0x3f000000,0x3f800000,0x447a0000,0))
        for mutation in ({"m_PlayOnAwake":2},{"Priority":True},{"m_Pitch":0.1},{"MinDistance":float("inf")}):
            with self.subTest(mutation=mutation), self.assertRaises((source.AudioSourceProofError,StageViewStateError)):
                source.scalar_words(dict(FIELDS,**mutation))

    def test_source_file_pointer_categories_are_disjoint_and_non_runnable(self):
        self.assertEqual(source.reference_status({"file_id":0,"path_id":0,"status":"null"},
                                                "AudioClip"),"authored_null")
        self.assertEqual(source.reference_status({"file_id":1,"path_id":4,"status":"resolved_external",
                                                "target_type":"AudioClip","target_file":"sharedassets0.assets"},"AudioClip"),"resolved_source_only")
        for ptr in (None,{"file_id":1,"path_id":0,"status":"null"},
                    {"file_id":0,"path_id":4,"status":"resolved_local","target_type":"AudioMixerGroup"}):
            self.assertEqual(source.reference_status(ptr,"AudioClip"),"unknown")

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_words_reach_typed_native_payload_without_production_enrollment(self):
        from tools.cuphead_builder.cuphead_prefab_binding import ENGINE_TAGS
        self.assertNotIn("AudioSource",ENGINE_TAGS)
        rows=tuple(source.scalar_words(dict(FIELDS,Priority=i-20, m_PlayOnAwake=bool(i%2)))
                   for i in range(source.EXPECTED_AUTHORED_ROWS))
        source.verify_arm11(rows,os.environ["ARM11_CC"])
