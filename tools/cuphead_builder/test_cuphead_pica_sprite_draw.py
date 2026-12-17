"""Exercise ordered draw commands with an injectable host ledger, never a GPU."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

NATIVE=Path(__file__).resolve().parent/"native"

HEADER = r"""
#pragma once
#include <stdbool.h>
#include <stdint.h>
typedef uint32_t u32;
typedef struct { void *vertexShader, *geometryShader; } shaderProgram_s;
typedef struct { void *data; int fmt,minLevel,maxLevel,type; } C3D_Tex;
typedef struct { int count; } C3D_AttrInfo;
enum { GPU_RGBA8=1, GPU_TEX_2D=2, GPU_FLOAT=3, GPU_TRIANGLES=4 };
static inline int C3D_TexGetType(C3D_Tex *t) { return t->type; }
void GPUCMD_GetBuffer(u32 **,u32 *,u32 *);
void AttrInfo_Init(C3D_AttrInfo*);
int AttrInfo_AddLoader(C3D_AttrInfo*,int,int,int);
void C3D_BindProgram(shaderProgram_s *);
void C3D_SetAttrInfo(C3D_AttrInfo *);
void C3D_TexBind(int,C3D_Tex *);
void C3D_ImmDrawBegin(int);
void C3D_ImmSendAttrib(float,float,float,float);
void C3D_ImmDrawEnd(void);
"""

LEDGER = r"""
#include "cuphead_pica_sprite_draw.h"
#include <assert.h>

static unsigned char renderer, sprite, material, other;
static CupBoundSpriteLinks links;
static CupPicaSpriteFrame frame;
static CupPicaTextureSlot texture;
static C3D_Tex tex={&renderer,GPU_RGBA8,0,0,GPU_TEX_2D};
static shaderProgram_s program={&renderer,0};
static u32 buf_size=128, dummy;
static unsigned configured,ended,count,shader_count,units,unbound;
static bool authorize=true,ready=true;
static CupPicaPageCache ticket_cache;
static CupPicaPageTicket page_ticket;
static CupPicaTextureSlot other_page;
static CupPicaTextureSlot *ticket_texture;
CupPicaTextureSlot *cup_pica_pages_ticket_slot(CupPicaPageCache *cache,const CupPicaPageTicket *ticket)
{ return cache==&ticket_cache && ticket==&page_ticket ? ticket_texture : 0; }
static const float expected[9][4] = {
    {23,24,25,1}, {.91f,.92f,0,1}, {1,.6f,.7f,.8f},
    {13,14,15,1}, {.81f,.82f,0,1}, {.3f,.4f,.5f,.6f},
    {3,4,5,1}, {.71f,.72f,0,1}, {.2f,.3f,.4f,.5f}
};

static bool permit(void *c,void *h,CupPicaTextureUse use) { (void)c;(void)h;(void)use;return true; }
static void *create(void *c,uint16_t w,uint16_t h) { (void)c;(void)w;(void)h;return &tex; }
static bool upload(void *c,void *r,const void*d,size_t s){(void)c;(void)r;(void)d;(void)s;return true;}
static void destroy(void *c,void *r) {(void)c;(void)r;}
static const CupPicaTextureOps ops={permit,create,upload,destroy};
const CupPicaTextureOps *cup_pica_citro3d_ops(void) {return &ops;}
void *cup_pica_texture_borrow(CupPicaTextureSlot *slot) {assert(slot==&texture);return ready?&tex:0;}
int cup_u_read_sprite_link(const CupBoundSpriteLinks *state,const unsigned char *r,
                           const unsigned char **out,uint32_t *cnt)
{ if(state!=&links||r!=&renderer)return 0;*out=&sprite;*cnt=2;return 1;}
int cup_u_read_material_link(const CupBoundSpriteLinks *state,const unsigned char *r,
                              uint32_t ordinal,const unsigned char **out)
{ if(state!=&links||r!=&renderer||ordinal!=1)return 0;*out=&material;return 1;}

