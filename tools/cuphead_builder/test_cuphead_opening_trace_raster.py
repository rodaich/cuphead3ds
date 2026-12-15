import unittest

from tools.cuphead_builder.cuphead_opening_trace_raster import profile, raster_at_draw


VP=b"{TopLeftX = 0, TopLeftY = 0, Width = 1280, Height = 720, MinDepth = 0, MaxDepth = 1}"
RS=(b"{FillMode = D3D11_FILL_SOLID, CullMode = D3D11_CULL_NONE, FrontCounterClockwise = FALSE, "
    b"DepthBias = 0, DepthBiasClamp = 0, SlopeScaledDepthBias = 0, DepthClipEnable = TRUE, "
    b"ScissorEnable = FALSE, MultisampleEnable = FALSE, AntialiasedLineEnable = FALSE}")


def trace(extra=(),desc=RS, viewport=VP):
    return b"\n".join([
        b"1 ID3D11Device::CreateRasterizerState(this = 0x2, pRasterizerDesc = &"+
        desc+b", ppRasterizerState = &0x8) = S_OK",
        b"2 ID3D11DeviceContext::RSSetState(this = 0x3, pRasterizerState = 0x8)",
        b"3 ID3D11DeviceContext::RSSetViewports(this = 0x3, NumViewports = 1, pViewports = &"+viewport+b")",
        *extra,
        b"90 ID3D11DeviceContext::DrawIndexed(this = 0x3, IndexCount = 6)",
    ])


class RasterTest(unittest.TestCase):
    def test_exact_same_context_and_draw(self):
        data=trace([b"4 ID3D11DeviceContext::ClearState(this = 0x4)"])
        raster=raster_at_draw(data,90,3)
        self.assertEqual(profile(raster),"simple_rs")
        self.assertEqual(raster["rasterizer_origin"],"bound")
        self.assertIsNone(raster_at_draw(data,90,4))

    def test_mutations_not_assumed(self):
        for line,want in [
            (b"4 ID3D11DeviceContext::ExecuteCommandList(this = 0x3, RestoreContextState = FALSE)","viewport_unverified"),
            (b"4 ID3D11RasterizerState::Release(this = 0x8) = 0","rasterizer_unverified"),
            (b"4 ID3D11DeviceContext::RSSetState(this = 0x3, pRasterizerState = NULL)","rasterizer_not_simple"),
            (b"4 ID3D11DeviceContext::RSSetViewports(this = 0x3, NumViewports = 0, pViewports = NULL)","viewport_unverified"),
        ]:
            with self.subTest(want=want):
                self.assertEqual(profile(raster_at_draw(trace([line]),90,3)),want)

    def test_scissor_and_non_integral_viewport(self):
        desc=RS.replace(b"ScissorEnable = FALSE",b"ScissorEnable = TRUE")
        packet=raster_at_draw(trace([b"4 ID3D11DeviceContext::RSSetScissorRects(this = 0x3, NumRects = 1, "
                                    b"pRects = {{left = 1, top = 2, right = 100, bottom = 200}})"],desc),90,3)
        self.assertEqual(packet["scissors"],[["1","2","100","200"]])
        self.assertEqual(profile(packet),"scissor_enabled")
        self.assertEqual(profile(raster_at_draw(trace(viewport=VP.replace(b"1280",b"1.2805e3")),90,3)),
                         "viewport_not_origin_integral")

    def test_pointer_reincarnation_invalidates_bound_version(self):
        different=RS.replace(b"CULL_NONE",b"CULL_FRONT")
        data=trace([b"4 ID3D11RasterizerState::Release(this = 0x8) = 0",
                    b"5 ID3D11Device::CreateRasterizerState(this = 0x2, pRasterizerDesc = &"+different+
                    b", ppRasterizerState = &0x8) = S_OK"])
        self.assertEqual(profile(raster_at_draw(data,90,3)),"rasterizer_unverified")
