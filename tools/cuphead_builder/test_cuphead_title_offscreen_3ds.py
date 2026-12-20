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
#include "cuphead_opening_scanout.h"
#include <assert.h>
#include <stdlib.h>

static CupTitleOffscreen3ds queue;
static CupTitleDisplay3ds display;
static CupTitlePicaSession pages;
static CupOriginalDeviceBoot boot;
static C3D_RenderTarget target;
static CupPicaSpriteFrame gpu;
static int open_frame,transfer,acknowledged,draw_ok;
static uint32_t sampled_frame=7;
static const CupBoundSpriteLinks links;
static const unsigned char renderer=1,unchanged=2;
static unsigned char panel[CUP_OPENING_SCANOUT_BYTES],expected[sizeof panel];
static unsigned char rgba[CUP_OPENING_SCANOUT_RGBA_BYTES];
static uint32_t revision=12u,generation=9u;
static int mount_calls, mount_ok, close_calls, close_ok, title_active;
static int mutate_transfer,mutate_flush,flush_fails,wide,alias,flushes,swaps;
uint32_t cup_u_scene_membership_world_revision(uint32_t g) { return g==9 ? revision : 0; }
int gfxGetScreenFormat(int screen) { assert(screen==GFX_TOP); return 3; }
bool gfxIsWide(void) { return wide!=0; }
bool gfxIs3D(void) { return false; }
unsigned char *gfxGetFramebuffer(int screen,int side,u16 *w,u16 *h)
{
    assert(screen==GFX_TOP && side==GFX_LEFT);
    *w=240; *h=400;
    return alias?(unsigned char *)queue.linear:panel;
}
int GSPGPU_FlushDataCache(const void *ptr,size_t n)
{
    assert(ptr==panel && n==sizeof panel && queue.busy && !open_frame && !queue.pending);
    ++flushes;
    if (mutate_flush) ++revision;
    return flush_fails?-1:0;
}
void gfxScreenSwapBuffers(int screen,bool stereo)
{ assert(screen==GFX_TOP && !stereo && queue.busy); ++swaps; }

uint32_t cup_rt_generation(void) { return generation; }
int cup_title_scene_request_is_active(const CupTitleSceneRequest *t)
{ return t==&boot.session.title && title_active; }
static bool permit(void *a,void *b,CupPicaTextureUse c)
{ (void)a;(void)b;(void)c;return false; }
static void *create(void *a,uint16_t b,uint16_t c) { (void)a;(void)b;(void)c;return 0; }
static bool upload(void *a,void *b,const void *c,size_t n)
{ (void)a;(void)b;(void)c;(void)n;return false; }
static void destroy(void *a,void *b) { (void)a;(void)b; }
bool cup_title_pica_open_catalog(CupTitlePicaSession *p,const CupTitleSceneRequest *t,
    const CupTitlePageCatalog *c,const char *path,void *scratch,size_t n,size_t budget,
    bool (*done)(void *,uint32_t,uint64_t),void *ctx,const CupPicaTextureOps *ops,void *tex)
{
    assert(p==&display.pages && c && t==&boot.session.title && !path && scratch &&
           n==2048 && budget==4096 && done==cup_title_offscreen_3ds_device_done &&
           ctx==&display.queue && ops && !tex && target.live);
    assert(!cup_title_display_3ds_unmount(&display));
    ++mount_calls;
    if (!mount_ok) return false;
    p->owner=p; p->title=t; p->generation=t->generation;
    p->archive.device_done=done; p->archive.device_context=ctx;
    return true;
}
bool cup_title_pica_close(CupTitlePicaSession *p)
{
    assert(p==&display.pages && p->owner==p && target.live && display.scratch);
    assert(!cup_title_display_3ds_unmount(&display));
    ++close_calls;
    if (!close_ok) return false;
    p->owner=0;
    return true;
}
void *linearMemAlign(size_t n,size_t align) { return aligned_alloc(align,n); }
void linearFree(void *p) { free(p); }
C3D_RenderTarget *C3D_RenderTargetCreate(int w,int h,int c,int d)
{ assert(w==240 && h==400 && c==GPU_RB_RGBA8 && d==GPU_RB_DEPTH24_STENCIL8); target.live=1; return &target; }
void C3D_RenderTargetDelete(C3D_RenderTarget *t) { assert(t==&target && t->live); t->live=0; }
bool C3D_FrameBegin(int flags) { assert(!flags && !open_frame); open_frame=1; return true; }
bool C3D_FrameDrawOn(C3D_RenderTarget *t) { return t==&target && open_frame; }
void C3D_FrameEnd(int flags) { assert(!flags && open_frame); open_frame=0; }
int cup_opening_offscreen_3ds_readback(C3D_RenderTarget *t,u32 *raw)
{
    assert(t==&target && (raw==queue.linear || raw==display.queue.linear) && !open_frame && !((uintptr_t)raw&127u));
    if (mutate_transfer) ++revision;
    if (transfer) for (size_t i=0;i<CUP_OPENING_RT_BYTES/4u;++i) {
        uint8_t *p=(uint8_t *)raw+4*i;
        p[0]=0xce; p[1]=(uint8_t)i; p[2]=(uint8_t)(i>>8); p[3]=(uint8_t)(i>>16);
    }
    return transfer;
}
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
    pages.frame_revision=revision;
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
#define PRESENT() cup_title_offscreen_3ds_present(&queue,&boot,9,2,sampled_frame,setup,0,&gpu,&ops,0,0, \
                          &list,1,vertices,3,authority,0)
    sampled_frame++;
    wide=1;
    assert(!PRESENT() && !swaps && !flushes && queue.last_frame==sampled_frame-1);
    wide=0;
    alias=1;
    assert(!PRESENT() && !swaps && !flushes && acknowledged==4);
    alias=0;
    sampled_frame++;
    mutate_transfer=1;
    assert(!PRESENT() && !swaps && !flushes && acknowledged==5);
    mutate_transfer=0;
    sampled_frame++;
    mutate_flush=1;
    assert(!PRESENT() && !swaps && flushes==1 && acknowledged==6);
    mutate_flush=0;
    sampled_frame++;
    flush_fails=1;
    assert(!PRESENT() && !swaps && flushes==2 && acknowledged==7);
    flush_fails=0;
    sampled_frame++;
    assert(PRESENT() && swaps==1 && flushes==3 && acknowledged==8);
    assert(!PRESENT() && swaps==1 && flushes==3); /* never present the same frame twice */
    CupOpeningRasterSurface surface={.rgba=rgba,.bytes=sizeof rgba,.width=400,.height=240,.stride=1600};
    assert(cup_opening_unpack_tilted_gx((const uint8_t *)queue.linear,sizeof rgba,&surface));
    assert(cup_opening_pack_bgr_top(&surface,expected,sizeof expected));
    for (size_t i=0;i<sizeof panel;++i) assert(panel[i]==expected[i]);
    pages.owner=0;
    assert(cup_title_offscreen_3ds_close(&queue) && !target.live);
    const CupPicaTextureOps texture={permit,create,upload,destroy};
    CupPicaArchiveRow rows[]={{.width=8,.height=8,.bytes=256},{.width=32,.height=16,.bytes=2048}};
    const CupPicaPageGeometryRow geom[2]={0};
    const CupStageSpritePageRoute routes[1]={0};
    const CupTitlePageCatalog catalog={1,2,1,rows,geom,routes};
    boot.session.title.generation=9;
