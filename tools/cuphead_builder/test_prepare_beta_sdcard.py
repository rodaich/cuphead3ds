import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import prepare_beta_sdcard as builder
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

    def test_oversized_texture_is_scaled_to_3ds_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "large.png"
            builder.write_rgba_png(source, 1025, 8, bytes((255, 0, 0, 255)) * (1025 * 8))
            converted, resized = builder.prepare_input_png(source, root / "cache", 1025, 8)
            self.assertTrue(resized)
            width, height, pixels = builder.read_png_rgba(converted)
            self.assertLessEqual(width, 1024)
            self.assertLessEqual(height, 1024)
            self.assertEqual((width, height), (1024, 8))
            self.assertEqual(len(pixels), width * height * 4)

    def test_manifest_requires_sprite_list(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text('{"objects":[]}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_entries(path)

    def test_full_staging_with_mock_tex3ds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "png"
            output = root / "sdcard" / "3ds" / "Cuphead3DS"
            source.mkdir()
            names = [
                "Cuphead_idle_00", "Cuphead_run_00", "Cuphead_jump_00",
                "Cuphead_shoot_00", "Cuphead_hit_00", "rootpack_background",
                "rootpack_ground_platform", "weapon_peashot_main_0001", "veggie_potato_idle_0001",
                "veggie_potato_idle_0002", "heart_full", "heart_empty",
            ]
            entries = []
            for name in names:
                filename = name + ".png"
                (source / filename).write_bytes(b"fake png")
                entries.append({"name": name, "file": filename, "width": 64,
                                "height": 64, "source_bundle":
                                "atlas_player" if name.startswith("Cuphead_") or name.startswith("weapon_")
                                else "atlas_veggieslevel" if name.startswith("potato_")
                                else "test_bundle"})
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"sprites": entries}), encoding="utf-8")

            def fake_tex3ds(args, **kwargs):
                target = Path(args[args.index("-o") + 1])
                target.write_bytes(b"fake t3x")
                class Result:
                    returncode = 0
                    stdout = ""
                return Result()

            with patch.object(builder.subprocess, "run", side_effect=fake_tex3ds):
                self.assertEqual(builder.main([
                    "--manifest", str(manifest), "--source-dir", str(source),
                    "--output", str(output), "--tex3ds", "fake-tex3ds"
                ]), 0)

            animations = (output / "cuphead-preview-animations.txt").read_text()
            self.assertIn("idle|player_idle_00.t3x", animations)
            self.assertIn("hit|player_hit_00.t3x", animations)
            sprite_map = (output / "beta-sprite-map.txt").read_text()
            for key in ("stage_bg", "ground", "shot", "enemy_0", "enemy_1", "hp_full", "hp_empty"):
                self.assertIn(key + "|", sprite_map)
            self.assertTrue((output / "cuphead-beta-sprite-selection.json").is_file())


if __name__ == "__main__":
    unittest.main()
