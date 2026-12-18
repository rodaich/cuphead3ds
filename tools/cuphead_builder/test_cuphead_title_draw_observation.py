from dataclasses import replace
import json
import unittest

from tools.cuphead_builder.cuphead_title_draw_observation import verify
from tools.cuphead_builder import test_cuphead_orthographic_observation as camera_fixture
from tools.cuphead_builder.test_cuphead_sprite_uv_observation import fixture


class TitleDrawTests(unittest.TestCase):
    def records(self):
        cam,want=camera_fixture.OrthographicObservationTests().fixture()
        uv,sprite,mesh=fixture()
        uv["binding_sha256"]="c"*64
        sprite=replace(sprite,binding_sha256="c"*64)
        record=dict(schema="cuphead-unity-title-draw-v1",pair_sha256="d"*64,
                    build_index=1,frame=want["frame"],material_ordinal=2,
                    sprite_uv=json.dumps(uv),camera=cam)
        inputs=dict(verified_pair_sha256="d"*64,expected_camera=want,
                    expected_sprite=sprite,expected_material_ordinal=2,mesh=mesh)
        return record,inputs

    def test_accepts_exact_pair_without_claiming_gpu_equivalence(self):
        record,inputs=self.records()
        accepted=verify(record,**inputs)
        self.assertEqual(accepted.camera.frame,123)
        self.assertEqual(accepted.sprite_uv.normalized_uv_words[0],(0x3f000000,0x80000000))
        self.assertFalse(accepted.sprite_uv.covers_sampler_state)
        self.assertNotIn("matrices",repr(accepted))

    def test_rejects_mixed_scene_frame_slot_engine_and_pair(self):
        record,inputs=self.records()
        for key,value in (("frame",124),("build_index",True),("build_index",0),
                          ("material_ordinal",0),("pair_sha256","e"*64),("sprite_uv","bad")):
            with self.subTest(key=key),self.assertRaises(ValueError):
                verify(dict(record,**{key:value}),**inputs)
        other=replace(inputs["expected_sprite"],engine_image_sha256="9"*64)
        with self.assertRaisesRegex(ValueError,"frame_or_engine_mismatch"):
            verify(record,**dict(inputs,expected_sprite=other))
