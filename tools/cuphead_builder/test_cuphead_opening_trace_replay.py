"""Exercise private replay identity, original word routing and quad admission."""
import copy
import json
import unittest

from tools.cuphead_builder.cuphead_opening_trace_replay import fullscreen_quad, replay
from tools.cuphead_builder.cuphead_opening_vertex_ir import f32_bits


def fixture():
    vk={"entry":7,"phase":None,"plan":dict(nodes=[
        ["input",0,0],["input",0,1],["literal",0],["constant",0,0,3]],
        outputs={0:{"lanes":{i:i for i in range(4)}}},input_modes={},sample_sites=[])}
    pk={"phase":None,"plan":dict(nodes=[["constant",2,0,0]]*4,
        outputs={0:{"lanes":{i:i for i in range(4)}}},input_modes={},sample_sites=[])}
    pos=dict(name="SV_POSITION",index=0,system=1,kind=3,used=15,register=0)
    variant=dict(shader_sha256="test",entry_index=7,signatures={"outputs":[pos]})
    index=dict(schema="cuphead-opening-dxbc-v3",passes=[{"progVertex":[variant]}],
               vertex_plans=[[vk]],pixel_plans=[[pk]],io_links=[{"vertex_sha256":"test","links":[]}])
    binding=dict(draw_call=72,shader_pass=0)
    row=lambda x,y: [f32_bits(y),f32_bits(x)] # intentionally reversed lanes
    ia=dict(binding,input=dict(lanes=[[0,1],[0,0]],
            vertex_words=[row(-1,1),row(1,1),row(-1,-1),row(1,-1)],triangle_indices=[0,1,2,1,2,3]))
    cb=dict(binding,words=[dict(stage="VS",slot=0,vector=0,lane=3,word=f32_bits(1)),
                           dict(stage="PS",slot=2,vector=0,lane=0,word=0x80000000)])
    return json.loads(json.dumps(index)),binding,ia,cb


class TraceReplayTest(unittest.TestCase):
    def test_packed_replay(self):
        out=replay(*fixture())
        self.assertEqual(out["outputs"][0],[f32_bits(-1),f32_bits(1),0,f32_bits(1)])
        self.assertEqual(out["ps_words"],[0x80000000])
        self.assertTrue(fullscreen_quad(out["outputs"],out["triangles"]))

    def test_narrow_quad_is_not_accepted(self):
        index,binding,ia,cb=fixture()
        ia["input"]["vertex_words"][0][1]=f32_bits(-0.9)
        out=replay(index,binding,ia,cb)
        self.assertFalse(fullscreen_quad(out["outputs"],out["triangles"]))

    def test_refusals(self):
        for mode in ("wrong_call","duplicate","missing_ps","missing_lane"):
            index,binding,ia,cb=fixture()
            if mode=="wrong_call": cb["draw_call"]+=1
            if mode=="duplicate": cb["words"].append(copy.copy(cb["words"][0]))
            if mode=="missing_ps": cb["words"].pop()
            if mode=="missing_lane": ia["input"]["lanes"][1][1]=2
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                replay(index,binding,ia,cb)


class TraceArm11Test(unittest.TestCase):
    def test_original_shape_on_arm11(self):
        import os
        import shlex
        from tools.cuphead_builder.cuphead_opening_trace_arm11 import verify
        from tools.cuphead_builder.cuphead_player_template_native import PlayerTemplateNativeError
        compiler=os.environ.get("CUPHEAD_TRACE_ARM11_CC")
        if not compiler:
            self.skipTest("requires an ARM11 toolchain and Unicorn")
        index,*records=fixture()
        result=replay(index,*records)
        for key in ("vertex_plans","pixel_plans","passes","io_links"):
            index[key]*=3
        verify(index,result,shlex.split(compiler))
        result["outputs"][0][2]=f32_bits(0.5)
        with self.assertRaises(PlayerTemplateNativeError) as failure:
            verify(index,result,shlex.split(compiler))
        self.assertEqual(failure.exception.fixture_exit,12)
