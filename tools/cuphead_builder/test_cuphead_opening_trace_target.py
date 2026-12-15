import unittest

from tools.cuphead_builder.cuphead_opening_trace_target import target_at_draw, typed_view, viewport_target


TEXTURE=(b"{Width = 1280, Height = 720, MipLevels = 1, ArraySize = 1, Format = DXGI_FORMAT_R8G8B8A8_UNORM, "
         b"SampleDesc = {Count = 1, Quality = 0}, Usage = D3D11_USAGE_DEFAULT}")
SRV=(b"&{Format = DXGI_FORMAT_R8G8B8A8_UNORM_SRGB, ViewDimension = D3D11_SRV_DIMENSION_TEXTURE2D, "
     b"Texture2D = {MostDetailedMip = 0, MipLevels = 1}}")
RTV=(b"&{Format = DXGI_FORMAT_R8G8B8A8_UNORM, ViewDimension = D3D11_RTV_DIMENSION_TEXTURE2D, "
     b"Texture2D = {MipSlice = 0}}")
BINDING=dict(draw_call=17,context=2,input_view=8,output_view=9,source_slot=0,shader_pass=1)
MARKER=dict(range=[10,19],source=4,destination=5,shader_pass=1,shader_candidates=[17])


def calls(dst=TEXTURE,rtv=RTV):
    return b"\n".join([
        b"1 ID3D11Device::CreateTexture2D(this = 0x1, pDesc = &"+TEXTURE+b", pInitialData = NULL, ppTexture2D = &0x4) = S_OK",
        b"2 ID3D11Device::CreateTexture2D(this = 0x1, pDesc = &"+dst+b", pInitialData = NULL, ppTexture2D = &0x5) = S_OK",
        b"3 ID3D11Device::CreateShaderResourceView(this = 0x1, pResource = 0x4, pDesc = "+SRV+b", ppSRView = &0x8) = S_OK",
        b"4 ID3D11Device::CreateRenderTargetView(this = 0x1, pResource = 0x5, pDesc = "+rtv+b", ppRTView = &0x9) = S_OK",
        b"11 ID3D11DeviceContext::OMSetRenderTargets(this = 0x2, NumViews = 1, ppRenderTargetViews = &0x9, pDepthStencilView = NULL)",
        b"12 ID3D11DeviceContext::PSSetShaderResources(this = 0x2, StartSlot = 0, NumViews = 1, ppShaderResourceViews = &0x8)",
        b"17 ID3D11DeviceContext::DrawIndexed(this = 0x2, IndexCount = 6)",
    ])


class TargetTraceTest(unittest.TestCase):
    def test_view_type_is_not_texture_type(self):
        packet=target_at_draw(calls(),BINDING,MARKER)
        self.assertEqual(packet["source"]["format"],"DXGI_FORMAT_R8G8B8A8_UNORM_SRGB")
        self.assertEqual(packet["destination"]["samples"],1)
        raster=dict(viewports=[dict(x="0",y="0",width="1280",height="720",min_depth="0",max_depth="1")],
                    rasterizer={"multisample":True})
        self.assertTrue(viewport_target(packet["destination"],raster))
        raster["viewports"][0]["width"]="1279"
        self.assertFalse(viewport_target(packet["destination"],raster))

    def test_multisample_target_is_not_flattened(self):
        tex=TEXTURE.replace(b"Count = 1",b"Count = 4")
        self.assertIsNone(target_at_draw(calls(tex,RTV),BINDING,MARKER)["destination"])
        ms=RTV.replace(b"TEXTURE2D,",b"TEXTURE2DMS,").replace(b"Texture2D = {MipSlice = 0}",b"Texture2DMS = {UnusedField_NothingToDefine = 0}")
        self.assertEqual(target_at_draw(calls(tex,ms),BINDING,MARKER)["destination"]["samples"],4)

    def test_wrong_draw_or_untyped_default_refuses(self):
        with self.assertRaises(ValueError):
            target_at_draw(calls(),dict(BINDING,input_view=12),MARKER)
        with self.assertRaises(ValueError):
            target_at_draw(calls(),dict(BINDING,context=3),MARKER)
        tex=dict(arrays=1,samples=1,format="DXGI_FORMAT_R8G8B8A8_TYPELESS",mips=1)
        self.assertIsNone(typed_view(b"NULL",tex,0))
