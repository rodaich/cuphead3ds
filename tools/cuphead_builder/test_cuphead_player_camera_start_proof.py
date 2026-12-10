"""Camera producer proof tests without a Unity session."""
import copy
import io
import os
from pathlib import Path
from contextlib import redirect_stdout
import unittest

try:
    from . import cuphead_player_camera_start_proof as proof
except ImportError:
    import cuphead_player_camera_start_proof as proof


def canonical():
    path = Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])
    return (path / "CUPHEAD-MANAGED-METHODS.jsonl"
            if (path / "CUPHEAD-MANAGED-METHODS.jsonl").is_file() else path / "methods.jsonl")


class CameraStartProofTests(unittest.TestCase):
    def test_missing_inputs_have_fixed_error(self):
        capture = io.StringIO()
        with redirect_stdout(capture):
            self.assertEqual(proof.main(["/no-such-file/Assembly-CSharp.dll",
                                        "/no-such-file/audit"]), 1)
        self.assertEqual(capture.getvalue().strip(),
                         '{"status":"playerinput_original_camera_producer_unverified"}')

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT"), "set CUPHEAD_PRIVATE_AUDIT")
    def test_archived_guarded_source_path_rejects_mutations(self):
        method = proof.aot.read_methods(canonical(), proof.GAME)[proof.START]
        proof.check_start_shape(method)
        changed = copy.deepcopy(method)
        changed["instructions"][6]["operand"] = changed["instructions"][11]["offset"]
        with self.assertRaisesRegex(proof.CameraProofError, "guard_changed"):
            proof.check_start_shape(changed)
        changed = copy.deepcopy(method)
        changed["instructions"][11]["operand"]["scope_assembly"] = "Other"
        with self.assertRaisesRegex(proof.CameraProofError, "scope_changed"):
            proof.check_start_shape(changed)

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "set original DLL and fresh audit")
    def test_private_exact_camera_producer(self):
        result = proof.prove_start_camera(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"], canonical())
        self.assertEqual(result["status"], "playerinput_original_camera_producer_verified")
        self.assertTrue(result["requires_live_level_and_rotation"])
        self.assertFalse(result["authored_camera_claimed"])
        self.assertFalse(result["runtime_camera_executed"])
