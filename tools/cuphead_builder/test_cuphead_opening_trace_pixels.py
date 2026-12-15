import unittest

from tools.cuphead_builder.cuphead_opening_trace_pixels import compare,fetch,sampler_profile,scaled_axis
from tools.cuphead_builder.cuphead_opening_vertex_ir import f32_bits


class PixelTraceTest(unittest.TestCase):
    def test_same_filter_sampling_and_repeat(self):
        state={"filter":"D3D11_FILTER_MIN_MAG_LINEAR_MIP_POINT","u":"D3D11_TEXTURE_ADDRESS_WRAP",
               "v":"D3D11_TEXTURE_ADDRESS_CLAMP","min_lod":"0","max_lod":"3.40282347e38"}
        image=bytes([0,0,0,255, 255,0,0,255])
        self.assertEqual(fetch(image,2,1,sampler_profile(state),0.,0.5),(0.5,0.,0.,1.))
        self.assertEqual(fetch(image,2,1,("POINT","WRAP","CLAMP"),-0.1,0.5),(1.,0.,0.,1.))
        state["filter"]="D3D11_FILTER_MIN_POINT_MAG_LINEAR_MIP_POINT"
        with self.assertRaises(ValueError):
            sampler_profile(state)

    def test_d3d_minimum_precision_and_range_reduction(self):
        self.assertEqual(scaled_axis(0.5004,2,"WRAP",0.5,8),0.5)
        self.assertEqual(scaled_axis(-0.5004,2,"WRAP",0.5,8),0.5)
        self.assertEqual(scaled_axis(0.5009765625,2,"CLAMP",0.5,8),0.5) # exact half, even
        self.assertEqual(scaled_axis(3.0,2,"MIRROR",0.5,8),1.5)
        image=bytes([0,0,0,255, 255,0,0,255])
        self.assertEqual(fetch(image,2,1,("POINT","CLAMP","CLAMP"),0.4999,0.5,
                               subtexel_bits=8),(1.,0.,0.,1.))

    def test_full_viewport_origin_and_preserved_alpha(self):
        c=lambda x,y,u,v: list(map(f32_bits,(x,y,0,1,u,v)))
        replay=dict(outputs=[c(-1,1,0,0),c(1,1,1,0),c(-1,-1,0,1),c(1,-1,1,1)],
                    triangles=[0,1,2,2,1,3],ps_words=[])
        plan=dict(nodes=[["input",0,0],["input",0,1]]+[["sample_channel",0,i] for i in range(4)],
                  sample_sites=[dict(texture=0,sampler=0,coordinates=[0,1])],
                  outputs={0:{"lanes":{i:i+2 for i in range(4)}}})
        w,h=23,13
        rgb=lambda u,v: (1.,0.,0.,0.) if v<0.5 else (0.,0.,1.,0.)
        submit=lambda t,s,u,v: rgb(u,v)
        post=bytearray()
        for y in range(h):
            for x in range(w):
                r,g,b,_=rgb((x+0.5)/w,(h-y-0.5)/h)
                post.extend((int(r*255),int(g*255),int(b*255),20))
        prior=bytes([0,0,0,20])*w*h
        self.assertEqual(compare(plan,replay,w,h,prior,bytes(post),submit),(48,48,48,0))
        # A wrong result must not be converted into parity by guessing an axis.
        def flipped(t,s,u,v): return rgb(u,1-v)
        n,exact,near,max_error=compare(plan,replay,w,h,prior,bytes(post),flipped)
        self.assertGreater(max_error,0)
        self.assertLess(exact,n)
        self.assertLess(compare(plan,replay,w,h,prior,bytes(post),submit,bottom_origin=False)[1],n)

    def test_sparse_arm11_fragment_and_recorded_samples(self):
        import os
        import shlex
        from tools.cuphead_builder.cuphead_opening_trace_pixel_arm import verify
        from tools.cuphead_builder.cuphead_player_template_native import PlayerTemplateNativeError
        compiler=os.environ.get("CUPHEAD_TRACE_ARM11_CC")
        if not compiler:
            self.skipTest("requires an ARM11 toolchain and Unicorn")
        ff=f32_bits(1.)
        plan=dict(nodes=[["literal",0]]+[["sample_channel",0,i] for i in range(4)],
                  sample_sites=[dict(texture=2,sampler=3,coordinates=[0,0])],input_modes={},
                  outputs={0:{"lanes":{i:i+1 for i in range(4)}}})
        index=dict(pixel_plans=[[dict(plan=plan)]]*3)
        case=dict(inputs=[],samples=[[0,2,3,0,0,ff,0,ff,ff]],words=[ff,0,ff,ff],
                  prior_alpha=199,win=[255,0,255,199])
        verify(index,0,[],[case],1,shlex.split(compiler))
        case["samples"][0][4]=ff
        with self.assertRaises(PlayerTemplateNativeError) as e:
            verify(index,0,[],[case],1,shlex.split(compiler))
        self.assertEqual(e.exception.fixture_exit,2)
