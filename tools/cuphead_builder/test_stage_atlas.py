from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

try:
    from .cuphead_stage_atlas import BundleAtlases, DynamicAtlasIndex, StageIndexError
    from .cuphead_stage_sprites import mesh_mapping_class, sprite_texture
except ImportError:
    from cuphead_stage_atlas import BundleAtlases, DynamicAtlasIndex, StageIndexError
    from cuphead_stage_sprites import mesh_mapping_class, sprite_texture


def asset(kind, pid, tree=None):
    return SimpleNamespace(type=SimpleNamespace(name=kind), path_id=pid,
                           read_typetree=lambda check_read: tree)


def render_pair(ordinal=-1):
    return {f"data[{i}]": i for i in range(4)}, ordinal


class AtlasTests(unittest.TestCase):
    def setUp(self):
        self.key = render_pair()
        self.tree = {"m_Tag": "atlas_Original", "m_Name": "not_the_tag",
                     "m_RenderDataMap": [(self.key, {
                         "texture": {"m_FileID": 0, "m_PathID": 77},
                         "alphaTexture": {"m_FileID": 0, "m_PathID": 0},
                         "textureRect": {"x": 2, "y": 5, "width": 48, "height": 20},
                         "settingsRaw": 0})]}

    def test_exact_case_key_and_namespace(self):
        index = DynamicAtlasIndex({"atlas_Original", "atlas_original", "not_the_tag"})
        index.add("folder/unrelated_name", "CAB-one", 91, self.tree)
        self.assertEqual(index.select(["atlas_Original"], self.key),
                         ("folder/unrelated_name", "CAB-one", 91, "SpriteAtlas"))
        for tags, key in ((["atlas_original"], self.key), (["not_the_tag"], self.key),
                          (["atlas_Original"], render_pair(1))):
            with self.assertRaisesRegex(StageIndexError, "absent or ambiguous"):
                index.select(tags, key)
        index.add("second", "CAB-one", 91, self.tree)
        with self.assertRaisesRegex(StageIndexError, "absent or ambiguous"):
            index.select(["atlas_Original"], self.key)

    def test_sprite_uses_texture_from_verified_original_cab(self):
        def load(path, handler):
            self.assertEqual(path.name, "not_the_tag")
            return handler({"CAB-atlas": SimpleNamespace(objects={
                91: asset("SpriteAtlas", 91, self.tree), 77: asset("Texture2D", 77, {"m_Width": 128, "m_Height": 256, "m_TextureFormat": 4})})})
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "not_the_tag").touch()
            atlases = BundleAtlases(root, {"atlas_Original"}, load)
            sprite = {"m_SpriteAtlas": 0, "m_AtlasTags": ["atlas_Original"], "m_RenderDataKey": self.key}
            result = sprite_texture(("local.assets", 8, "Sprite"), lambda _: sprite,
                                    lambda *_: None, atlases)
            self.assertEqual(result["texture"], ("not_the_tag", "CAB-atlas", 77, "Texture2D"))
            self.assertEqual(result["texture_rect"]["width"], 48)
            self.assertIsNone(result["alpha_texture"])
            self.assertEqual(result["texture_dimensions"], {"width": 128, "height": 256, "format": 4})
            result.update(settings_raw=1 | 2 | (3 << 2), atlas_downscale_multiplier=.5)
            category = mesh_mapping_class({"sprite": result, "appearance": {"m_DrawMode": 0}})
            self.assertIn("packed=1;packing=rectangle;rotation=3", category)
            self.assertIn("draw=simple", category)
            self.assertIn("scale=nonunit", category)
            self.tree["m_RenderDataMap"][0][1]["texture"]["m_FileID"] = 2
            with self.assertRaisesRegex(StageIndexError, "external CAB"):
                atlases.texture_row(["atlas_Original"], self.key)

    def test_incomplete_inventory_does_not_allow_unique_known_candidate(self):
        def load(path, handler):
            if path.name == "unreadable":
                raise OSError("test file error")
            return handler({"CAB-atlas": SimpleNamespace(objects={91: asset("SpriteAtlas", 91, self.tree)})})
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "good").touch()
            (root / "unreadable").touch()
            atlases = BundleAtlases(root, {"atlas_Original"}, load)
            self.assertEqual(atlases.index.summary()["issue_counts"], {"OSError": 1})
            with self.assertRaisesRegex(StageIndexError, "incomplete"):
                atlases.texture_row(["atlas_Original"], self.key)
