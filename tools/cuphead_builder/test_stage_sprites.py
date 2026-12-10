import unittest
try:
    from .cuphead_stage_sprites import StageIndexError, material_textures, sprite_texture, transform_chain
except ImportError:
    from cuphead_stage_sprites import StageIndexError, material_textures, sprite_texture, transform_chain


class GraphicsPlanTests(unittest.TestCase):
    def test_atlas_key_preserves_own_texture_namespace(self):
        sprite = ("level12", 1, "Sprite")
        atlas = ("sharedassets12.assets", 2, "SpriteAtlas")
        texture = ("sharedassets12.assets", 3, "Texture2D")
        data = {"texture": 3, "alphaTexture": 0, "textureRect": {"x":0., "y":0., "width":3., "height":4.},
                "settingsRaw": 0}
        trees = {sprite: {"m_SpriteAtlas": 2, "m_RenderDataKey": 44},
                 atlas: {"m_RenderDataMap": [(44, data)]}}
        def follow(owner, pid, expected):
            if pid == 0:
                return None
            return {(sprite, 2):atlas, (atlas, 3):texture}[owner,pid]
        self.assertEqual(sprite_texture(sprite, trees.__getitem__, follow)["texture"], texture)
        trees[atlas]["m_RenderDataMap"].append((44, data))
        with self.assertRaisesRegex(StageIndexError, "ambiguous"):
            sprite_texture(sprite, trees.__getitem__, follow)

    def test_material_texture_offset_not_guessed(self):
        material = ("a.assets", 2, "Material")
        texture = ("a.assets", 3, "Texture2D")
        tree = {"m_Shader":0,"m_SavedProperties":{"m_TexEnvs":[("_MainTex", {
            "m_Texture":3, "m_Offset":{"x":-1.,"y":2.}, "m_Scale":{"x":0.5,"y":2.}})]}}
        out = material_textures(material, lambda _: tree, lambda _, p, __: texture if p == 3 else None)
        self.assertEqual(out["textures"]["_MainTex"]["offset"], {"x": -1., "y": 2.})
        self.assertIsNone(out["shader"])

    def test_transform_owner_and_cycle(self):
        owner = ("level12", 1, "GameObject")
        transform = ("level12", 2, "Transform")
        trees = {owner:{"m_Component":[{"component":2}]}, transform:{
            "m_GameObject":1,"m_Father":0, "m_LocalPosition":{"x":4.,"y":5.,"z":0.},
            "m_LocalRotation":{"x":0.,"y":0.,"z":0.,"w":1.}, "m_LocalScale":{"x":-1.,"y":1.,"z":1.}}}
        def follow(_, pid, __):
            return {0:None,1:owner,2:transform}[pid]
        self.assertEqual(transform_chain(owner, trees.__getitem__, follow)[0]["scale"]["x"], -1)
        trees[transform]["m_Father"] = 2
        with self.assertRaisesRegex(StageIndexError, "cycle"):
            transform_chain(owner, trees.__getitem__, follow)
