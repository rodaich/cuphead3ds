import unittest

from tools.cuphead_builder.cuphead_opening_trace_output import desc, output_at_draw, qualify
from tools.cuphead_builder.cuphead_opening_trace_raster import DEFAULT_RASTER


FIRST=(b"{BlendEnable = FALSE, SrcBlend = D3D11_BLEND_ONE, DestBlend = D3D11_BLEND_ZERO, "
       b"BlendOp = D3D11_BLEND_OP_ADD, SrcBlendAlpha = D3D11_BLEND_ONE, DestBlendAlpha = D3D11_BLEND_ZERO, "
       b"BlendOpAlpha = D3D11_BLEND_OP_ADD, RenderTargetWriteMask = 15}")
OTHER=(b"{BlendEnable = FALSE, SrcBlend = 0x0, DestBlend = 0x0, BlendOp = 0x0, "
       b"SrcBlendAlpha = 0x0, DestBlendAlpha = 0x0, BlendOpAlpha = 0x0, RenderTargetWriteMask = 0}")
HEADER=b"{AlphaToCoverageEnable = FALSE, IndependentBlendEnable = FALSE, RenderTarget = {"
DESC=HEADER+b", ".join([FIRST]+[OTHER]*7)+b"}}"
TARGET=dict(source={"samples":1},destination={"samples":1},viewport_matches_target=True)
RASTER=dict(rasterizer=dict(DEFAULT_RASTER,cull="D3D11_CULL_NONE",front_ccw=True,multisample=True))


def trace(blend=DESC,mask=b"D3D11_DEFAULT_SAMPLE_MASK",extra=(),pointer=b"0x8"):
    return b"\n".join([
        b"1 ID3D11Device::CreateBlendState(this = 0x2, pBlendStateDesc = &"+blend+b", ppBlendState = &0x8) = S_OK",
        b"2 ID3D11DeviceContext::OMSetBlendState(this = 0x3, pBlendState = "+pointer+
        b", BlendFactor = {1, 1, 1, 1}, SampleMask = "+mask+b")",
        *extra,
        b"90 ID3D11DeviceContext::DrawIndexed(this = 0x3, IndexCount = 6)",
    ])


class OutputTraceTest(unittest.TestCase):
    def test_bound_single_sample_overwrite(self):
        result=output_at_draw(trace(),90,3)
        self.assertEqual(result["origin"],"bound")
        self.assertEqual(result["sample_mask"],0xffffffff)
        self.assertEqual(qualify(TARGET,RASTER,result),"single_sample_overwrite")

    def test_mask_blend_target_and_lifetime_not_assumed(self):
        result=output_at_draw(trace(mask=b"0x000000fe",pointer=b"NULL"),90,3)
        self.assertEqual(qualify(TARGET,RASTER,result),"not_overwrite")
        result=output_at_draw(trace(blend=DESC.replace(b"BlendEnable = FALSE",b"BlendEnable = TRUE",2)),90,3)
        self.assertEqual(qualify(TARGET,RASTER,result),"not_overwrite")
        result=output_at_draw(trace(extra=[b"4 ID3D11BlendState::Release(this = 0x8) = 0"]),90,3)
        self.assertEqual(qualify(TARGET,RASTER,result),"blend_unverified")
        result=output_at_draw(trace(),90,3)
        self.assertEqual(qualify(dict(TARGET,destination={"samples":4}),RASTER,result),"not_single_sample")
        self.assertIsNone(output_at_draw(trace(),90,4))

    def test_d3d11_1_logic_ops_preserved(self):
        row=FIRST.replace(b", SrcBlend",b", LogicOpEnable = TRUE, SrcBlend",1).replace(
            b", RenderTargetWriteMask",b", LogicOp = D3D11_LOGIC_OP_XOR, RenderTargetWriteMask")
        extended=HEADER+b", ".join([row]*8)+b"}}"
        self.assertIsNone(desc(extended,False))
        self.assertTrue(desc(extended,True)["logic"])
