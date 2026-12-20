import json
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from tools.cuphead_builder import prepare_beta_sdcard as builder
from tools.cuphead_builder.prepare_beta_sdcard import load_entries, label, image_path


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

    def test_compact_wav_for_ndsp_pcm8(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source.wav"
            target = root / "compact.wav"
            with wave.open(str(source), "wb") as wav:
                wav.setnchannels(2)
                wav.setsampwidth(2)
                wav.setframerate(44100)
                wav.writeframes(struct.pack("<hhhhhhhhhhhhhhhh", 12000, 12000, 12000, 12000,
                                            12000, 12000, 12000, 12000,
                                            -12000, -12000, -12000, -12000,
                                            -12000, -12000, -12000, -12000))
            self.assertTrue(builder.compact_wav_11025_mono8(source, target))
            with wave.open(str(target), "rb") as wav:
                self.assertEqual(wav.getnchannels(), 1)
                self.assertEqual(wav.getsampwidth(), 1)
                self.assertEqual(wav.getframerate(), 11025)
                self.assertEqual(wav.getnframes(), 2)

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
                "veggie_potato_idle_0002", "heart_full", "heart_empty", "veggie_bg_0012", "veggie_bg_0004",
                "veggie_bg_0010", "veggie_bg_0001", "veggie_bg_clouds_0001", "veggie_bg_clouds_0005",
                "title_screen_background",
            ]
            entries = []
            for name in names:
                filename = name + ".png"
                (source / filename).write_bytes(b"fake png")
                entries.append({"name": name, "file": filename, "width": 64,
                                "height": 64, "source_bundle":
                                "atlas_player" if name.startswith("Cuphead_") or name.startswith("weapon_")
                                else "atlas_veggieslevel_bg" if name.startswith("veggie_bg_")
                                else "atlas_title_assets" if name == "title_screen_background"
                                else "atlas_veggieslevel" if name.startswith("potato_") or name.startswith("rootpack_")
                                else "test_bundle"})
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"sprites": entries}), encoding="utf-8")
            audio_source = root / "audio"
            audio_source.mkdir()
            import struct
            pcm = struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", 36, b"WAVE", b"fmt ", 16,
                               1, 1, 22050, 44100, 2, 16, b"data", 0)
            audio_names = ["bgm_map_world_1", "bgm_level_veggies", "player_shoot",
                           "player_jump", "player_hit", "menu_select"]
            audio_samples = []
            for audio_name in audio_names:
                filename = audio_name + ".wav"
                (audio_source / filename).write_bytes(pcm)
                audio_samples.append({"name": audio_name, "file": filename, "format": "wav"})
            audio_manifest = root / "audio-manifest.json"
            audio_manifest.write_text(json.dumps({"samples": audio_samples}), encoding="utf-8")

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
                    "--output", str(output), "--tex3ds", "fake-tex3ds",
                    "--audio-manifest", str(audio_manifest), "--audio-source-dir", str(audio_source)
                ]), 0)

            animations = (output / "cuphead-preview-animations.txt").read_text()
            self.assertIn("idle|player_idle_00.t3x", animations)
            self.assertIn("hit|player_hit_00.t3x", animations)
            sprite_map = (output / "beta-sprite-map.txt").read_text()
            for key in ("stage_bg", "ground", "stage_decor_0", "stage_decor_1", "stage_cloud_0", "stage_cloud_1", "shot", "enemy_0", "enemy_1", "hp_full", "hp_empty"):
                self.assertIn(key + "|", sprite_map)
            self.assertIn("menu_bg|", sprite_map)
            audio_map = (output / "cuphead-audio-map.txt").read_text()
            for key in ("menu_bgm", "stage_bgm", "shoot", "jump", "hit", "menu_select"):
                self.assertIn(key + "|", audio_map)
                self.assertTrue((output / "audio" / (key + ".wav")).is_file())
            self.assertTrue((output / "cuphead-beta-sprite-selection.json").is_file())


if __name__ == "__main__":
    unittest.main()
