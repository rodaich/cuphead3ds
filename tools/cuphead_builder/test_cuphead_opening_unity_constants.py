import unittest

from tools.cuphead_builder import cuphead_opening_unity_constants as u


def vec(name, offset, width=1):
    return dict(m_NameIndex=name,m_Index=offset,m_ArraySize=0,m_Type=0,m_Dim=width)


def fixture(*vars):
    entry = dict(m_BlobIndex=4,m_GpuProgramType=16,m_ShaderHardwareTier=0,
                 m_ConstantBufferBindings=[dict(m_NameIndex=2,m_Index=1)],
                 m_ConstantBuffers=[dict(m_NameIndex=2,m_Size=128,m_VectorParams=list(vars),m_MatrixParams=[])])
    authored = dict(m_NameIndices=[("buffer",2),("first",3),("second",4)],
                    progVertex=dict(m_SubPrograms=[entry]))
    shader = dict(reflection_phase="opening_rdef_missing",shader_sha256="test",
                  entry_index=0,index=4,unity_type=16,tier=0)
    registers = dict(sha256="test",buffers={1:dict(extent=[8])})
    plan = dict(nodes=[("constant",1,1,0)])
    return authored,shader,registers,plan


class UnityOpeningConstants(unittest.TestCase):
    def test_derives_bytes_instead_of_assuming_index_unit(self):
        result = u.bind_unity_vertex_buffers(*fixture(vec(3,0),vec(4,16)))
        self.assertEqual(result["index_scales"],[1])
        route, = result["routes"]
        self.assertEqual((route["buffer_name"],route["variable"],route["byte_offset"]),
                         ("buffer","second",16))

    def test_refuses_two_viable_layouts_that_route_different_members(self):
        with self.assertRaisesRegex(ValueError,"^opening_unity_constant_ambiguous$"):
            u.bind_unity_vertex_buffers(*fixture(vec(3,4),vec(4,16)))

    def test_same_route_can_agree_despite_unknown_unit(self):
        case = fixture(vec(3,0))
        case[3]["nodes"]=[("constant",1,0,0)]
        self.assertEqual(u.bind_unity_vertex_buffers(*case)["index_scales"],[1,4,16])

    def test_wont_bypass_malformed_reflection_or_cross_stage(self):
        case = fixture(vec(3,16))
        case[1]["reflection_phase"]="opening_rdef_version"
        with self.assertRaisesRegex(ValueError,"^opening_unity_constant_identity$"):
            u.bind_unity_vertex_buffers(*case)
        case[1]["reflection_phase"]="opening_rdef_missing"
        case[1]["index"]=7
        with self.assertRaisesRegex(ValueError,"^opening_unity_constant_identity$"):
            u.bind_unity_vertex_buffers(*case)
