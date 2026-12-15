import unittest

from tools.cuphead_builder.cuphead_opening_trace_blocks import live_block_write, packed_blocks

VIEW=dict(format="DXGI_FORMAT_BC3_UNORM",mip=0,levels=1,width=7,height=5,samples=1,quality="0")
SELECT=dict(view=VIEW,resource_creation=5,view_creation=7)
DESC=(b"{Width = 7, Height = 5, MipLevels = 1, ArraySize = 1, Format = DXGI_FORMAT_BC3_UNORM, "
      b"SampleDesc = {Count = 1, Quality = 0}, Usage = D3D11_USAGE_DEFAULT, BindFlags = D3D11_BIND_SHADER_RESOURCE, "
      b"CPUAccessFlags = 0, MiscFlags = 0}")
INITIAL=b"&{pSysMem = blob(80), SysMemPitch = 48, SysMemSlicePitch = 0}"
UPDATE=(b"8 ID3D11DeviceContext::UpdateSubresource(this = 0x2, pDstResource = 0x4, DstSubresource = 0, "
        b"pDstBox = NULL, pSrcData = blob(64), SrcRowPitch = 32, SrcDepthPitch = 0)")


def trace(extra=(), initial=INITIAL):
    return b"\n".join([
        b"5 ID3D11Device::CreateTexture2D(this = 0x1, pDesc = &"+DESC+b", pInitialData = "+initial+
        b", ppTexture2D = &0x4) = S_OK",
        b"7 ID3D11Device::CreateShaderResourceView(this = 0x1, pResource = 0x4, pDesc = NULL, ppSRView = &0x9) = S_OK",
        *extra,
    ])


class TextureBlocksTest(unittest.TestCase):
    def test_last_complete_upload(self):
        self.assertEqual(live_block_write(trace(),15,SELECT),(5,80,48,"create"))
        selected=live_block_write(trace([UPDATE],b"NULL"),15,SELECT)
        self.assertEqual(selected,(8,64,32,"update"))
        raw=bytes(range(80))
        self.assertEqual(packed_blocks(raw,(5,80,48,"create"),VIEW),raw[:32]+raw[48:80])

    def test_partial_or_gpu_write_is_not_guessed(self):
        copy=b"9 ID3D11DeviceContext::CopyResource(this = 0x2, pDstResource = 0x4, pSrcResource = 0xa)"
        self.assertIsNone(live_block_write(trace([UPDATE,copy]),15,SELECT))
        changed=UPDATE.replace(b"pDstBox = NULL",b"pDstBox = &{left = 0}")
        self.assertIsNone(live_block_write(trace([changed]),15,SELECT))
        with self.assertRaises(ValueError):
            live_block_write(trace().replace(b"pResource = 0x4",b"pResource = 0xab"),15,SELECT)
