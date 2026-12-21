from decimal import Decimal
import struct
import unittest

from tools.cuphead_builder.cuphead_opening_trace_clear import (
    clear_camera_candidate, full_color_clear, matches_uniform_readback, source_color_history,
)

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
        typeless=d24.replace(b"D24_UNORM_S8_UINT",b"R24G8_TYPELESS")
        self.assertEqual(source_color_history(lead+typeless+explicit+om+depth+DRAW,0x123,0x42,9)[3],(7,1,254))
        late=CLEAR.replace(b"3 ID3D",b"8 ID3D",1)
        prefix=CREATE+VIEW+typeless+explicit+om+depth
        self.assertEqual(source_color_history(prefix+late+DRAW,0x123,0x42,9)[3],(7,1,254))
        late=late.replace(b"8 ID3D",b"9 ID3D",1)
        last=DRAW.replace(b"9 ID3D",b"10 ID3D",1)
        state=b"8 ID3D11DeviceContext::OMSetDepthStencilState(this = 0x42, pDepthStencilState = NULL, StencilRef = 0)\n"
        self.assertEqual(source_color_history(prefix+state+late+last,0x123,0x42,10)[3],(7,1,254))
        for barrier in (
            state.replace(b"0x42",b"0x92"),
            om.replace(b"6 ID3D",b"8 ID3D",1).replace(b"0x345",b"NULL"),
            DRAW.replace(b"9 ID3D",b"8 ID3D",1),
            b"8 ID3D11DeviceContext::ClearState(this = 0x42)\n",
            b"8 ID3D11DeviceContext::CopyResource(this = 0x42, pDstResource = 0x444, pSrcResource = 0x999)\n",
            b"8 ID3D11DepthStencilView::Release(this = 0x345) = 0\n",
        ):
            with self.subTest(barrier=barrier):
                result=source_color_history(prefix+barrier+late+last,0x123,0x42,10)
                self.assertEqual(result[:2],(9,tuple(map(Decimal,("0.625",0,1,1)))))
                self.assertIsNone(result[3])

        for tail in (
            typeless+dsv+om+depth,
            typeless+explicit.replace(b"D24_UNORM_S8_UINT",b"R24G8_TYPELESS")+om+depth,
            typeless+explicit.replace(b"MipSlice = 0",b"MipSlice = 1")+om+depth,
            typeless.replace(b"Count = 1",b"Count = 4")+explicit+om+depth,
            typeless+explicit+om+depth+b"8 ID3D11Texture2D::Release(this = 0x444) = 0\n",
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

    def test_stock_camera_clear_candidate_requires_matching_frame_viewport_and_background(self):
        def words(*values):
            return b" ".join(str(v).encode() for v in struct.unpack("<"+len(values)*"i", struct.pack("<"+len(values)*"f",*values)))
        blit=(b"cuphead-opening-material-blit-v1 0 1 2 1\n"
              b"R 400 240 0 1 0 0\nR 400 240 0 1 0 0\nend\n")
        cam=(b"cuphead-opening-camera-census-v2 240 2 1 0 0 0 0\ncamera 1 1 1 1 2 0 1 "+
             words(0,0,1,1,.625,0,1,1)+b"\npixels "+words(0,0,400,240)+b" -1\n"+
             b"view "+words(1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1)+b"\n"+
             b"projection "+words(1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1)+b"\nend\n")
        ids=b"cuphead-opening-surface-ids-v1 240 2 0000000000000123 0000000000000234\nend\n"
        binding={"draw_call":9,"shader_pass":2}
        marker={"range":[8,10],"shader_pass":2,"shader_candidates":[9]}
        data=(3,tuple(map(Decimal,("0.625",0,1,1))),(),(7,1,254))
        found=clear_camera_candidate(data,blit,cam,ids,ids,400,240,binding,marker)
        self.assertEqual(found["color_rgba8"],[159,0,255,255])
        self.assertEqual(found["frame"],240)
        self.assertFalse(found["native_clear_authorized"])
        self.assertFalse(found["managed_hazards_sampled"])
        v3=cam[:-4].replace(b"-v2 ",b"-v3 ")
        clean=clear_camera_candidate(data,blit,v3+b"hazards 0 0 0 0 0\nend\n",ids,ids,400,240,binding,marker)
        self.assertTrue(clean["managed_hazards_sampled"])
        self.assertFalse(clean["native_clear_authorized"])
        for index in range(5):
            hazards=[b"0"]*5
            hazards[index]=b"1"
            hit=v3+b"hazards "+b" ".join(hazards)+b"\nend\n"
            self.assertIsNone(clear_camera_candidate(data,blit,hit,ids,ids,400,240,binding,marker))
        for altered in (
            cam.replace(b"240 2 1",b"241 2 1",1),
            cam.replace(b"2 1 0 0 0 0",b"2 1 0 0 0 1",1),
            cam.replace(b"camera 1 1 1 1 2 0 1",b"camera 1 1 1 1 2 0 0",1),
            cam.replace(words(0,0,400,240),words(1,0,400,240)),
            cam.replace(words(0,0,1,1,.625,0,1,1),words(0,0,1,1,1,0,1,1)),
        ):
            self.assertIsNone(clear_camera_candidate(data,blit,altered,ids,ids,400,240,binding,marker))
        self.assertIsNone(clear_camera_candidate(data[:-1]+(None,),blit,cam,ids,ids,400,240,binding,marker))
        self.assertIsNone(clear_camera_candidate(data[:2]+(((8,"Draw"),),data[3]),blit,cam,ids,ids,400,240,binding,marker))
        self.assertIsNone(clear_camera_candidate(data,blit,cam,ids,ids,400,240,binding,{**marker,"shader_candidates":[8]}))
        with self.assertRaises(ValueError):
            clear_camera_candidate(data,blit,cam,ids,ids.replace(b"00000234",b"00000999"),400,240,binding,marker)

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
