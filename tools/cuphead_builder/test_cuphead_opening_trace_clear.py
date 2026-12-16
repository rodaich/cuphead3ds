from decimal import Decimal
import unittest

from tools.cuphead_builder.cuphead_opening_trace_clear import full_color_clear, matches_uniform_readback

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
