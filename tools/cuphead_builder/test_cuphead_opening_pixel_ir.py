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

    def test_division_and_native_fragment_pack_preserve_swizzles(self):
        from pathlib import Path
        import os
        import shutil
        import subprocess
        import tempfile
        from tools.cuphead_builder.cuphead_opening_fragment_c import emit_fragment_pack
        program,routes=fixture()
        swizzle=sum(i<<(4+2*i) for i in range(4))
        code=program["instructions"]
        code[2]["arguments"][:2]=reg(0,0,0xf2)
        code.insert(2,instruction(7,104,[1]))
        div=reg(2,0,0xf2)+reg(0,0,6|swizzle)+[(4<<12)|1,0x40000000]
        code.insert(-1,instruction(16,14,div))
        plan=lower_pixel(program,routes)
        sampler=lambda *_: (0.5,0.25,1.0,1.0)
        self.assertEqual(evaluate(plan,{0:{0:0.5,1:0.25}},{},sampler),
                         {0:{0:0.5,1:0.125,2:0.25,3:0.5}})
        if shutil.which("cc"):
            with tempfile.TemporaryDirectory() as d:
                d=Path(d)
                (d/"fragment.c").write_bytes(emit_fragment_pack([plan]*3))
                (d/"test.c").write_text(r'''
#include "cuphead_opening_fragment.h"
#include <assert.h>
static int available=1,calls;
static int sample(void *ctx,uint32_t site,uint32_t t,uint32_t s,
                  float u,float v,uint32_t rgba[4]) {
    assert(!ctx && !site && t==3 && s==1 && u==0.5f && v==0.25f);
    calls++;
    rgba[0]=0x3f000000; rgba[1]=0x3e800000; rgba[2]=rgba[3]=0x3f800000;
    return available;
}
int main(void) {
    uint32_t i[]={0x3f000000,0x3e800000}, o[4];
    const CupOpeningFragmentPass *p=&cup_original_opening_fragments[0];
    assert(p->varying_count==2 && p->constant_count==0);
    assert(p->eval(i,0,sample,0,o) && calls==1);
    assert(o[0]==0x3f000000 && o[1]==0x3e000000 && o[2]==0x3e800000 && o[3]==0x3f000000);
    o[0]=7; available=0;
    assert(!p->eval(i,0,sample,0,o) && o[0]==7);
    return 0;
}
''')
                native=Path(__file__).with_name("native")
                # MinGW on this CI does not ship libubsan, but the native
                # fragment assertions must still run. Linux retains UBSan.
                sanitizer=[] if os.name=="nt" else ["-fsanitize=undefined"]
                exe=d/("test.exe" if os.name=="nt" else "test")
                subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2","-ffp-contract=off",
                                *sanitizer,"-I",str(native),str(d/"fragment.c"),
                                str(d/"test.c"),"-o",str(exe)],check=True)
                subprocess.run([str(exe)],check=True)
