from hashlib import sha256
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from tools.cuphead_builder.cuphead_title_sd import stage_title_sd


class TitleSdTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name).resolve()
        self.bundles, self.music, self.target = (root / x for x in ("original","pcm","title"))
        self.bundles.mkdir()
        self.music.mkdir()
        atlas, music = b"atlas fixture", b"music fixture"
        self.atlas = dict(bundle="atlas_demo", key="Demo", location=1, kind="SpriteAtlas",
                          cab="CAB-atlas", path_id=32, bytes=len(atlas), sha256=sha256(atlas).hexdigest())
        self.clip = dict(bundle="music_demo", key="Demo", location=0, kind="AudioClip",
                         cab="CAB-music", path_id=-32, bytes=len(music), sha256=sha256(music).hexdigest())
        self.routes = dict(schema="cuphead-original-title-bundles-v3",
                           banks=[dict(loader=0x020003b2, rows=[self.atlas]),
                                  dict(loader=0x020003af, rows=[self.clip])])
        (self.bundles / self.atlas["bundle"]).write_bytes(atlas)
        (self.bundles / self.clip["bundle"]).write_bytes(music)
        (self.bundles / "unrelated").write_bytes(b"never staged")
        self.samples = bytes(range(8))
        self.name = "music-0000.pcm16"
        (self.music / self.name).write_bytes(self.samples)
        (self.music / "music-0000.c").write_bytes(b"never staged")
        self.entry = dict(ordinal=0, file=self.name, path_id=-32, cab="CAB-music",
                          key="Demo", location=0, bundle_sha256=self.clip["sha256"],
                          bytes=8, frames=2, channels=2, rate=44100, sha256=sha256(self.samples).hexdigest())
        self.publish_music()

    def publish_music(self):
        (self.music / "music.json").write_text(json.dumps(
            dict(schema="cuphead-title-pcm16-v2", entries=[self.entry])), encoding="ascii")

    def stage(self):
        return stage_title_sd(self.bundles,self.routes,self.music,self.target)

    def test_stages_only_exact_files_and_never_replaces_existing_output(self):
        self.assertEqual(self.stage(), (2,1))
        self.assertEqual({p.relative_to(self.target).as_posix() for p in self.target.rglob("*") if p.is_file()},
                         {"bundles/atlas_demo", "bundles/music_demo", "music/music-0000.pcm16"})
        self.assertEqual((self.target / "music" / self.name).read_bytes(), self.samples)
        with self.assertRaises(FileExistsError):
            self.stage()
        self.assertEqual((self.target / "music" / self.name).read_bytes(), self.samples)

    def test_rejects_damaged_music_or_bundle_and_removes_only_its_output(self):
        bundle = self.bundles / self.clip["bundle"]
        source = bundle.read_bytes()
        bundle.write_bytes(bytes(len(source)))
        with self.assertRaises(ValueError):
            self.stage()
        self.assertFalse(self.target.exists())
        bundle.write_bytes(source)
        (self.music / self.name).write_bytes(bytes(len(self.samples)))
        with self.assertRaises(ValueError):
            self.stage()
        self.assertFalse(self.target.exists())
        self.assertEqual(bundle.read_bytes(), source)

    def test_refuses_music_from_wrong_clr_route_and_case_folded_bundle_collision(self):
        self.entry["path_id"] = 32
        self.publish_music()
        with self.assertRaises(ValueError):
            self.stage()
        self.entry["path_id"] = -32
        self.publish_music()
        self.atlas["bundle"] = "MUSIC_DEMO"
        with self.assertRaises(ValueError):
            self.stage()
        self.assertFalse(self.target.exists())
