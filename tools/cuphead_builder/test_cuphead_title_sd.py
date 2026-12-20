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

    def test_private_inventory_covers_only_checked_bundle_and_pcm_payloads(self):
        inventory=self.target.parent/"title-sd.json"
        assembly="a"*64
        def stage_with_inventory():
            return stage_title_sd(self.bundles,self.routes,self.music,self.target,
                                  inventory=inventory,assembly_sha256=assembly)
        inventory.write_text("keep me")
        with self.assertRaises(FileExistsError):
            stage_with_inventory()
        self.assertEqual(inventory.read_text(),"keep me")
        self.assertFalse(self.target.exists())
        inventory.unlink()
        stage_with_inventory()
        from tools.cuphead_builder.cuphead_title_sd import TITLE_SD_SCHEMA
        result=json.loads(inventory.read_text())
        self.assertEqual(result["schema"],TITLE_SD_SCHEMA)
        self.assertEqual(result["assembly_sha256"],assembly)
        self.assertFalse((self.target/inventory.name).exists())
        self.assertEqual(result["files"],{
            path.relative_to(self.target).as_posix():[path.stat().st_size,sha256(path.read_bytes()).hexdigest()]
            for path in self.target.rglob("*") if path.is_file()})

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

    def test_packs_exact_pages_beside_music_and_rolls_back_on_invalid_receipt_or_archive(self):
        pages=self.target.parent/"page-prep"
        pages.mkdir()
        archive=pages/"title-pages.bin"
        payload=b"test-only packed texture data"
        archive.write_bytes(payload)
        (pages/"title-page-catalog.c").write_bytes(b"private C")
        scene="a"*64
        receipt=dict(schema="cuphead-title-sd-pages-v1",scene_sha256=scene,bytes=len(payload),
                     sha256=sha256(payload).hexdigest())
        (pages/"title-pages-receipt.json").write_text(json.dumps(receipt),encoding="ascii")
        def stage(scene_sha):
            return stage_title_sd(self.bundles,self.routes,self.music,self.target,
                                  pages=pages,expected_scene_sha256=scene_sha)
        with self.assertRaises(ValueError):
            stage("b"*64)
        self.assertFalse(self.target.exists())
        archive.write_bytes(bytes(len(payload)))
        with self.assertRaises(ValueError):
            stage(scene)
        self.assertFalse(self.target.exists())
        archive.write_bytes(payload)
        self.assertEqual(stage(scene),(2,1))
        self.assertEqual((self.target/"title-pages.bin").read_bytes(),payload)
        self.assertFalse((self.target/"title-page-catalog.c").exists())
        self.assertFalse((self.target/"title-pages-receipt.json").exists())
