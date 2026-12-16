import os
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
        shader_digests=["12"*32,"34"*32,"56"*32]
        for invalid in (["12"*32], ["12"*32,"g"*64,"34"*32], ["0"*64,"12"*32,"34"*32]):
            with self.assertRaises(ValueError):
                emit_fragment_pack([plan]*3,shader_digests=invalid)
        if shutil.which("cc"):
            with tempfile.TemporaryDirectory() as d:
                d=Path(d)
                (d/"fragment.c").write_bytes(emit_fragment_pack([plan]*3,shader_digests=shader_digests))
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
    assert(p->source_sha256[0]==0x12 && p->source_sha256[31]==0x12);
    assert(cup_original_opening_fragments[1].source_sha256[31]==0x34);
    assert(cup_original_opening_fragments[2].source_sha256[31]==0x56);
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

    def test_sample_views_are_opened_only_from_original_roles_and_same_epoch(self):
        from pathlib import Path
        import shutil
        import subprocess
        import tempfile
        from tools.cuphead_builder.cuphead_opening_sample_routes import emit_sample_routes
        keys=tuple("ABCDEFG")
        plan={"sample_sites":[dict(texture=1,sampler=0,offset=5,resource="_MainTex"),
                              dict(texture=2,sampler=1,offset=8,resource="C")]}
        source, count=emit_sample_routes([plan]*3,keys)
        self.assertEqual(count,6)
        with self.assertRaisesRegex(ValueError,"opening_fragment_resource_route"):
            emit_sample_routes([{"sample_sites":[dict(plan["sample_sites"][0],resource="D")]}]*3,keys)
        if shutil.which("cc"):
            with tempfile.TemporaryDirectory() as d:
                d=Path(d)
                (d/"routes.c").write_bytes(source)
                (d/"test.c").write_text(r'''
#include "cuphead_opening_sample_routes.h"
#include <assert.h>
#include <string.h>
static unsigned char src,mat,grain;
static uint32_t live=7, mode, opened;
static const CupOpeningMip mip[1]={{0}};
static uint32_t epoch(void *c) { assert(!c); return live; }
static int prop(void *c,const unsigned char *m,const char *name,const unsigned char **t) {
    assert(!c && m==&mat && !strcmp(name,"C"));
    if (mode==2) return 0;
    *t=&grain;
    return 1;
}
static int view(void *c,uint32_t pass,const CupOpeningSampleRoute *r,const unsigned char *t,
                CupOpeningSampler *s) {
    assert(!c && pass==1);
    assert(r->role==CUP_OPENING_SOURCE ? t==&src && !strcmp(r->resource,"_MainTex") :
           t==&grain && !strcmp(r->resource,"C"));
    if (mode==1) live++;
    opened++;
    s->mips=mip;s->count=1;
    return 1;
}
int main(void) {
    CupOpeningSampleOwner o={0,epoch,prop,view};
    CupOpeningPreparedSamples out={0};
    assert(cup_opening_prepare_samples(&o,1,7,&src,&mat,&out));
    assert(out.count==2 && out.epoch==7 && out.sites[0].texture==1 &&
           out.sites[1].texture==2 && out.sites[1].sampler==1 && opened==2);
    out.count=99;
    mode=1;
    assert(!cup_opening_prepare_samples(&o,1,7,&src,&mat,&out) && out.count==99 && opened==3);
    live=7;mode=2;
    assert(!cup_opening_prepare_samples(&o,1,7,&src,&mat,&out) && out.count==99 && opened==4);
    return 0;
}
''')
                native=Path(__file__).with_name("native")
                subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",*([] if os.name=="nt" else ["-fsanitize=undefined"]),
                                "-I",str(native),str(native/"cuphead_opening_sample_routes.c"),
                                str(d/"routes.c"),str(d/"test.c"),"-o",str(d/("test.exe" if os.name=="nt" else "test"))],check=True)
                subprocess.run([str(d/("test.exe" if os.name=="nt" else "test"))],check=True)

    def test_native_sample_fragment_rasterizes_a_complete_controlled_quad(self):
        from pathlib import Path
        import shutil
        import subprocess
        import tempfile
        from tools.cuphead_builder.cuphead_opening_fragment_c import emit_fragment_pack
        if not shutil.which("cc"):
            self.skipTest("needs C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            plan=lower_pixel(*fixture())
            (d/"kernel.c").write_bytes(emit_fragment_pack([plan]*3))
            (d/"test.c").write_text(r'''
#include "cuphead_opening_raster.h"
#include <assert.h>
#include <string.h>

int main(void) {
    const uint8_t src[]={255,0,0,255, 0,255,0,255, 0,0,255,255, 64,96,128,192};
    uint8_t pixels[20]; memset(pixels,112,sizeof pixels);
    const CupOpeningMip mip={src,sizeof src,8,2,2};
    const uint32_t tl[]={0,0},tr[]={0x3f800000u,0},bl[]={0,0x3f800000u},
                   br[]={0x3f800000u,0x3f800000u};
    const CupOpeningScreenQuad q={{tl,tr,bl,br},0,2,0,1};
    CupOpeningPreparedSamples s={.count=1,.epoch=2,.sites={
        {{&mip,1,CUP_OPENING_CLAMP,CUP_OPENING_CLAMP,CUP_OPENING_POINT,
           CUP_OPENING_POINT,CUP_OPENING_POINT},3,1}}};
    const CupOpeningFragmentPass *p=&cup_original_opening_fragments[0];
    CupOpeningRasterSurface r={pixels,2,2,12,sizeof pixels};
    assert(!cup_opening_raster_quad(p,&q,&s,1,&r));
    assert(pixels[0]==112);
    assert(cup_opening_raster_quad(p,&q,&s,2,&r));
    const uint8_t want[]={0,0,255,255, 0,255,0,255, 112,112,112,112, 255,0,0,255,128,96,64,192};
    assert(!memcmp(pixels,want,sizeof want));
    s.sites[0].view.mag_filter=CUP_OPENING_LINEAR;
    pixels[0]=112;
    assert(!cup_opening_raster_quad(p,&q,&s,2,&r));
    assert(pixels[0]==112);
    return 0;
}
''')
            native=Path(__file__).with_name("native")
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2","-ffp-contract=off",
                            *([] if os.name=="nt" else ["-fsanitize=undefined"]),"-I",str(native),str(native/"cuphead_opening_raster.c"),
                            str(native/"cuphead_opening_sampler.c"),str(d/"kernel.c"),str(d/"test.c"),
                            "-lm","-o",str(d/("test.exe" if os.name=="nt" else "test"))],check=True)
            subprocess.run([str(d/("test.exe" if os.name=="nt" else "test"))],check=True)