#define MOUNT(limit,budget) cup_title_display_3ds_mount(&display,&boot.session.title,&catalog,0,limit,budget,&texture,0)
    assert(!MOUNT(2048,4096) && !mount_calls && !target.live); /* title not active */
    title_active=1;
    assert(!MOUNT(2047,4096) && !MOUNT(2048,2047) && !mount_calls && !target.live);
    rows[1].width=31;
    assert(!MOUNT(2048,4096) && !mount_calls && !target.live);
    rows[1].width=32;
    assert(!MOUNT(2048,4096) && mount_calls==1 && !target.live && !display.scratch);
    mount_ok=1;
    assert(MOUNT(2048,4096) && target.live && display.scratch && display.scratch_bytes==2048);
    assert(!MOUNT(2048,4096) && mount_calls==2);
    void *held=display.scratch;
    generation=10;
    assert(!cup_title_display_3ds_unmount(&display) && !close_calls && display.scratch==held);
    generation=9;
    /* A drain failure cannot close storage. No old frame is presented. */
    title_active=0;
    display.queue.pending=11;
    transfer=0;
    assert(!cup_title_display_3ds_unmount(&display) && !close_calls && display.queue.pending==11);
    transfer=1;
    assert(!cup_title_display_3ds_unmount(&display) && close_calls==1 && !display.queue.pending &&
           display.scratch==held && target.live);
    close_ok=1;
    assert(cup_title_display_3ds_unmount(&display) && close_calls==2 && !display.scratch && !target.live);
    assert(cup_title_display_3ds_unmount(&display) && swaps==1);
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
                     "3ds/types.h":"#include <citro3d.h>\ntypedef unsigned short u16;",
                     "3ds/gfx.h":"#include <3ds/types.h>\nenum {GFX_TOP=1,GFX_LEFT=2,GSP_BGR8_OES=3};"
                     "\nint gfxGetScreenFormat(int); bool gfxIsWide(void); bool gfxIs3D(void);"
                     "\nunsigned char *gfxGetFramebuffer(int,int,u16 *,u16 *);"
                     "\nvoid gfxScreenSwapBuffers(int,bool);",
                     "3ds/result.h":"#define R_SUCCEEDED(x) ((x)>=0)",
                     "3ds/services/gspgpu.h":"#include <stddef.h>\nint GSPGPU_FlushDataCache(const void *,size_t);",
                     "3ds/gpu/enums.h":"",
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
                            str(ROOT/"native/cuphead_opening_scanout.c"),"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
