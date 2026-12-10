import unittest
from unittest.mock import patch

try:
    from . import cuphead_prefab_atlas_receipt as atlas
except ImportError:
    import cuphead_prefab_atlas_receipt as atlas


def source(ident):
    if ident[-1]=="Sprite":
        return {"m_RenderDataKey":({f"data[{i}]":i for i in range(4)},-7)}
    return {"m_Width":64,"m_Height":32}


def route(dynamic=False):
    outer=("bundle/sprites",) if dynamic else ()
    return {"sprite":("source.assets",8,"Sprite"),"atlas":outer+("atlas.assets",7,"SpriteAtlas"),
            "texture":outer+("atlas.assets",6,"Texture2D"),"alpha_texture":None,
            "texture_dimensions":{"width":64,"height":32},"texture_rect":{"x":12.5,"y":0.0,"width":10.5,"height":32.0},
            "textureRectOffset":{"x":-0.0,"y":2.0},"atlasRectOffset":{"x":-1.0,"y":0.0},
            "atlas_downscale_multiplier":0.5,"settings_raw":5,"uvTransform":{"x":2.0,"y":-0.0,"z":0.25,"w":4.0}}


class PackedAtlasTests(unittest.TestCase):
    def test_exact_rect_offsets_and_transform_words(self):
        for value in (route(),route(True)):
            r=atlas.receipt(value,source)
            self.assertEqual(r.render_key,(0,1,2,3,-7))
            self.assertEqual(r.packed_rect_bits,(0x41480000,0,0x41280000,0x42000000))
            self.assertEqual(r.packed_rect_offset_bits[0],0x80000000)
            self.assertEqual(r.uv_transform_bits[1],0x80000000)
            self.assertNotIn("atlas.assets",repr(r))

    def test_rect_and_metadata_refuse_false_proof(self):
        r=route()
        r["texture_rect"]["width"]=52.
        with self.assertRaises(ValueError):
            atlas.receipt(r,source)
        r=route(True)
        r["texture"]=("bundle/other",*r["texture"][1:])
        with self.assertRaises(ValueError):
            atlas.receipt(r,source)
        r=route()
        r["uvTransform"]["x"]=0.1  # Not its exact decoded binary32 value.
        with self.assertRaises(ValueError):
            atlas.receipt(r,source)

    def test_report_has_only_counts_and_no_uv_claim(self):
        v=route(True)
        rows=[("resolved",v,True,()),("resolved",v,True,()),("authored_null",None,True,()),
              ("unverified_texture",None,True,())]
        with patch.object(atlas,"texture_routes",return_value=rows), \
             patch.object(atlas.links,"read",side_effect=lambda k,_:(None,source(k))):
            result=atlas.inventory(None,{})
        self.assertEqual(result["packed_atlas_rows"],{"verified_original_packed_metadata":2,
                         "authored_null":1,"unverified_original_texture_route":1})
        self.assertEqual(result["distinct_verified_atlas_sprites"],1)
        self.assertEqual(result["verified_native_sprite_uv_rows"],0)
        self.assertNotIn("atlas.assets",repr(result))
