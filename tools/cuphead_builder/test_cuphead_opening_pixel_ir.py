import unittest

from tools.cuphead_builder.cuphead_opening_pixel_ir import lower_pixel
from tools.cuphead_builder.cuphead_opening_vertex_ir import evaluate


def reg(kind,slot,components):
    return [(1<<20)|(kind<<12)|components,slot]


def instruction(offset,opcode,args,control=0):
    return dict(offset=offset, opcode=opcode, arguments=args, control=control, extensions=[])


def fixture():
    swizzle=sum(i<<(4+2*i) for i in range(4))
    zyxw=sum(i<<(4+2*m) for m,i in enumerate((2,1,0,3)))
    program = dict(kind=0,model=(5,0),shader_sha256="pixels",entry_index=0,instructions=[
        instruction(2,98,reg(1,0,0x32),2),
        instruction(5,101,reg(2,0,0xf2)),
        instruction(8,69,reg(2,0,0xf2)+reg(1,0,6|swizzle)+reg(7,3,6|zyxw)+reg(6,1,0)),
        instruction(17,62,[])])
    routes=dict(sha256="pixels",entry=0,sites=[
        dict(offset=8,opcode=69,texture=3,sampler=1,control=0,extensions=[],route={},
             texture_declaration=dict(control=3,payload=[0x5555]),sampler_declaration=dict(control=0))])
    return program,routes


class OpeningPixel(unittest.TestCase):
    def test_sample_is_in_shader_order_with_resource_swizzle_and_evaluated_once(self):
        calls=[]
        def lookup(*args):
            calls.append(args)
            return (0.125,0.25,0.5,1)
        plan=lower_pixel(*fixture())
        self.assertEqual(evaluate(plan,{0:{0:0.5,1:0.25}},{},lookup),
                         {0:{0:0.5,1:0.25,2:0.125,3:1.0}})
        self.assertEqual(calls,[(3,1,0.5,0.25)])

    def test_rejects_mismatched_variant_sampler_and_dimension(self):
        program,routes=fixture()
        with self.assertRaisesRegex(ValueError,"opening_pixel_identity"):
            lower_pixel(program,dict(routes,sha256="other"))
        for bad in (dict(sampler=3),dict(texture_declaration=dict(control=4,payload=[0x5555])),dict(route=None)):
            with self.assertRaisesRegex(ValueError,"opening_vertex_sample_route"):
                lower_pixel(program,dict(routes,sites=[dict(routes["sites"][0],**bad)]))
        with self.assertRaisesRegex(ValueError,"opening_vertex_sample_provider"):
            evaluate(lower_pixel(program,routes),{0:{0:0.5,1:0.25}},{})
