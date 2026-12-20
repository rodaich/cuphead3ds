import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from tools.cuphead_builder.cuphead_diagnostic import inspect_bundle, summarize_object


class FakeObject:
    type = SimpleNamespace(name="Sprite")
    path_id = 42

    def peek_name(self):
        return "cuphead_idle"

    def read(self):
        return SimpleNamespace(
            m_Name="cuphead_idle",
            m_Rect={"x": 0, "y": 0, "width": 32, "height": 32},
            m_Pivot={"x": 0.5, "y": 0.5},
            m_RD=SimpleNamespace(texture="texture-ptr", textureRect={"x": 0, "y": 0})
        )


class DiagnosticTests(unittest.TestCase):
    def test_sprite_metadata_is_read_without_decoding_image(self):
        record = summarize_object(FakeObject(), "atlas_player", deep=True)
        self.assertTrue(record["read_ok"])
        self.assertEqual(record["name"], "cuphead_idle")
        self.assertEqual(record["type"], "Sprite")
        self.assertIn("m_Rect", record["fields"])
        self.assertIn("render_data_texture", record["fields"])

    def test_bundle_inventory_keeps_shared_jsonl_stream_open(self):
        class FakeEnv:
            objects = [FakeObject(), FakeObject()]

            @property
            def files(self):
                return {"shared.assets": SimpleNamespace(
                    unity_version="2021.3.0f1",
                    target_platform="StandaloneWindows",
                    objects={1: object(), 2: object()}
                )}

            @property
            def container(self):
                return {"assets/sprite": object()}

        with tempfile.TemporaryDirectory() as tmp:
            bundle = Path(tmp) / "atlas_player"
            bundle.write_bytes(b"UnityFS" + b"\\0" * 20)
            stream = io.StringIO()
            with mock.patch("tools.cuphead_builder.cuphead_diagnostic.UnityPy.load", return_value=FakeEnv()):
                result = inspect_bundle(bundle, Path(tmp), stream, deep=True)
            self.assertTrue(result["loaded"])
            self.assertEqual(result["object_count"], 2)
            self.assertEqual(result["type_counts"]["Sprite"], 2)
            self.assertEqual(len(stream.getvalue().splitlines()), 2)
            self.assertEqual(result["unity_versions"], ["2021.3.0f1"])

    def test_read_errors_are_preserved_per_object(self):
        class BrokenObject:
            type = SimpleNamespace(name="MonoBehaviour")
            path_id = 99

            def peek_name(self):
                return ""

            def read(self):
                raise RuntimeError("bad serialized object")

        record = summarize_object(BrokenObject(), "broken.bundle")
        self.assertFalse(record["read_ok"])
        self.assertIn("bad serialized object", record["read_error"])


if __name__ == "__main__":
    unittest.main()
