from decimal import Decimal
import unittest

from tools.cuphead_builder.cuphead_opening_trace_clear import full_color_clear, matches_uniform_readback, source_color_history

CREATE=b"1 ID3D11Device::CreateTexture2D(this = 0x1, pDesc = &{Width = 400, Height = 240, MipLevels = 1, ArraySize = 1, Format = DXGI_FORMAT_R8G8B8A8_UNORM, SampleDesc = {Count = 1, Quality = 0}, Usage = D3D11_USAGE_DEFAULT, BindFlags = 40, CPUAccessFlags = 0, MiscFlags = 0}, pInitialData = NULL, ppTexture2D = &0x123) = S_OK\n"
VIEW=b"2 ID3D11Device::CreateRenderTargetView(this = 0x1, pResource = 0x123, pDesc = NULL, ppRTView = &0x234) = S_OK\n"
CLEAR=b"3 ID3D11DeviceContext::ClearRenderTargetView(this = 0x42, pRenderTargetView = 0x234, ColorRGBA = {0.625, 0, 1, 1})\n"
DRAW=b"9 ID3D11DeviceContext::Draw(this = 0x42, VertexCount = 3, StartVertexLocation = 0)\n"

class ColorHistoryTests(unittest.TestCase):
    def test_candidate_reads_exact_components_after_clear(self):
        marker=b"4 ID3D11DeviceContext::CopySubresourceRegion(this = 0x42, pDstResource = 0x444, DstSubresource = 0, pSrcResource = 0x123)\n"
        self.assertEqual(full_color_clear(CREATE+VIEW+CLEAR+marker+DRAW,0x123,0x42,9),
                         (3,tuple(map(Decimal,("0.625",0,1,1)))))
        self.assertIsNone(full_color_clear(CREATE+VIEW+CLEAR+marker.replace(b"0x444",b"0x123")+DRAW,0x123,0x42,9))

    def test_orders_only_draws_with_the_exact_bound_source_after_last_clear(self):
        om=b"4 ID3D11DeviceContext::OMSetRenderTargets(this = 0x42, NumViews = 1, ppRenderTargetViews = &0x234, pDepthStencilView = 0x345)\n"
        first=DRAW.replace(b"9 ",b"5 ",1)
        second=b"6 ID3D11DeviceContext::DrawIndexed(this = 0x42, IndexCount = 12, StartIndexLocation = 0, BaseVertexLocation = -1)\n"
        trace=CREATE+VIEW+CLEAR+om+first+second+DRAW
        self.assertEqual(source_color_history(trace,0x123,0x42,9)[2],((5,"Draw"),(6,"DrawIndexed")))
        self.assertIsNone(full_color_clear(trace,0x123,0x42,9))
        newer=CLEAR.replace(b"3 ",b"7 ",1)
        self.assertEqual(source_color_history(trace[:-len(DRAW)]+newer+DRAW,0x123,0x42,9)[2],())
        for interrupted in (
            om.replace(b"0x234",b"0x345"),
            om.replace(b"NumViews = 1",b"NumViews = 2"),
            om.replace(b"0x42",b"0x92"),
            om+b"5 ID3D11DeviceContext::ClearState(this = 0x42)\n",
            om+b"5 ID3D11RenderTargetView::Release(this = 0x234) = 0\n",
            om+b"5 ID3D11DeviceContext::ExecuteCommandList(this = 0x42)\n",
        ):
            self.assertIsNone(source_color_history(CREATE+VIEW+CLEAR+interrupted+second+DRAW,0x123,0x42,9))
        with self.assertRaises(ValueError):
            source_color_history(trace[:-len(DRAW)]+DRAW.replace(b"0x42",b"0x98"),0x123,0x42,9)

    def test_depth_stencil_requires_a_typed_same_extent_view_bound_with_the_color_source(self):
        d24=(CREATE.replace(b"1 ID3D",b"4 ID3D",1).replace(b"R8G8B8A8_UNORM",b"D24_UNORM_S8_UINT")
             .replace(b"0x123",b"0x444"))
        dsv=b"5 ID3D11Device::CreateDepthStencilView(this = 0x1, pResource = 0x444, pDesc = NULL, ppDepthStencilView = &0x345) = S_OK\n"
        om=b"6 ID3D11DeviceContext::OMSetRenderTargets(this = 0x42, NumViews = 1, ppRenderTargetViews = &0x234, pDepthStencilView = 0x345)\n"
        depth=b"7 ID3D11DeviceContext::ClearDepthStencilView(this = 0x42, pDepthStencilView = 0x345, ClearFlags = D3D11_CLEAR_DEPTH | D3D11_CLEAR_STENCIL, Depth = 1, Stencil = 254)\n"
        lead=CREATE+VIEW+CLEAR
        self.assertEqual(source_color_history(lead+d24+dsv+om+depth+DRAW,0x123,0x42,9)[3],(7,1,254))
        explicit=dsv.replace(b"pDesc = NULL",b"pDesc = &{Format = DXGI_FORMAT_D24_UNORM_S8_UINT, ViewDimension = D3D11_DSV_DIMENSION_TEXTURE2D, Flags = 0, Texture2D = {MipSlice = 0}}")
        self.assertEqual(source_color_history(lead+d24+explicit+om+depth+DRAW,0x123,0x42,9)[3],(7,1,254))
        for tail in (
            d24.replace(b"Width = 400",b"Width = 800")+dsv+om+depth,
            d24+dsv+om.replace(b"0x345",b"NULL")+depth,
            d24+explicit.replace(b"Flags = 0",b"Flags = 1")+om+depth,
            d24+dsv+om+depth.replace(b"D3D11_CLEAR_DEPTH | D3D11_CLEAR_STENCIL",b"D3D11_CLEAR_DEPTH"),
            d24+dsv+om+depth.replace(b"Depth = 1",b"Depth = 0.5"),
            d24+dsv+om+depth.replace(b"Stencil = 254",b"Stencil = 256"),
            d24+dsv+om+depth.replace(b"0x42",b"0x77"),
            d24+dsv+om+depth+b"8 ID3D11Texture2D::Release(this = 0x444) = 0\n",
            d24+dsv+om+depth+b"8 ID3D11DeviceContext::CopyResource(this = 0x42, pDstResource = 0x444, pSrcResource = 0x999)\n",
            d24+dsv+d24.replace(b"4 ID3D",b"6 ID3D",1)+om.replace(b"6 ID3D",b"7 ID3D",1)
               +depth.replace(b"7 ID3D",b"8 ID3D",1),
        ):
            with self.subTest(tail=tail):
                self.assertIsNone(source_color_history(lead+tail+DRAW,0x123,0x42,9)[3])

    def test_other_lifetimes_formats_and_views_are_not_proof(self):
        for data in (CREATE.replace(b"MiscFlags = 0",b"MiscFlags = D3D11_RESOURCE_MISC_SHARED")+VIEW+CLEAR,
                     CREATE.replace(b"MipLevels = 1",b"MipLevels = 2")+VIEW+CLEAR,
                     CREATE.replace(b"RGBA",b"BGRA").replace(b"R8G8B8A8",b"B8G8R8A8")+VIEW+CLEAR,
                     CREATE+VIEW.replace(b"0x123",b"0xfff")+CLEAR,
                     CREATE+VIEW+CLEAR.replace(b"0x42",b"0x99"),
                     CREATE+VIEW+CLEAR+b"4 ID3D11Texture2D::Release(this = 0x123) = 0\n"):
            with self.subTest():
                self.assertIsNone(full_color_clear(data+DRAW,0x123,0x42,9))

    def test_possible_writes_including_unknown_or_other_context_invalidate(self):
        for op in (b"DrawIndexed",b"Dispatch",b"ExecuteCommandList",b"Unmap",b"DiscardView",b"UnknownMethod"):
            data=CREATE+VIEW+CLEAR+b"4 ID3D11DeviceContext::"+op+b"(this = 0x99)\n"+DRAW
            self.assertIsNone(full_color_clear(data,0x123,0x42,9))

    def test_readback_must_match_all_pixels_and_all_channels(self):
        clear=tuple(map(Decimal,("0.625","0.5",0,1)))
        raw=bytes((159,128,0,255))*8
        self.assertTrue(matches_uniform_readback(raw,clear,4,2))
        self.assertFalse(matches_uniform_readback(raw[:-1]+bytes((254,)),clear,4,2))
        with self.assertRaises(ValueError):
            matches_uniform_readback(raw[:-1],clear,4,2)

    def test_refuses_truncated_or_disordered_dump(self):
        for data in (CREATE+VIEW+CLEAR,CREATE+CLEAR+VIEW+DRAW):
            with self.assertRaises(ValueError):
                full_color_clear(data,0x123,0x42,9)