static bool verify(void *ctx,const CupPicaSpriteDraw *draw,CupPicaSpritePipeline *out) {
    assert(ctx==&frame && !cup_pica_sprite_end(&frame));
    assert(!cup_pica_sprite_submit(&frame,draw));
    *out=(CupPicaSpritePipeline){&texture,&program,16};
    return authorize;
}
static void configure(void *ctx,const CupPicaSpriteDraw *draw,C3D_Tex *selected) {
    assert(ctx==&frame && selected==&tex && draw->material==&material);
    ++configured;
}
void GPUCMD_GetBuffer(u32 **p,u32 *size,u32 *off) { *p=&dummy; *size=buf_size; *off=0; }
void AttrInfo_Init(C3D_AttrInfo *a){ a->count=0; }
int AttrInfo_AddLoader(C3D_AttrInfo *a,int r,int t,int n) {
    assert(r==a->count && t==GPU_FLOAT && n==(r==1?2:4)); return a->count++;
}
void C3D_BindProgram(shaderProgram_s *p){assert(p==&program);++shader_count;}
void C3D_SetAttrInfo(C3D_AttrInfo *a){assert(a->count==3);}
void C3D_TexBind(int unit,C3D_Tex *t){
    assert(unit==0);
    if(t){assert(t==&tex);++units;}
    else{assert(ended==2 && frame.owner==&frame);++unbound;}
}
void C3D_ImmDrawBegin(int p){assert(p==GPU_TRIANGLES&&configured&&count%9==0);}
void C3D_ImmDrawEnd(void){assert(count%9==0);++ended;}
void C3D_ImmSendAttrib(float a,float b,float c,float d){
    const float *v=expected[count++%9];assert(a==v[0]&&b==v[1]&&c==v[2]&&d==v[3]);
}

int main(void) {
    texture.ops=ops;
    const CupPicaSpriteDrawOps draw_ops={verify,configure};
    const CupPicaSpriteVertex vertices[]={
        {{3,4,5,1},{.71f,.72f},{.2f,.3f,.4f,.5f}},
        {{13,14,15,1},{.81f,.82f},{.3f,.4f,.5f,.6f}},
        {{23,24,25,1},{.91f,.92f},{1,.6f,.7f,.8f}}
    };
    const uint16_t actual[]={2,1,0}, bad[]={2,1,3};
    CupPicaSpriteDraw draw={&links,&renderer,&sprite,&material,1,7,vertices,actual,3,3};
    assert(cup_pica_sprite_begin(&frame,&draw_ops,&frame,7));
    CupPicaSpriteFrame copied=frame;
    assert(!cup_pica_sprite_submit(&copied,&draw));
    draw.order=8;
    assert(!cup_pica_sprite_submit(&frame,&draw));
    draw.order=7;
    draw.material=&other;
    assert(!cup_pica_sprite_submit(&frame,&draw));
    draw.material=&material;
    draw.indices=bad;
    assert(!cup_pica_sprite_submit(&frame,&draw));
    draw.indices=actual;
    authorize=false;
    assert(!cup_pica_sprite_submit(&frame,&draw));
    authorize=true;
    ready=false;
    assert(!cup_pica_sprite_submit(&frame,&draw));
    ready=true;
    buf_size=83; /* 3*12 + 32 + 16 = 84. */
    assert(!cup_pica_sprite_submit(&frame,&draw) && !configured && !count);
    buf_size=84;
    assert(!cup_pica_sprite_submit_on_page(&frame,&draw,&ticket_cache,&page_ticket));
    ticket_texture=&other_page;
    assert(!cup_pica_sprite_submit_on_page(&frame,&draw,&ticket_cache,&page_ticket) && !configured && !count);
    ticket_texture=&texture;
    assert(cup_pica_sprite_submit_on_page(&frame,&draw,&ticket_cache,&page_ticket));
    assert(count==9&&ended==1&&shader_count==1&&units==1);
    assert(!cup_pica_sprite_submit(&frame,&draw));
    draw.order=8;
    assert(cup_pica_sprite_submit(&frame,&draw));
    assert(count==18&&ended==2&&shader_count==2&&units==2);
    assert(cup_pica_sprite_end(&frame) && unbound==1);
    assert(cup_pica_sprite_begin(&frame,&draw_ops,&frame,0));
    assert(cup_pica_sprite_end(&frame) && unbound==1);
    assert(!cup_pica_sprite_submit(&frame,&draw));
    return 0;
}
"""


class PicaSpriteDrawTests(unittest.TestCase):
    def test_checked_original_order_geometry_and_texture_submission(self):
        cc=shutil.which("cc") or shutil.which("clang")
        if not cc:
            self.skipTest("host C compiler unavailable")
        with tempfile.TemporaryDirectory() as root:
            root=Path(root)
            (root/"citro3d.h").write_text(HEADER)
            (root/"ledger.c").write_text(LEDGER)
            obj=root/"ledger.exe"
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-D__3DS__",
                            "-I",str(root),"-I",str(NATIVE),str(root/"ledger.c"),
                            str(NATIVE/"cuphead_pica_sprite_draw.c"),"-o",str(obj)],
                           check=True)
            subprocess.run([str(obj)],check=True)
