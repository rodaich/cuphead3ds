"""Exact Sprite/material routing without depending on proprietary graphics."""
import unittest
from pathlib import Path

try:
    from . import cuphead_prefab_texture_routes as routes
    from . import test_cuphead_prefab_sprite_links as sprite_tests
except ImportError:
    import cuphead_prefab_texture_routes as routes
    import test_cuphead_prefab_sprite_links as sprite_tests


def ptr(pid,fid=0):
    return {"m_FileID":fid,"m_PathID":pid}


class PrefabTextureRoutesTests(unittest.TestCase):
    def fixture(self, *, dynamic=False, forged_null=False):
        fixture=sprite_tests.PrefabSpriteLinksTests()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        sprite={"m_SpriteAtlas":ptr(0,1 if forged_null else 0),
                "m_AtlasTags":["synthetic_tag"] if dynamic else [],
                "m_RD":{"texture":ptr(55),"alphaTexture":ptr(0),"settingsRaw":0,
                        "textureRect":{"x":0,"y":0,"width":8,"height":8}}}
        material={"m_Shader":ptr(56),"m_SavedProperties":{"m_TexEnvs":[[
            "synthetic_texture_property",{"m_Texture":ptr(55),"m_Offset":{"x":0,"y":0},
                                         "m_Scale":{"x":1,"y":1}}]]}}
        fixture.renderer["m_Materials"]=[ptr(91005,1),ptr(0),ptr(91005,1)]
        fixture.file("sharedassets8.assets",[(91004,"Sprite",sprite),(91005,"Material",material),
                                               (55,"Texture2D",{}),(56,"Shader",{})],[])
        resolver=routes.LocalExternalResolver(fixture.data,lambda p:fixture.files[Path(p).name])
        return fixture,resolver

    def test_exact_color_texture_and_ordered_material_slots(self):
        fixture,resolver=self.fixture()
        rows=routes.texture_routes(resolver,fixture.plan)
        status, sprite, vector, mats=rows[0]
        self.assertEqual(status,"resolved")
        self.assertEqual(sprite["texture"],("sharedassets8.assets",55,"Texture2D"))
        self.assertEqual([m[0] for m in mats],["resolved","authored_null","resolved"])
        self.assertIs(mats[0][1],mats[2][1])
        self.assertTrue(vector)
        self.assertEqual(routes.summary(rows)["distinct_sprite_textures"],1)
        self.assertNotIn("synthetic_texture_property",repr(routes.summary(rows)))
        self.assertFalse(routes.summary(rows)["covers_runtime_rendering"])

    def test_dynamic_atlas_and_forged_null_never_fall_back_to_source_texture(self):
        for options in ({"dynamic":True},{"forged_null":True}):
            with self.subTest(options=options):
                fixture,resolver=self.fixture(**options)
                summary=routes.summary(routes.texture_routes(resolver,fixture.plan))
                self.assertEqual(summary["sprite_route_counts"],{"unverified_texture":1})
                self.assertEqual(summary["distinct_sprite_textures"],0)
