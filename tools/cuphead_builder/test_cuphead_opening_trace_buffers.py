import struct
import unittest

from tools.cuphead_builder import cuphead_opening_trace_buffers as buffers


class OpeningBufferTraceTests(unittest.TestCase):
    def rows(self):
        return [
            '1 ID3D11Device::CreateBuffer(this = 0x100, pDesc = &{ByteWidth = 64, Usage = D3D11_USAGE_DYNAMIC, BindFlags = D3D11_BIND_VERTEX_BUFFER, CPUAccessFlags = D3D11_CPU_ACCESS_WRITE}, pInitialData = NULL, ppBuffer = &0x202) = S_OK',
            '2 ID3D11Device::CreateBuffer(this = 0x100, pDesc = &{ByteWidth = 12, Usage = D3D11_USAGE_IMMUTABLE, BindFlags = D3D11_BIND_INDEX_BUFFER, CPUAccessFlags = 0}, pInitialData = &{pSysMem = blob(12), SysMemPitch = 0, SysMemSlicePitch = 0}, ppBuffer = &0x203) = S_OK',
            '3 ID3D11DeviceContext::Map(this = 0x99, pResource = 0x202, Subresource = 0, MapType = D3D11_MAP_WRITE_DISCARD, MapFlags = 0, pMappedResource = &{pData = 0x500, RowPitch = 64, DepthPitch = 64}) = S_OK',
            '4 memcpy(dest = 0x510, src = blob(32), n = 32) // fake',
            '5 ID3D11DeviceContext::Unmap(this = 0x99, pResource = 0x202, Subresource = 0)',
        ]

    def plan(self,rows):
        return buffers.plan_writes("\n".join(rows).encode(),8,{0x202:1,0x203:2})

    def test_exact_index_generation_and_partial_mapped_payload(self):
        plan=self.plan(self.rows())
        self.assertEqual(plan[0x202],(64,[(4,16,32)]))
        ia={"start":0,"count":6,"base_vertex":-1,"topology":"triangle_list",
            "index":[0x203,2,2,0],"vertex_streams":[[0,0x202,1,8,16,64]]}
        blobs={2:struct.pack("<6H",1,2,3,3,2,4),4:bytes(range(32))}
        geometry=buffers.recover_draw(ia,plan,lambda call,n:blobs[call])
        self.assertEqual(geometry["draw_indices"],[0,1,2,2,1,3])
        self.assertEqual(geometry["streams"][0]["rows"],[bytes(range(x,x+8)).hex() for x in range(0,32,8)])
        ia["vertex_streams"][0][4]=8
        with self.assertRaises(ValueError):
            buffers.recover_draw(ia,plan,lambda call,n:blobs[call])

    def test_copy_barrier_discard_and_mismatched_unmap_do_not_invent_bytes(self):
        rows=self.rows()
        self.assertEqual(self.plan(rows+[
            '6 ID3D11DeviceContext::CopyResource(this = 0x99, pDstResource = 0x202, pSrcResource = 0x999)'
        ])[0x202][1],[])
        with self.assertRaises(ValueError):
            self.plan(rows[:-1]+[rows[-1].replace('0x99','0x98')])
        with self.assertRaises(ValueError):
            self.plan(rows[:-1])
        with self.assertRaises(ValueError):
            self.plan(rows[:3]+[rows[3].replace('0x510','0x530'),rows[-1]])
        self.assertEqual(self.plan(rows+[
            '6 ID3D11DeviceContext1::DiscardView(this = 0x99, pResourceView = 0x999)'
        ])[0x202][1],[(4,16,32)])
