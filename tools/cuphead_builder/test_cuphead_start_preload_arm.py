import os
import unittest
from unittest.mock import patch

from tools.cuphead_builder import cuphead_start_preload_arm as preload


class StartPreloadTests(unittest.TestCase):
    def test_proof_errors_only_publish_fixed_phase(self):
        for phase in preload.PreloadPhase:
            with self.subTest(phase=phase):
                def fail(md,game,digest,mark):
                    mark(phase)
                    raise ValueError("private fixture content")
                with patch.object(preload,"_prove",side_effect=fail):
                    with self.assertRaises(preload.PreloadProofError) as raised:
                        preload.prove(None,None,None)
                    self.assertIs(raised.exception.phase,phase)
                    self.assertEqual(str(raised.exception),"start_preload_original_unverified")
                    self.assertTrue(raised.exception.__suppress_context__)

    def test_invalid_original_title_never_emits(self):
        for title in ("", "scene/title", "a"*81, "i\u0302"):
            with self.subTest(title=title):
                with self.assertRaisesRegex(ValueError,"start_preload_original_unverified"):
                    preload.emit(title)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_preload_order_and_integer_scene_handoff(self):
        preload.verify_arm11(preload.emit("fixture_title"),os.environ["ARM11_CC"])
