import unittest

from tools.cuphead_builder.cuphead_opening_trace_textures import live_routes, sampled_at_draw, texture_kind
from tools.cuphead_builder.test_cuphead_opening_trace_target import BINDING, MARKER, TEXTURE, calls


ROUTES={0:dict(name="_MainTex",samplers={1}),4:dict(name="_Grain",samplers={2})}


def trace(extra=b""):
    lines=calls().splitlines()
    tex=TEXTURE.replace(b"MipLevels = 1",b"MipLevels = 8").replace(b"R8G8B8A8_UNORM",b"BC3_UNORM_SRGB")
    initial=[
        b"5 ID3D11Device::CreateTexture2D(this = 0x1, pDesc = &"+tex+b", pInitialData = NULL, ppTexture2D = &0xA) = S_OK",
        b"6 ID3D11Device::CreateShaderResourceView(this = 0x1, pResource = 0xA, pDesc = NULL, ppSRView = &0xB) = S_OK",
    ]
    bound=b"13 ID3D11DeviceContext::PSSetShaderResources(this = 0x2, StartSlot = 4, NumViews = 1, ppShaderResourceViews = &0xB)"
    return b"\n".join(lines[:4]+initial+lines[4:-1]+[bound,extra,lines[-1]])


class TextureTraceTest(unittest.TestCase):
    def test_two_bound_views(self):
        found=sampled_at_draw(trace(),BINDING,MARKER,ROUTES)
        self.assertEqual(set(found),{0,4})
        self.assertEqual(texture_kind(found[4]),"bc_srgb_mipped")
        self.assertEqual(found[4]["samplers"],[2])

    def test_eviction_and_release(self):
        for extra in (b"14 ID3D11DeviceContext::PSSetShaderResources(this = 0x2, StartSlot = 4, NumViews = 1, ppShaderResourceViews = NULL)",
                      b"14 ID3D11Texture2D::Release(this = 0xA) = 0"):
            self.assertEqual(set(sampled_at_draw(trace(extra),BINDING,MARKER,ROUTES)),{0})

    def test_exact_original_slots(self):
        def site(t,s,name,off):
            return dict(texture=t,sampler=s,resource=name,offset=off,coordinates=[0,0])
        sites=[site(0,1,"_MainTex",7),site(4,2,"_Grain",11)]
        plan=dict(nodes=[["literal",0],["sample_channel",0,0],["sample_channel",1,0]],
                  outputs={"0":{"lanes":{"0":1,"1":2,"2":1,"3":2}}},input_modes={},sample_sites=sites)
        routing=[dict(offset=r["offset"],texture=r["texture"],sampler=r["sampler"],
                      route=dict(slot=r["texture"],name=r["resource"],multisampled=False)) for r in sites]
        index=dict(schema="cuphead-opening-dxbc-v3",
                   passes=[{"progFragment":[{"shader_sha256":"test"}]}],
                   texture_routes=[{"progFragment":[dict(sha256="test",sites=routing)]}],
                   pixel_plans=[[{"phase":None,"plan":plan}]])
        self.assertEqual(live_routes(index,0,0),ROUTES)
        routing[1]["route"]["multisampled"]=True
        with self.assertRaises(ValueError):
            live_routes(index,0,0)
