import copy
from dataclasses import replace
import unittest

try:
    from .cuphead_sprite_uv_observation import (ExpectedSpriteUv, SpriteUvObservationError,
                                                accept_observed_sprite_uv)
except ImportError:
    from cuphead_sprite_uv_observation import (ExpectedSpriteUv, SpriteUvObservationError,
                                               accept_observed_sprite_uv)


def fixture():
    e=ExpectedSpriteUv("a"*64,"b"*64,"2017.4.9f1",8,(4096,4096),True)
    observation={
        "schema":"cuphead-observed-unity-sprite-uv-v1","binding_sha256":e.binding_sha256,
        "engine_image_sha256":e.engine_image_sha256,"unity_version":e.unity_version,
        "process_word_bytes":8,"width":4096,"height":4096,
        "position_xy_words":[-0x80000000,0,0x3f000000,0,0,0x3f800000],
        # Observed normalized UVs deliberately differ from stored Sprite UV0.
        "normalized_uv_xy_words":[0x3f000000,-0x80000000,0x3f800000,0,0x3f000000,0x3f000000],
        "triangle_indices":[2,1,0],
    }
    mesh={"positions":[(-0.0,0.,0.),(0.5,0.,0.),(0.,1.,0.)],"submesh_triangles":[[(2,1,0)]],
          "sprite_raw_uv0":[(0.0,0.0),(1.0,0.0),(0.0,1.0)],"atlas_uv_verified":False}
    return observation,e,mesh


class SpriteUvObservationTests(unittest.TestCase):
    def test_exact_observed_words_without_raw_uv_or_orientation_guess(self):
        d,e,m=fixture()
        out=accept_observed_sprite_uv(d,e,m)
        self.assertEqual(out.normalized_uv_words,((0x3f000000,0x80000000),(0x3f800000,0),(0x3f000000,0x3f000000)))
        self.assertEqual(out.submesh_triangles,((2,1,0),))
        self.assertFalse(out.covers_scanline_basis)
        self.assertFalse(out.covers_sampler_state)
        self.assertNotIn("1065353216",repr(out))

    def test_cannot_scope_to_same_size_different_engine_or_asset(self):
        d,e,m=fixture()
        for key,value in (("binding_sha256","c"*64),("engine_image_sha256","d"*64),
                          ("unity_version","2017.4.10f1"),("process_word_bytes",4)):
            with self.subTest(key=key),self.assertRaisesRegex(SpriteUvObservationError,"provenance_mismatch"):
                accept_observed_sprite_uv(dict(d,**{key:value}),e,m)
        with self.assertRaisesRegex(SpriteUvObservationError,"unverified_oracle_binding"):
            accept_observed_sprite_uv(d,replace(e,runtime_asset_binding_authenticated=False),m)

    def test_cannot_reindex_or_substitute_positions_and_uv_bits(self):
        d,e,m=fixture()
        for key,index,word,reason in (("triangle_indices",1,0,"index_order_mismatch"),
            ("position_xy_words",0,0,"vertex_order_mismatch"),
            ("normalized_uv_xy_words",0,0x7fc00001,"nonfinite_bit_word"),
            ("normalized_uv_xy_words",0,0xbf800000,"outside_texture"),
            ("normalized_uv_xy_words",0,0x3f800001,"outside_texture")):
            x=copy.deepcopy(d)
            x[key][index]=word
            with self.subTest(key=key,word=word),self.assertRaisesRegex(SpriteUvObservationError,reason):
                accept_observed_sprite_uv(x,e,m)
        m["positions"][0]=(-0.0,0.0,0.125)
        with self.assertRaisesRegex(SpriteUvObservationError,"unsupported_source_depth"):
            accept_observed_sprite_uv(d,e,m)
