"""No native source/layout proof may be inferred from a stock Windows draw receipt."""
from copy import deepcopy
from hashlib import sha256
import unittest
from unittest.mock import patch

from tools.cuphead_builder import cuphead_opening_trace_view_receipt as receipt


class TestOpeningViewReceipt(unittest.TestCase):
    def setUp(self):
        self.raw=bytes(range(32))
        self.key=dict(draw_call=100,shader_pass=1)
        self.binding=dict(self.key,source_slot=4)
        self.marker=dict(range=[99,101],shader_pass=1,shader_candidates=[100])
        self.route={4:dict(name="_MainTex",samplers={2}),7:dict(name="_Material",samplers={2,3})}
        self.src=dict(format="DXGI_FORMAT_B8G8R8A8_UNORM",width=1600,height=900,mip=0,
                      levels=1,samples=1,quality=0)
        self.mat=dict(self.src,format="DXGI_FORMAT_BC3_UNORM",width=5,height=4,mip=1)
        self.states=dict(self.key,complete=True,samplers={
            "2":dict(filter="D3D11_FILTER_MIN_MAG_LINEAR_MIP_POINT",u="D3D11_TEXTURE_ADDRESS_CLAMP",
                     v="D3D11_TEXTURE_ADDRESS_WRAP",min_lod="0",max_lod="15"),
            "3":dict(filter="D3D11_FILTER_COMPARISON_MIN_MAG_MIP_LINEAR",u="D3D11_TEXTURE_ADDRESS_WRAP",
                     v="D3D11_TEXTURE_ADDRESS_MIRROR",min_lod="0",max_lod="15")})
        self.views=dict(self.key,complete=True,views={
            "4":dict(view=self.src,name="_MainTex",samplers=[2],view_creation=50,resource_creation=40),
            "7":dict(view=self.mat,name="_Material",samplers=[2,3],view_creation=51,resource_creation=41)})
        self.target=dict(self.key,source=self.src,viewport_matches_target=True)
        self.orient=dict(self.key,target_top=True)
        self.material=dict(self.key,view=self.mat,sha256=sha256(self.raw).hexdigest())
        self.index=dict(passes=[{},{"progFragment":[{"shader_sha256":"a"*64}]}])

    def build(self):
        with patch.object(receipt,"live_routes",return_value=self.route) as routes:
            result=receipt.build_receipt(self.binding,self.marker,self.states,self.views,self.target,
                                         self.orient,self.material,self.raw,self.index)
            routes.assert_called_once_with(self.index,1,4)
            return result

    def test_exact_pairs_preserve_format_and_refuse_incompatible_filter(self):
        r=self.build()
        self.assertEqual([v["restricted_candidate"] for v in r["rows"]],[True,True,False])
        self.assertEqual(r["rows"][1]["filter"],dict(wrap_u=3,wrap_v=1,min_filter=2,mag_filter=2,mip_filter=1))
        self.assertEqual(r["rows"][1]["selected_mip_sha256"],self.material["sha256"])
        self.assertIsNone(r["rows"][2]["filter"])
        self.assertTrue(r["stock_destination_top"])
        self.assertFalse(r["native_source_rows_verified"])
        self.assertFalse(r["native_material_identity_verified"])

    def test_reject_mixed_draw_or_unmatched_shader_slot_or_wrong_block_hash(self):
        for record,k,value in ((self.orient,"draw_call",101),(self.target,"source",self.mat),
                               (self.states,"complete",False),(self.states,"samplers",{"2":{}}),
                               (self.views["views"]["7"],"name","unrelated"),
                               (self.views["views"]["7"],"samplers",[3]),
                               (self.views["views"]["7"],"resource_creation",40),
                               (self.material,"sha256","0"*64)):
            with self.subTest(k=k,value=value):
                before=deepcopy(record[k])
                record[k]=value
                try:
                    with self.assertRaises(ValueError):
                        self.build()
                finally:
                    record[k]=before

    def test_unsupported_color_view_not_relabelled_as_native_linear(self):
        self.mat["format"]="DXGI_FORMAT_BC3_UNORM_SRGB"
        self.assertEqual([v["restricted_candidate"] for v in self.build()["rows"]],[True,False,False])
