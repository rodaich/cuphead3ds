import unittest

from tools.cuphead_builder.cuphead_opening_trace_samplers import live_slots, sampler_at_draw


DESC=(b"{Filter = D3D11_FILTER_MIN_MAG_MIP_LINEAR, AddressU = D3D11_TEXTURE_ADDRESS_CLAMP, "
      b"AddressV = D3D11_TEXTURE_ADDRESS_WRAP, AddressW = D3D11_TEXTURE_ADDRESS_CLAMP, "
      b"MipLODBias = -0, MaxAnisotropy = 1, ComparisonFunc = D3D11_COMPARISON_NEVER, "
      b"BorderColor = {0, 0, 0, 0}, MinLOD = 0, MaxLOD = 3.40282347e+38}")


def trace(extra=(), desc=DESC):
    return b"\n".join([
        b"1 ID3D11Device::CreateSamplerState(this = 0x2, pSamplerDesc = &"+desc+b", ppSamplerState = &0x8) = S_OK",
        b"2 ID3D11DeviceContext::PSSetSamplers(this = 0x3, StartSlot = 0, NumSamplers = 3, ppSamplers = {0x8, NULL, 0x8})",
        *extra,
        b"90 ID3D11DeviceContext::DrawIndexed(this = 0x3, IndexCount = 6)",
    ])


class SamplerTraceTest(unittest.TestCase):
    def test_same_context_slots(self):
        data=trace([b"4 ID3D11DeviceContext::ClearState(this = 0x4)"])
        found=sampler_at_draw(data,90,3,{0,2,3})
        self.assertEqual(set(found),{0,2})
        self.assertEqual(found[0]["bias"],"-0")
        self.assertEqual(found[0]["v"],"D3D11_TEXTURE_ADDRESS_WRAP")
        self.assertIsNone(sampler_at_draw(data,90,4,{0,2}))

    def test_invalidation_is_limited_to_affected_slots(self):
        data=trace([b"4 ID3D11DeviceContext::PSSetSamplers(this = 0x3, StartSlot = 2, NumSamplers = 1, ppSamplers = &NULL)"])
        self.assertEqual(set(sampler_at_draw(data,90,3,{0,2})),{0})
        data=trace([b"4 ID3D11SamplerState::Release(this = 0x8) = 0"])
        self.assertEqual(sampler_at_draw(data,90,3,{0,2}),{})
        data=trace([b"4 ID3D11DeviceContext::ExecuteCommandList(this = 0x3, RestoreContextState = FALSE)"])
        self.assertEqual(sampler_at_draw(data,90,3,{0,2}),{})

    def test_shader_routes_only_live_sample_sites(self):
        plan=dict(nodes=[["literal",0],["sample_channel",0,0],["sample_channel",1,0]],
                  outputs={"0":{"lanes":{"0":1,"1":1,"2":1,"3":1}}},input_modes={},
                  sample_sites=[{"sampler":4,"coordinates":[0,0]},{"sampler":3,"coordinates":[0,0]}])
        index=dict(schema="cuphead-opening-dxbc-v3",
                   passes=[{"progFragment":[{"shader_sha256":"test"}]}],
                   registers=[{"progFragment":[{"sha256":"test"}]}],
                   pixel_plans=[[{"phase":None,"plan":plan}]])
        self.assertEqual(live_slots(index,0),{4})
        index["registers"][0]["progFragment"][0]["sha256"]="other"
        with self.assertRaises(ValueError):
            live_slots(index,0)
