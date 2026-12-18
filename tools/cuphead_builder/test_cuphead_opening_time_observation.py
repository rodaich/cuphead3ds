import tempfile
import unittest
from pathlib import Path

from tools.cuphead_builder.cuphead_opening_time_observation import GAME_SHA, RECEIPT, classify, read_observation


class OpeningTimeObservationTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.receipt = self.root / RECEIPT
        self.identity = self.root / "identity.private.txt"
        self.identity.write_text(f"prepatch_managed_sha256={GAME_SHA.upper()}\n"
                                 f"loaded_engine_sha256={'F' * 64}\nmanager_complete=false\n",
                                 encoding="ascii")
        self.rows = [f"T {i * 2} -2147483648 1015580809 1065353216 1051372203 1017370378"
                     for i in range(12, 20)]
        (self.root / (RECEIPT + ".entered")).touch()
        self.write()

    def write(self):
        self.receipt.write_text("cuphead-opening-coroutine-time-v1\n" +
                                "\n".join(self.rows) + "\nend\n", encoding="ascii")

    def test_words_are_exact_and_signed_zero_is_preserved(self):
        self.assertEqual(classify(self.root), ("observed", 8))
        self.assertEqual(read_observation(self.root)[0][:3], (24, 0x80000000, 1015580809))

    def test_refuses_repeated_frame_or_nonfinite(self):
        self.rows[1] = self.rows[0]
        self.write()
        self.assertEqual(classify(self.root), ("refused", 0))
        self.rows[1] = "T 25 2139095040 0 0 0 0"
        self.write()
        self.assertEqual(classify(self.root), ("refused", 0))

    def test_identity_is_required(self):
        self.identity.write_bytes(b"identity=unverified\n")
        self.assertEqual(classify(self.root), ("refused", 0))

    def test_refuses_duplicate_or_partial_capture(self):
        (self.root / (RECEIPT + ".duplicate")).touch()
        self.assertEqual(classify(self.root), ("refused", 0))
        (self.root / (RECEIPT + ".duplicate")).unlink()
        self.rows.pop()
        self.write()
        self.assertEqual(classify(self.root), ("refused", 0))
        self.receipt.unlink()
        self.assertEqual(classify(self.root), ("not_observed", 0))
