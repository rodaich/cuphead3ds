import unittest

from tools.cuphead_builder import cuphead_orthographic_observation as camera


class OrthographicObservationTests(unittest.TestCase):
    def fixture(self):
        expected=dict(binding_sha256="a"*64,engine_image_sha256="b"*64,unity_version="2017.4.9f1",
                      process_word_bytes=8,frame=123,pixel_width=1920,pixel_height=1080,culling_mask=-1)
        identity=[0x3f800000 if i%5==0 else 0 for i in range(16)]
        obs={**expected,"schema":"cuphead-unity-orthographic-matrices-v1",
             "camera_view":identity.copy(),"camera_projection_gl":identity.copy(),
             "renderer_local_to_world":identity.copy(),"viewport_rect":[0,0,0x3f800000,0x3f800000]}
        return obs,expected

    def test_keeps_cpu_camera_and_renderer_matrices_separate(self):
        obs,want=self.fixture()
        obs["camera_view"][1]=-2147483648
        obs["renderer_local_to_world"][1]=0x3f000000
        result=camera.verify(obs,want)
        self.assertEqual(result.culling_mask,0xffffffff)
        self.assertEqual(result.matrices[0][1],0x80000000)
        self.assertEqual(result.matrices[2][1],0x3f000000)
        self.assertNotIn("matrices",repr(result))

    def test_stale_frame_and_projective_or_unbounded_view_fail(self):
        for key,v,why in (("frame",124,"source_mismatch"),
                          ("camera_projection_gl",[0]*16,"not_affine"),
                          ("viewport_rect",[0x3f000000,0,0x3f800000,0x3f800000],"viewport_bounds"),
                          ("renderer_local_to_world",[0x7f800000]*16,"nonfinite")):
            obs,want=self.fixture()
            obs[key]=v
            with self.subTest(key=key),self.assertRaisesRegex(camera.CameraObservationError,why):
                camera.verify(obs,want)
