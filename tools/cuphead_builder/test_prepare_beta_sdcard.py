import json
import tempfile
import unittest
from pathlib import Path

from prepare_beta_sdcard import load_entries, label, image_path


class PrepareBetaSdcardTests(unittest.TestCase):
    def test_load_manifest_and_ignore_missing_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "one.png").write_bytes(b"png")
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"sprites": [
                {"name": "Cuphead_Run_0", "file": "one.png"},
                {"name": "Cuphead_Run_1", "file": "missing.png"},
            ]}), encoding="utf-8")
            _, entries = load_entries(manifest)
            self.assertEqual(len(entries), 2)
            self.assertEqual(image_path(entries[0], root), root / "one.png")
            self.assertIsNone(image_path(entries[1], root))
            self.assertIn("Cuphead_Run_0", label(entries[0]))

    def test_manifest_requires_sprite_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text('{"objects":[]}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_entries(path)


if __name__ == "__main__":
    unittest.main()
