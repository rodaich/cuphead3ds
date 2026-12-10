"""UnityPy's real Unity 2017 channel decoder with bounded synthetic data."""
import struct
import unittest

try:
    from .cuphead_sprite_mesh import StageIndexError, sprite_mesh_2017
except ImportError:
    from cuphead_sprite_mesh import StageIndexError, sprite_mesh_2017


class SpriteMeshTests(unittest.TestCase):
    def fixture(self):
        try:
            from UnityPy.classes import ChannelInfo, SpriteRenderData, SubMesh, VertexData
            from UnityPy.helpers.UnityVersion import UnityVersion
        except ImportError:
            self.skipTest("UnityPy not available")
        raw = struct.pack("<15f", -1, 0, 0, .125, .5, 1, 0, 0, .375, .5, 0, 2, 0, .25, .75)
        channels = [ChannelInfo(3, 0, 0, 0), ChannelInfo(0, 0, 0, 0),
                    ChannelInfo(0, 0, 0, 0), ChannelInfo(2, 0, 12, 0)]
        rd = SpriteRenderData(0, None, None, None,
                              m_VertexData=VertexData(raw, 3, channels),
                              m_IndexBuffer=list(struct.pack("<3H", 0, 2, 1)),
                              m_SubMeshes=[SubMesh(0, 0, 3, None, 3, baseVertex=0, topology=0)])
        return rd, UnityVersion.from_str("2017.4.40f1")

    def test_original_channel_order_and_winding(self):
        rd, ver = self.fixture()
        result = sprite_mesh_2017(rd, ver, "<")
        self.assertEqual([tuple(x) for x in result["positions"]],
                         [(-1., 0., 0.), (1., 0., 0.), (0., 2., 0.)])
        self.assertEqual([tuple(x) for x in result["sprite_raw_uv0"]],
                         [(.125, .5), (.375, .5), (.25, .75)])
        self.assertEqual(result["submesh_triangles"], [[(0, 2, 1)]])
        self.assertFalse(result["atlas_uv_verified"])

    def test_fail_closed_before_unitypy_decodes_bad_buffers(self):
        for problem in ("truncated", "overlap", "base", "index", "topology"):
            rd, ver = self.fixture()
            if problem == "truncated":
                rd.m_VertexData.m_DataSize = rd.m_VertexData.m_DataSize[:-1]
            elif problem == "overlap":
                rd.m_VertexData.m_Channels[3].offset = 8
            elif problem == "base":
                rd.m_SubMeshes[0].baseVertex = 1
            elif problem == "index":
                rd.m_IndexBuffer[2] = 4
            else:
                rd.m_SubMeshes[0].topology = 1
            with self.subTest(problem=problem), self.assertRaises(StageIndexError):
                sprite_mesh_2017(rd, ver, "<")
