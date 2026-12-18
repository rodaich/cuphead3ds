"""Test the SDK title queue with an explicit transfer/fence boundary."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder.test_cuphead_pica_sprite_draw import HEADER

ROOT=Path(__file__).resolve().parent
QUEUE=r"""
#include <stdbool.h>
typedef struct { int live; } C3D_RenderTarget;
enum {GPU_RB_RGBA8=1,GPU_RB_DEPTH24_STENCIL8=2};
C3D_RenderTarget *C3D_RenderTargetCreate(int,int,int,int);
void C3D_RenderTargetDelete(C3D_RenderTarget *);
bool C3D_FrameBegin(int);
bool C3D_FrameDrawOn(C3D_RenderTarget *);
void C3D_FrameEnd(int);
"""
FIXTURE=r"""
#include "cuphead_title_offscreen_3ds.h"
#include <assert.h>
#include <stdlib.h>

static CupTitleOffscreen3ds queue;
static CupTitlePicaSession pages;
static CupOriginalDeviceBoot boot;
static C3D_RenderTarget target;
static CupPicaSpriteFrame gpu;
static int open_frame,transfer,acknowledged,draw_ok;
static uint32_t sampled_frame=7;
static const CupBoundSpriteLinks links;
static const unsigned char renderer=1,unchanged=2;

uint32_t cup_rt_generation(void) { return 9; }
void *linearMemAlign(size_t n,size_t align) { return aligned_alloc(align,n); }
void linearFree(void *p) { free(p); }
C3D_RenderTarget *C3D_RenderTargetCreate(int w,int h,int c,int d)
{ assert(w==240 && h==400 && c==GPU_RB_RGBA8 && d==GPU_RB_DEPTH24_STENCIL8); target.live=1; return &target; }
void C3D_RenderTargetDelete(C3D_RenderTarget *t) { assert(t==&target && t->live); t->live=0; }
bool C3D_FrameBegin(int flags) { assert(!flags && !open_frame); open_frame=1; return true; }
bool C3D_FrameDrawOn(C3D_RenderTarget *t) { return t==&target && open_frame; }
void C3D_FrameEnd(int flags) { assert(!flags && open_frame); open_frame=0; }
int cup_opening_offscreen_3ds_readback(C3D_RenderTarget *t,u32 *raw)
{ assert(t==&target && raw==queue.linear && !open_frame && !((uintptr_t)raw&127u)); return transfer; }
bool cup_title_pica_ack(CupTitlePicaSession *p,uint64_t frame)
{
    assert(p==&pages && transfer && !open_frame && p->cache.sealed==frame &&
           cup_title_offscreen_3ds_device_done(p->archive.device_context,9,frame));
    ++acknowledged; p->cache.done=frame; return true;
}
const CupBoundSpriteLinks *cup_original_device_boot_title_sprite(const CupOriginalDeviceBoot *b,
    uint32_t g,uint32_t e,uint32_t f,const unsigned char *r)
{ return b==&boot && g==9 && e==2 && f==sampled_frame && r==&renderer ? &links : 0; }
static bool setup(void *ctx,uint32_t g,uint32_t e,uint32_t f)
{ return !ctx && open_frame && g==9 && e==2 && f==sampled_frame; }
bool cup_original_device_boot_draw_title_sprites(CupOriginalDeviceBoot *b,uint32_t g,uint32_t e,
    uint32_t f,CupTitlePicaSession *p,CupPicaSpriteFrame *gpu_frame,const CupPicaSpriteDrawOps *pipe,
    void *ctx,uint32_t first,uint32_t w,uint32_t h,const CupDeviceTitleSpriteDraw *list,uint32_t count,
    CupPicaSpriteVertex *verts,uint32_t cap,CupTitlePicaDrawAuthority auth,void *actx)
{
    assert(b==&boot && g==9 && e==2 && f==sampled_frame && p==&pages && gpu_frame==&gpu &&
           pipe && !ctx && !first && w==400 && h==240 && list && count==1 && verts && cap==3 &&
           auth && !actx && open_frame);
    assert(!cup_title_offscreen_3ds_drain(&queue) && !cup_title_offscreen_3ds_close(&queue));
    pages.cache.issued=pages.cache.sealed=f;
    return draw_ok!=0;
}
static bool authority(void *p,uint32_t g,uint32_t rev,uint64_t f,const CupStageSpritePageRoute *r,
                      uint32_t page,const CupPicaSpriteDraw *d)
{ (void)p;(void)g;(void)rev;(void)f;(void)r;(void)page;(void)d; return false; }
int main(void)
{
    static const CupPicaSpriteDrawOps ops;
    const CupSpriteOrthoProjection view={.renderer=&renderer};
    const CupDeviceTitleSpriteDraw list={&view,0};
    CupPicaSpriteVertex vertices[3];
    const uint8_t *raw=&unchanged;
    assert(cup_title_offscreen_3ds_open(&queue,&pages));
    pages.owner=&pages; pages.title=&boot.session.title; pages.generation=9;
    pages.archive.device_context=&queue;
    pages.archive.device_done=cup_title_offscreen_3ds_device_done;
#define DRAW() cup_title_offscreen_3ds_render(&queue,&boot,9,2,sampled_frame,setup,0,&gpu,&ops,0,0, \
          &list,1,vertices,3,authority,0,&raw)
    draw_ok=1;
    assert(!DRAW() && raw==&unchanged && !acknowledged && queue.pending==7);
    assert(!cup_title_offscreen_3ds_close(&queue) && !DRAW() && !cup_title_offscreen_3ds_drain(&queue));
    transfer=1;
    assert(cup_title_offscreen_3ds_drain(&queue) && acknowledged==1 && !queue.pending && raw==&unchanged);
    sampled_frame++;
    draw_ok=0;
    assert(!DRAW() && raw==&unchanged && acknowledged==2 && !queue.pending);
    sampled_frame++;
    draw_ok=1;
    assert(DRAW() && raw==(const uint8_t *)queue.linear && acknowledged==3 && !queue.pending);
    assert(!DRAW() && !cup_title_offscreen_3ds_close(&queue));
    pages.owner=0;
    assert(cup_title_offscreen_3ds_close(&queue) && !target.live);
    return 0;
}
"""


class TitleOffscreenTests(unittest.TestCase):
    def test_refused_images_never_publish_and_cache_acks_only_after_transfer(self):
        cc=shutil.which("cc")
        if not cc or os.name=="nt":
            self.skipTest("requires Linux C compiler")
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            headers={"citro3d.h":HEADER,"c3d/renderqueue.h":QUEUE,
                     "3ds/types.h":"#include <citro3d.h>","3ds/gfx.h":"","3ds/gpu/enums.h":"",
                     "3ds/gpu/gx.h":"","3ds/allocator/linear.h":
                     "#include <stddef.h>\nvoid *linearMemAlign(size_t,size_t);\nvoid linearFree(void *);\n"}
            for name,content in headers.items():
                path=d/name
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_text(content,encoding="ascii")
            (d/"fixture.c").write_text(FIXTURE,encoding="ascii")
            exe=d/"fixture"
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-D__3DS__","-fsanitize=undefined",
                            "-I",str(d),"-I",str(ROOT/"native"),"-I",str(ROOT/"platform"),
                            str(d/"fixture.c"),str(ROOT/"platform/cuphead_title_offscreen_3ds.c"),
                            "-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
