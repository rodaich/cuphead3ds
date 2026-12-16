from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

# The Windows MinGW runner does not ship libubsan.
SANITIZER_FLAGS = [] if os.name == "nt" else ["-fsanitize=undefined"]

from tools.cuphead_builder.cuphead_opening_uniform_source import emit_uniform_source


def field(lane=3):
    return dict(buffer_slot=2, vector=9, lane=lane, byte_offset=144+4*lane,
                variable_offset=4, buffer_name='Cb', variable='Color')


class OpeningNamedSource(unittest.TestCase):
    def test_requires_each_exact_live_lane_once(self):
        live = {(2, 9, 3)}
        for routes in (None, [], [field(2)], [field(), field()]):
            with self.assertRaisesRegex(ValueError, "^opening_uniform_routes$"):
                emit_uniform_source([([(2,9)], live, routes)]*3)

    @unittest.skipUnless(shutil.which("cc"), "needs host C")
    def test_transaction_preserves_bits_fails_without_writing_on_stale_or_missing(self):
        native = Path(__file__).parent / "native"
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d/"generated.c").write_bytes(emit_uniform_source(
                [([(2,9)], {(2,9,3)}, [field()]), ([],set(),[]), ([],set(),[])]))
            (d/"check.c").write_text(r'''
#include "cuphead_opening_uniform_source.h"
#include <assert.h>
#include <string.h>

static uint32_t now = 7;
static unsigned calls, mode;
static uint32_t epoch(void *ctx) { (void)ctx; return now; }
static int lookup(void *ctx, uint32_t pass, const char *b, const char *v,
                  uint32_t off, uint32_t *bits) {
    uint32_t nested[4];
    assert(pass == 0 && !strcmp(b,"Cb") && !strcmp(v,"Color") && off == 4);
    assert(!cup_opening_named_read(ctx,0,2,9,nested));
    calls++;
    if (mode==1) return 0;
    if (mode==2) now++;
    *bits = mode==3 ? 0x7f800000u : 0x80000000u;
    return 1;
}

int main(void) {
    CupOpeningNamedSource src = {&src,epoch,lookup,7,0};
    uint32_t out[4] = {1,2,3,4};
    assert(cup_opening_named_read(&src,0,2,9,out));
    assert(calls==1 && !out[0] && !out[1] && !out[2] && out[3]==0x80000000u);
    out[3]=99;
    assert(!cup_opening_named_read(&src,0,2,8,out));
    assert(!cup_opening_named_read(&src,1,2,9,out));
    for (mode=1;mode<=3;mode++) {
        now=7;
        assert(!cup_opening_named_read(&src,0,2,9,out) && out[3]==99);
    }
    assert(calls==4);
    return 0;
}
''')
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            *SANITIZER_FLAGS, "-I", str(native),
                            str(native/"cuphead_opening_uniform_source.c"),
                            str(d/"generated.c"), str(d/"check.c"), "-o", str(d/"check")], check=True)
            subprocess.run([str(d/"check")], check=True)

    @unittest.skipUnless(shutil.which("cc"), "needs host C")
    def test_original_material_callbacks_are_typed_and_scoped_to_draw(self):
        from tools.cuphead_builder.cuphead_opening_uniform_source import emit_material_source
        native = Path(__file__).parent / "native"
        keys = tuple("ABCDEFG")
        bound = dict(progVertex=[dict(properties={"B":dict(buffer=dict(name="Material"), dimension=1)})])
        empty = dict(progVertex=[dict(properties={})])
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            (d/"material.c").write_bytes(emit_material_source(keys,dict(passes=[bound,empty,empty])))
            (d/"check.c").write_text(r'''
#include "cuphead_opening_render_draw.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
#include "cuphead_start_fx_cache.h"
#include <assert.h>

static unsigned char ids[8];
static uint32_t gen=1;
uint32_t cup_rt_generation(void) { return gen; }
uint32_t cup_rt_typeof(const unsigned char *p) { return p == ids+7 ? 1 : (p == ids+6 ? CUP_START_FX_TEXTURE : 0); }
unsigned char *cup_rt_intern_string(const uint16_t *units, uint32_t n) {
    assert(n==1 && *units>='A' && *units<='G'); return ids+(*units-'A');
}

static int mode, submits, plain_blits, explicit_plain, permit_plain, texture_sets;
static uint32_t frame=19;
static CupOpeningRenderDraw draw;
static CupStartFxRender backend;
static int active(void *ctx,uint32_t g,uint32_t e) {
    assert(ctx==ids); return g==gen && e==frame;
}
static int plain(void *ctx,unsigned char *src,unsigned char *dst) {
    assert(ctx==ids && src==ids+1 && dst==ids+2);
    ++plain_blits;
    return 1;
}
static int routed_plain(void *ctx,uint32_t g,uint32_t e,unsigned char *src,unsigned char *dst) {
    assert(ctx==ids && src==ids+1 && dst==ids+2 && g==gen && e==frame);
    ++explicit_plain;
    return permit_plain;
}
static int check(void *ctx,unsigned char *fx,uint32_t *ready) {
    assert(ctx==ids && fx==ids+3); *ready=mode!=1; return 1;
}
static int vec(void *ctx,unsigned char *m,const unsigned char *key,const uint32_t v[4]) {
    assert(ctx==ids && m==ids+7 && key && v[0]==1);
    if (mode==2) frame++;
    return 1;
}
static int scalar(void *ctx,unsigned char *m,const unsigned char *key,uint32_t v) {
    assert(ctx==ids && m==ids+7 && key==ids+1 && v==42);
    return 1;
}
static int set_texture(void *ctx,unsigned char *m,const unsigned char *key,unsigned char *tex) {
    assert(ctx==ids && m==ids+7 && key==ids+2 && tex==ids+6);
    ++texture_sets;
    return mode!=7;
}
static int submit(void *ctx,uint32_t g,uint32_t e,unsigned char *src,unsigned char *dst,
    unsigned char *m,uint32_t pass,const CupOpeningMaterial *numeric) {
    assert(ctx==ids && g==gen && e==frame && src==ids+1 && dst==ids+2 && m==ids+7);
    assert(pass==0 && numeric->sealed && numeric->grain_texture==(mode==6 ? ids+6 : 0));
    uint32_t value=0;
    CupOpeningMaterial local=*numeric;
    assert(cup_opening_material_word(&local,pass,"Material","B",0,&value) && value==42);
    assert(!cup_opening_render_draw(&draw,&backend,active,submit,frame,ids+3,src,dst));
    ++submits;
    return mode!=5;
}
/* Controlled stand-in for the separately verified ARM11 original dispatcher. */
int cup_start_fx_render_original(const CupStartFxRender *v,unsigned char *fx,
                                  unsigned char *src,unsigned char *dst) {
    uint32_t ready, words[4]={1,2,3,4};
    if (!v->check_resources(v->context,fx,&ready)) return 0;
    if (!ready) return v->blit_plain(v->context,src,dst);
    for (unsigned i=0;i<7;i++) if (i!=1 && i!=2)
        if (!v->material_vector(v->context,ids+7,ids+i,words)) return 0;
    if (mode!=3 && !v->material_float(v->context,ids+7,ids+1,42)) return 0;
    if (mode>=6 && !v->material_texture(v->context,ids+7,mode==8 ? ids+1 : ids+2,ids+6)) return 0;
    return v->blit_material(v->context,mode==4 ? ids+6 : src,dst,ids+7,0);
}

int main(void) {
    CupOpeningMaterial m={0};
    uint32_t words[4]={1,2,3,4}, out=99;
    assert(cup_opening_material_begin(&m,ids+7,17));
    assert(!cup_opening_material_word(&m,0,"Material","B",0,&out) && out==99);
    assert(!cup_opening_material_seal(&m,ids+7,17));
    assert(!cup_opening_material_vector(&m,ids+7,ids+1,words));
    assert(!cup_opening_material_float(&m,ids+6,ids+1,42));
    assert(cup_opening_material_float(&m,ids+7,ids+1,42));
    assert(cup_opening_material_float(&m,ids+7,ids+1,0x80000000u));
    for (unsigned i=0;i<7;i++) if (i!=1 && i!=2)
        assert(cup_opening_material_vector(&m,ids+7,ids+i,words));
    assert(!cup_opening_material_seal(&m,ids+7,18));
    assert(cup_opening_material_seal(&m,ids+7,17));
    assert(!cup_opening_material_float(&m,ids+7,ids+1,4));
    assert(!cup_opening_material_word(&m,0,"Globals","B",0,&out) && out==99);
    assert(!cup_opening_material_word(&m,0,"Material","B",4,&out) && out==99);
    assert(!cup_opening_material_word(&m,1,"Material","B",0,&out) && out==99);
    assert(cup_opening_material_word(&m,0,"Material","B",0,&out) && out==0x80000000u);
    ++gen;
    assert(!cup_opening_material_word(&m,0,"Material","B",0,&out));
    assert(cup_opening_material_begin(&m,ids+7,18));
    assert(!cup_opening_material_seal(&m,ids+7,18));
    backend=(CupStartFxRender){.context=ids,.check_resources=check,.blit_plain=plain,
                              .material_vector=vec,.material_float=scalar,.material_texture=set_texture};
    for (mode=0;mode<=5;mode++) {
        frame=19;
        assert(cup_opening_render_draw(&draw,&backend,active,submit,frame,ids+3,ids+1,ids+2)==(mode<2));
        assert(!draw.busy);
    }
    assert(submits==2 && plain_blits==1);
    frame=19;mode=1;
    assert(!cup_opening_render_draw_with_submissions(&draw,&backend,ids,active,submit,routed_plain,
        frame,ids+3,ids+1,ids+2));
    permit_plain=1;
    assert(cup_opening_render_draw_with_submissions(&draw,&backend,ids,active,submit,routed_plain,
        frame,ids+3,ids+1,ids+2));
    mode=5;
    assert(!cup_opening_render_draw_with_submissions(&draw,&backend,ids,active,submit,routed_plain,
        frame,ids+3,ids+1,ids+2));
    assert(plain_blits==1 && explicit_plain==2 && submits==3);
    for (mode=6;mode<=8;++mode)
        assert(cup_opening_render_draw(&draw,&backend,active,submit,frame,ids+3,ids+1,ids+2)==(mode==6));
    assert(texture_sets==2 && submits==4);
    return 0;
}
''')
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",*SANITIZER_FLAGS,
                            "-I",str(native),str(native/"cuphead_opening_material.c"),
                            str(native/"cuphead_opening_render_draw.c"),
                            str(d/"material.c"),str(d/"check.c"),"-o",str(d/"check")],check=True)
            subprocess.run([str(d/"check")],check=True)
