"""Regression tests for the Cuphead Unity Sprite exporter."""
import importlib.util
import json
import pathlib
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from PIL import Image

SCRIPT = pathlib.Path(__file__).with_name("unitypy_export_sprites.py")
SPEC = importlib.util.spec_from_file_location("unitypy_export_sprites", SCRIPT)
EXPORTER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(EXPORTER)


class FakeSprite:
    def __init__(self, name, image):
        self.m_Name = name
        self.image = image


class FakeObject:
    type = SimpleNamespace(name="Sprite")

    def __init__(self, path_id, sprite):
        self.path_id = path_id
        self.sprite = sprite

    def peek_name(self):
        return self.sprite.m_Name

    def parse_as_object(self):
        return self.sprite


class FakeEnvironment:
    def __init__(self, objects):
        self.objects = objects


class SpriteExporterTests(unittest.TestCase):
    def test_exports_png_without_touching_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "bundles"
            root.mkdir()
            (root / "atlas_player").write_bytes(b"fake bundle")
            output = pathlib.Path(tmp) / "out"
            env = FakeEnvironment([
                FakeObject(123, FakeSprite("cuphead_idle_0001", Image.new("RGBA", (8, 8), (255, 0, 0, 255))))
            ])
            with mock.patch.object(EXPORTER.UnityPy, "load", return_value=env):
                code = EXPORTER.main([str(root), "-o", str(output), "--max", "1"])
            self.assertEqual(code, 0)
            manifest = json.loads((output / "sprite-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["exported"], 1)
            self.assertEqual(manifest["sprites"][0]["name"], "cuphead_idle_0001")
            self.assertTrue((output / manifest["sprites"][0]["file"]).is_file())

    def test_records_image_decode_failure_with_stage(self):
        class BrokenSprite:
            m_Name = "broken_sprite"

            @property
            def image(self):
                raise RuntimeError("synthetic decode failure")

        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp) / "bundles"
            root.mkdir()
            (root / "atlas_player").write_bytes(b"fake bundle")
            output = pathlib.Path(tmp) / "out"
            env = FakeEnvironment([FakeObject(456, BrokenSprite())])
            with mock.patch.object(EXPORTER.UnityPy, "load", return_value=env):
                code = EXPORTER.main([str(root), "-o", str(output), "--max", "1"])
            self.assertEqual(code, 2)
            manifest = json.loads((output / "sprite-manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["exported"], 0)
            self.assertEqual(manifest["errors"][0]["stage"], "decode_or_save_sprite_image")
            self.assertIn("synthetic decode failure", manifest["errors"][0]["error"])


if __name__ == "__main__":
    unittest.main()
