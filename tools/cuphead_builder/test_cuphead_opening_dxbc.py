import copy
import struct
import unittest

from tools.cuphead_builder import cuphead_opening_dxbc as d


def u(*words):
    return struct.pack("<"+"I"*len(words),*words)


def container(kind):
    shader=u((kind<<16)|0x40,3,0x0100003e)
    return b"DXBC"+bytes(16)+u(1,36+8+len(shader),1,36)+b"SHDR"+u(len(shader))+shader


def serialized(gpu,kind,channels=((0,1),)):
    # Unity's backend-specific prefix is not part of the DXBC envelope.
    payload=b"prefix"+container(kind)
    return (u(201708220,gpu,0,0,0,0,1,3)+b"KEY\0"+u(len(payload))+payload+
            b"\0"*((-len(payload))%4)+u(1,len(channels))+
            b"".join(u(*c) for c in channels)+u(1,0,0,0,0,0))


def shader_tree():
    v,f=serialized(15,1),serialized(17,0)
    raw=u(2,20,len(v),20+len(v),len(f))+v+f
    vertex={"m_GpuProgramType":15,"m_BlobIndex":0,"m_ShaderHardwareTier":1}
    fragment={"m_GpuProgramType":17,"m_BlobIndex":1,"m_ShaderHardwareTier":1}
    foreign={"m_GpuProgramType":7,"m_BlobIndex":99,"m_ShaderHardwareTier":1}
    p={"progVertex":{"m_SubPrograms":[foreign,vertex]},"progFragment":{"m_SubPrograms":[fragment]}}
    return dict(platforms=[0,4],offsets=[0,5],compressedLengths=[5,len(raw)],
                decompressedLengths=[5,len(raw)],compressedBlob=b"other"+raw,
                m_ParsedForm={"m_SubShaders":[{"m_Passes":[copy.deepcopy(p) for _ in range(3)]}]})


class OpeningDxbcTests(unittest.TestCase):
    def test_exact_pass_order_stage_and_platform_namespaces(self):
        tree=shader_tree()
        passes=tree["m_ParsedForm"]["m_SubShaders"][0]["m_Passes"]
        passes[1]["progVertex"]["m_SubPrograms"][1]["m_ShaderHardwareTier"]=2
        output=d.variant_map(tree,lambda src,n:src)
        self.assertEqual([p["progVertex"][0]["tier"] for p in output],[1,2,1])
        p=output[0]
        self.assertEqual(p["progFragment"][0]["keywords"],["KEY"])
        self.assertEqual(p["progFragment"][0]["model"],(4,0))
        self.assertEqual(p["progVertex"][0]["kind"],1)
        self.assertNotEqual(p["progVertex"][0]["sha256"],p["progFragment"][0]["sha256"])

    def test_unity_channel_tail_is_not_part_of_dxbc(self):
        raw=serialized(15,1,((2,1),(6,3)))
        row=d.program(raw,(0,len(raw)),1,4,15)
        self.assertEqual(row["channels"],[(2,1),(6,3)])
        self.assertEqual(row["parameter_bytes"],24)
        self.assertEqual(row["sha256"],d.dxbc(container(1),1,4)["sha256"])
        raw=serialized(15,1,((2,1),(2,3)))
        with self.assertRaisesRegex(ValueError,"^opening_dxbc_channels$"):
            d.program(raw,(0,len(raw)),1,4,15)

    def test_cross_stage_type_mismatch_is_not_a_valid_variant(self):
        tree=shader_tree()
        p=tree["m_ParsedForm"]["m_SubShaders"][0]["m_Passes"][0]
        p["progFragment"]["m_SubPrograms"][0]["m_BlobIndex"]=0
        with self.assertRaisesRegex(ValueError,"^opening_dxbc_subprogram_type$"):
            d.variant_map(tree,lambda src,n:src)
        with self.assertRaisesRegex(ValueError,"^opening_dxbc_shader$"):
            d.dxbc(container(1),0,4)

    def test_token_ir_preserves_stream_order_extended_opcode_and_custom_class(self):
        row=d.instruction_stream(u(0x40,10,53|(3<<11),3,0x1234,
                                   0x83000045,0x00000001,0x00300021,0x0100003e,0x0100003e))
        self.assertEqual([x["offset"] for x in row],[2,5,8,9])
        self.assertEqual([x["opcode"] for x in row],[53,69,62,62])
        self.assertEqual(row[0]["control"],3)
        self.assertEqual(row[0]["arguments"],(0x1234,))
        self.assertEqual(row[1]["extensions"],(1,))
        self.assertEqual(row[1]["arguments"],(0x00300021,))
        for raw,phase in ((u(0x40,3,0),"length"),(u(0x40,4,53,1),"length"),
                          (u(0x40,4,0x82000045,0x80000001),"extension"),
                          (u(0x40,4,0x80000091,2),"linkage")):
            with self.assertRaisesRegex(ValueError,phase):
                d.instruction_stream(raw)

    def test_bad_extents_refused_before_decompression_and_at_every_layer(self):
        tree=shader_tree()
        tree["compressedLengths"][1]+=1
        with self.assertRaisesRegex(ValueError,"^opening_dxbc_storage$"):
            d.variant_map(tree,lambda src,n:self.fail("must not decompress"))
        tree=shader_tree()
        blob=tree["compressedBlob"]
        tree["compressedBlob"]=blob[:17]+u(24)+blob[21:]
        with self.assertRaisesRegex(ValueError,"^opening_dxbc_storage$"):
            d.variant_map(tree,lambda src,n:src)
        c=container(0)
        with self.assertRaisesRegex(ValueError,"^opening_dxbc_chunk$"):
            d.dxbc(c[:32]+u(31)+c[36:],0,4)
        with self.assertRaisesRegex(ValueError,"^opening_dxbc_header$"):
            d.dxbc(c[:-1],0,4)

    def test_never_substitute_a_different_pass_or_platform(self):
        tree=shader_tree()
        tree["platforms"]=[4,4]
        with self.assertRaisesRegex(ValueError,"^opening_dxbc_platform$"):
            d.variant_map(tree,lambda src,n:src)
        tree=shader_tree()
        tree["m_ParsedForm"]["m_SubShaders"][0]["m_Passes"].pop()
        with self.assertRaisesRegex(ValueError,"^opening_dxbc_passes$"):
            d.variant_map(tree,lambda src,n:src)
