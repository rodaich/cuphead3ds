"""Test-only SDK integration using the production platform entry, no game data.

This CLI is deliberately separate from startup-link: it cannot produce a
validated original build and does not consume private inputs.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from . import cuphead_arm11_runtime_link as core
from . import cuphead_original_startup_link as startup

FIXTURE=r"""
#include <3ds.h>
#include <citro2d.h>
#include <stdint.h>
#include <stdio.h>
#include "cuphead_original_startup_3ds.h"
#include "cuphead_object_arena.h"
#include "cuphead_first_awake.h"
#include "cuphead_opening_offscreen_3ds.h"
#include "cuphead_opening_scanout.h"
#include "cuphead_pica_sprite_draw.h"
#include "ctr_frame_timeline.h"
#include "ctr_fixed_step2d.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_sprite_state.h"
#include "fixture_sprite_shbin.inc"

_Alignas(8) static unsigned char arena[1024];
static C3D_RenderTarget *target;
static unsigned frames, loads, changed, proof;
static uint8_t unpacked[CUP_OPENING_SCANOUT_RGBA_BYTES];
static uint32_t first_generation;

/* These test colors and camera geometry never enter the game runtime.
 * Identify rather than assume which GX bytes correspond to source (x,y)
 * and RGBA. Two distinct frames must yield the same unique mapping. */
static int probe_readback(C3D_RenderTarget *off,u32 *buffer,unsigned variant,unsigned *mapping)
{
    const unsigned w=CUP_OPENING_RT_WIDTH,h=CUP_OPENING_RT_HEIGHT;
    static const unsigned char rgba[4][4]={
        {255,0,0,255},{0,255,0,255},{0,0,255,255},{255,255,255,255}};
    unsigned ok=1;
    if (!C3D_FrameBegin(0)) return 0;
    C2D_TargetClear(off,C2D_Color32(0,0,0,255));
    C2D_SceneBegin(off);
    for (unsigned i=0;i<4;++i) {
        const unsigned char *c=rgba[(i+variant)%4];
        ok &= C2D_DrawRectSolid((i&1)?w/2:0,(i&2)?h/2:0,0.5f,w/2,h/2,
                                C2D_Color32(c[0],c[1],c[2],c[3]));
    }
    C2D_Flush();
    C3D_FrameEnd(0);
    if (!ok || !cup_opening_offscreen_3ds_readback(off,buffer)) return 0;
    const unsigned char *bytes=(const unsigned char *)buffer;
    unsigned found=0;
    for (unsigned flip=0;flip<4;++flip)
      for (unsigned r=0;r<4;++r) for (unsigned g=0;g<4;++g)
        for (unsigned b=0;b<4;++b) {
            if (r==g || g==b || b==r) continue;
            unsigned a=6-r-g-b;
            unsigned valid=1;
            for (unsigned i=0;i<4 && valid;++i)
              for (unsigned k=0;k<3;++k) {
                const unsigned char *c=rgba[(i+variant)%4];
                unsigned x=((i&1)?3:1)*w/4+k-1;
                unsigned y=((i&2)?3:1)*h/4+k-1;
                if (flip&1) x=w-1-x;
                if (flip&2) y=h-1-y;
                const unsigned char *p=bytes+4*(y*w+x);
                if (p[r]!=c[0] || p[g]!=c[1] || p[b]!=c[2] || p[a]!=c[3]) valid=0;
              }
            if (valid) { ++found; *mapping=(flip<<8)|(a<<6)|(b<<4)|(g<<2)|r; }
        }
    if (found!=1) {
        printf("Offscreen calibration matches=%u centers=",found);
        for (unsigned i=0;i<4;++i) {
            unsigned x=((i&1)?3:1)*w/4,y=((i&2)?3:1)*h/4;
            printf(" %08lx",(unsigned long)buffer[y*w+x]);
        }
        puts("");
    }
    return found==1;
}

static int probe_tilted_source(C3D_RenderTarget *off,u32 *raw)
{
    static const struct { unsigned x,y; uint8_t r,g,b; } marks[]={
        {13,31,255,0,0},{361,19,0,255,0},{28,205,0,0,255},{373,221,255,255,255},
        {177,91,255,255,0}};
    CupOpeningRasterSurface surface={unpacked,400,240,1600,sizeof unpacked};
    if (!C3D_FrameBegin(0)) return 0;
    C2D_TargetClear(off,C2D_Color32(0,0,0,255));
    C2D_SceneBegin(off);
    C2D_SceneSize(CUP_OPENING_RT_WIDTH,CUP_OPENING_RT_HEIGHT,true);
    int ok=1;
    for (unsigned i=0;i<sizeof marks/sizeof marks[0];++i)
        ok &= C2D_DrawRectSolid(marks[i].x-3u,marks[i].y-2u,0.5f,7,5,
                               C2D_Color32(marks[i].r,marks[i].g,marks[i].b,255));
    C2D_Flush();
    C3D_FrameEnd(0);
    if (!ok || !cup_opening_offscreen_3ds_readback(off,raw) ||
        !cup_opening_unpack_tilted_gx((const uint8_t *)raw,CUP_OPENING_RT_BYTES,&surface)) return 0;
    for (unsigned y=0;y<surface.height;++y)
        for (unsigned x=0;x<surface.width;++x) {
            const uint8_t *p=unpacked+y*surface.stride+x*4u;
            uint8_t r=0,g=0,b=0;
            for (unsigned i=0;i<sizeof marks/sizeof marks[0];++i)
                if (x>=marks[i].x-3u && x<marks[i].x+4u &&
                    y>=marks[i].y-2u && y<marks[i].y+3u) {
                    r=marks[i].r; g=marks[i].g; b=marks[i].b;
                }
            if (p[0]!=r || p[1]!=g || p[2]!=b || p[3]!=255) return 0;
        }
    return 1;
}

/* Exercise the production camera's direct Citro3D clear, not C2D's
 * separate conversion. Every pixel and alpha byte must match, after the
 * same GX transfer and top-first unpack used by the opening. */
static int probe_direct_clear_rgba8(C3D_RenderTarget *off,u32 *raw)
{
    static const uint8_t colors[][4]={{23,97,181,39},{243,15,122,210}};
    CupOpeningRasterSurface surface={unpacked,400,240,1600,sizeof unpacked};
    const unsigned pixels=surface.width*surface.height;
    if (off->frameBuf.colorFmt!=GPU_RB_RGBA8 || off->frameBuf.depthFmt!=GPU_RB_DEPTH24_STENCIL8)
        return 0;
    for (unsigned n=0;n<sizeof colors/sizeof colors[0];++n) {
        const uint8_t *c=colors[n];
        if (!C3D_FrameBegin(0)) return 0;
        const int bound=C3D_FrameDrawOn(off);
        if (bound) C3D_RenderTargetClear(off,C3D_CLEAR_ALL,
            cup_opening_c3d_clear_rgba8(c[0],c[1],c[2],c[3]),0);
        C3D_FrameEnd(0);
        if (!bound || !cup_opening_offscreen_3ds_readback(off,raw) ||
            !cup_opening_unpack_tilted_gx((const uint8_t *)raw,CUP_OPENING_RT_BYTES,&surface)) return 0;
        for (unsigned i=0;i<pixels;++i)
            for (unsigned j=0;j<4u;++j)
                if (unpacked[4u*i+j]!=c[j]) return 0;
    }
    return 1;
}

/* Independently exercise the D24 low bytes and S8 high byte observed
 * in Azahar's DecodeD24S8 (2127.1.1, src/common/color.h). A stencil-only
 * draw has a positive and a negative control on each depth endpoint;
 * a depth-only draw distinguishes the two endpoints. No depth/stencil
 * writes after the clear. Do not infer the stock D3D depth convention. */
static int probe_direct_clear_d24s8(C3D_RenderTarget *off,u32 *raw)
{
    CupOpeningRasterSurface surface={unpacked,400,240,1600,sizeof unpacked};
    for (unsigned direction=0;direction<2;++direction)
    for (unsigned pattern=0;pattern<2;++pattern) {
        const unsigned stencil=pattern ? 0xcau : 0x35u;
        uint32_t depth_stencil;
        if (!cup_opening_c3d_clear_d24s8(
                direction?CUP_OPENING_D24_NATIVE_MAX:CUP_OPENING_D24_NATIVE_ZERO,
                (uint8_t)stencil,&depth_stencil)) return 0;
        if (!C3D_FrameBegin(0)) return 0;
        const int bound=C3D_FrameDrawOn(off);
        int ok=bound;
        if (bound) {
            C3D_RenderTargetClear(off,C3D_CLEAR_ALL,
                cup_opening_c3d_clear_rgba8(0,0,0,255),depth_stencil);
            C2D_SceneSize(CUP_OPENING_RT_WIDTH,CUP_OPENING_RT_HEIGHT,true);
            C3D_StencilOp(GPU_STENCIL_KEEP,GPU_STENCIL_KEEP,GPU_STENCIL_KEEP);
            C3D_DepthTest(false,GPU_ALWAYS,GPU_WRITE_COLOR);
            C3D_StencilTest(true,GPU_EQUAL,stencil,0xff,0);
            ok &= C2D_DrawRectSolid(11,17,0.5f,9,7,C2D_Color32(255,0,0,255));
            C2D_Flush();
            C3D_StencilTest(true,GPU_EQUAL,stencil^0xffu,0xff,0);
            ok &= C2D_DrawRectSolid(109,41,0.5f,9,7,C2D_Color32(0,0,255,255));
            C2D_Flush();
            C3D_StencilTest(false,GPU_ALWAYS,0,0xff,0);
            C3D_DepthTest(true,GPU_GEQUAL,GPU_WRITE_COLOR);
            ok &= C2D_DrawRectSolid(239,87,0.5f,9,7,C2D_Color32(0,255,0,255));
            C2D_Flush();
        }
        C3D_DepthTest(true,GPU_GEQUAL,GPU_WRITE_ALL);
        C3D_FrameEnd(0);
        if (!ok || !cup_opening_offscreen_3ds_readback(off,raw) ||
            !cup_opening_unpack_tilted_gx((const uint8_t *)raw,CUP_OPENING_RT_BYTES,&surface))
            return 0;
        for (unsigned y=0;y<surface.height;++y)
        for (unsigned x=0;x<surface.width;++x) {
            const uint8_t *p=unpacked+y*surface.stride+x*4u;
            const unsigned r=(x>=11 && x<20 && y>=17 && y<24) ? 255u : 0u;
            const unsigned g=(!direction && x>=239 && x<248 && y>=87 && y<94) ? 255u : 0u;
            if (p[0]!=r || p[1]!=g || p[2]!=0 || p[3]!=255) {
                printf("D24S8 test mismatch endpoint=%u stencil_pattern=%u x=%u y=%u rgba=%u,%u,%u,%u\n",
                    direction,pattern,x,y,(unsigned)p[0],(unsigned)p[1],(unsigned)p[2],(unsigned)p[3]);
                return 0;
            }
        }
    }
    return 1;
}

/* Synthetic pass through the same indexed sprite draw, texture allocator,
 * residency ticket and GPU readback as the native renderer. No game data. */
static CupBoundSpriteLinks sprite_links;
static unsigned char *probe_sprite,*probe_material;
static CupPicaSpriteFrame sprite_frame;
static CupPicaPageCache sprite_cache;
static CupPicaPageTicket sprite_ticket;
static shaderProgram_s sprite_program;
/* Two resident 512x512 RGBA8 textures = exactly 2 MiB of base-level data.
 * The three color patterns are generated in RAM; no private input files. */
#define FIXTURE_PAGE_SIDE 512u
#define FIXTURE_PAGE_BYTES (FIXTURE_PAGE_SIDE*FIXTURE_PAGE_SIDE*4u)
#define FIXTURE_CACHE_BYTES (2u*FIXTURE_PAGE_BYTES)
#define FIXTURE_RESIDENCY_FRAMES 12u
static _Alignas(128) uint8_t sprite_tiled[FIXTURE_PAGE_BYTES];
static const uint8_t fixture_colors[3][4]={{255,128,64,255},{17,203,31,255},{92,23,219,255}};
static uint64_t sprite_completed_frame;
static unsigned sprite_residency_frames,sprite_residency_blocks,sprite_residency_hits;
static unsigned sprite_peak_bytes,animation_frames,animation_changes;
static unsigned motion_frames,motion_steps,motion_dropped,motion_contacts;
static bool sprite_drained;
static const char *sprite_stage="not_run";
static unsigned sprite_x,sprite_y,sprite_seen[4];
static unsigned sprite_alpha_order;
static CupPicaPageKey fixture_page_key(unsigned page)
{ return (CupPicaPageKey){2,1,0,page}; }

static const unsigned char *fixture_asset(void *ctx,uint32_t type,CupRenderObjectKey key)
{
    if (ctx || key.file!=1 || key.path_hi) return NULL;
    if (type==CUP_U_SPRITE_ASSET && key.path_lo==2) return probe_sprite;
    if (type==CUP_U_MATERIAL_ASSET && key.path_lo==3) return probe_material;
    return NULL;
}
static bool fixture_page_resolve(void *ctx,uint32_t g,CupPicaPageKey key,CupPicaPageData *out)
{
    if (ctx || g!=first_generation || key.file!=2 || key.path_lo!=1 || key.path_hi || key.page>=3) return false;
    const uint8_t *rgba=fixture_colors[key.page];
    for (unsigned i=0;i<sizeof sprite_tiled;i+=4) {
        sprite_tiled[i]=rgba[3]; sprite_tiled[i+1]=rgba[2];
        sprite_tiled[i+2]=rgba[1]; sprite_tiled[i+3]=rgba[0];
    }
    *out=(CupPicaPageData){FIXTURE_PAGE_SIDE,FIXTURE_PAGE_SIDE,sprite_tiled,sizeof sprite_tiled};
    return true;
}
static bool fixture_page_done(void *ctx,uint32_t g,uint64_t frame)
{ return !ctx && g==first_generation && frame && frame<=sprite_completed_frame && sprite_drained; }
static bool fixture_texture_gate(void *ctx,const void *tex,CupPicaTextureUse how)
{
    return !ctx && (how==CUP_PICA_BEFORE_CREATE ? !tex : (tex &&
        (how!=CUP_PICA_BEFORE_RETIRE || (sprite_drained && !sprite_frame.owner))));
}
static CupPicaCitro3dGate sprite_gate={NULL,fixture_texture_gate};
static bool fixture_sprite_authorize(void *ctx,const CupPicaSpriteDraw *draw,CupPicaSpritePipeline *out)
{
    if (ctx || draw->order>=3 || draw->links!=&sprite_links) return false;
    *out=(CupPicaSpritePipeline){cup_pica_pages_ticket_slot(&sprite_cache,&sprite_ticket),&sprite_program,1024};
    return out->texture!=NULL;
}
static void fixture_sprite_configure(void *ctx,const CupPicaSpriteDraw *draw,C3D_Tex *tex)
{
    (void)ctx;(void)draw;
    C3D_TexSetFilter(tex,GPU_NEAREST,GPU_NEAREST);
    C3D_TexSetWrap(tex,GPU_CLAMP_TO_EDGE,GPU_CLAMP_TO_EDGE);
    for (unsigned i=0;i<6;++i) C3D_TexEnvInit(C3D_GetTexEnv(i));
    C3D_TexEnv *env=C3D_GetTexEnv(0);
    C3D_TexEnvSrc(env,C3D_Both,GPU_TEXTURE0,GPU_PRIMARY_COLOR,0);
    C3D_TexEnvFunc(env,C3D_Both,GPU_MODULATE);
}
/* Verify two different page handles in one GPU command stream, and a
 * fence-delayed eviction under an exact two-page budget. No game artwork. */
static int probe_residency_pair(C3D_RenderTarget *off,u32 *raw,unsigned char *renderer,
    const CupPicaSpriteDrawOps *pipeline,CupPicaPageTicket outer,CupPicaPageTicket inner)
{
    static const CupPicaSpriteVertex big[]={
        {{-.5f,-.5f,-.5f,1},{.5f,.5f},{1,1,1,1}},{{.5f,-.5f,-.5f,1},{.5f,.5f},{1,1,1,1}},
        {{.5f,.5f,-.5f,1},{.5f,.5f},{1,1,1,1}},{{-.5f,.5f,-.5f,1},{.5f,.5f},{1,1,1,1}}};
    static const CupPicaSpriteVertex small[]={
        {{-.25f,-.25f,-.5f,1},{.5f,.5f},{1,1,1,1}},{{.25f,-.25f,-.5f,1},{.5f,.5f},{1,1,1,1}},
        {{.25f,.25f,-.5f,1},{.5f,.5f},{1,1,1,1}},{{-.25f,.25f,-.5f,1},{.5f,.5f},{1,1,1,1}}};
    static const uint16_t idx[]={0,1,2,0,2,3};
    const CupPicaSpriteDraw draws[]={
        {&sprite_links,renderer,probe_sprite,probe_material,0,0,big,idx,4,6},
        {&sprite_links,renderer,probe_sprite,probe_material,0,1,small,idx,4,6}
    };
    int ok=0;
    if (!C3D_FrameBegin(0)) return 0;
    sprite_drained=false;
    const int bound=C3D_FrameDrawOn(off);
    if (bound) {
        C3D_RenderTargetClear(off,C3D_CLEAR_ALL,cup_opening_c3d_clear_rgba8(0,0,0,255),0);
        C3D_CullFace(GPU_CULL_NONE);
        C3D_DepthTest(false,GPU_ALWAYS,GPU_WRITE_COLOR);
        C3D_StencilTest(false,GPU_ALWAYS,0,0xff,0);
        C3D_AlphaTest(false,GPU_ALWAYS,0);
        C3D_AlphaBlend(GPU_BLEND_ADD,GPU_BLEND_ADD,GPU_ONE,GPU_ZERO,GPU_ONE,GPU_ZERO);
        if (cup_pica_sprite_begin(&sprite_frame,pipeline,NULL,0)) {
            sprite_ticket=outer;
            ok=cup_pica_sprite_submit_on_page(&sprite_frame,&draws[0],&sprite_cache,&outer);
            sprite_ticket=inner;
            ok=ok && cup_pica_sprite_submit_on_page(&sprite_frame,&draws[1],&sprite_cache,&inner)
                && sprite_frame.next_order==2;
            ok=cup_pica_sprite_end(&sprite_frame) && ok;
        }
    }
    C3D_FrameEnd(0);
    if (bound) sprite_drained=cup_opening_offscreen_3ds_readback(off,raw);
    if (sprite_drained) sprite_completed_frame=outer.frame;
    CupOpeningRasterSurface surface={unpacked,400,240,1600,sizeof unpacked};
    ok=ok && sprite_drained && cup_opening_unpack_tilted_gx((const uint8_t *)raw,CUP_OPENING_RT_BYTES,&surface);
    /* Check two non-overlapping regions for exact RGBA, not merely command
     * counters. The center must use the newly selected texture. */
    for (unsigned region=0;region<2 && ok;++region) {
        const uint8_t *rgba=fixture_colors[(region?inner:outer).key.page];
        const unsigned x0=region?180:115, x1=region?220:140;
        for (unsigned y=105;y<135 && ok;++y)
            for (unsigned x=x0;x<x1 && ok;++x) {
                const uint8_t *p=unpacked+y*surface.stride+x*4u;
                for (unsigned c=0;c<4;++c) if (p[c]!=rgba[c]) ok=0;
                if (!ok) {
                    sprite_x=x; sprite_y=y;
                    for (unsigned c=0;c<4;++c) sprite_seen[c]=p[c];
                }
            }
    }
    return ok;
}
static int probe_texture_residency(C3D_RenderTarget *off,u32 *raw,unsigned char *renderer,
    const CupPicaSpriteDrawOps *pipeline)
{
    CupPicaPageTicket previous_inner=sprite_ticket;
    for (unsigned step=0;step<FIXTURE_RESIDENCY_FRAMES;++step) {
        const uint64_t frame=2u+step;
        const unsigned a=step%3u,b=(step+1u)%3u,c=(step+2u)%3u;
        CupPicaPageTicket outer={0},inner={0},rejected={0};
        sprite_stage="residency_pin";
        if (!cup_pica_pages_begin(&sprite_cache,first_generation,frame) ||
            cup_pica_pages_ticket_slot(&sprite_cache,&previous_inner) ||
            !cup_pica_pages_acquire(&sprite_cache,first_generation,fixture_page_key(a),&outer) ||
            outer.index!=previous_inner.index) return 0;
        ++sprite_residency_hits;
        if (step) {
            /* Even after GPU readback, the cache must not evict an old page
             * until the caller has acknowledged the completed prior frame. */
            if (cup_pica_pages_acquire(&sprite_cache,first_generation,fixture_page_key(b),&rejected)
                || rejected.owner || sprite_cache.used!=FIXTURE_CACHE_BYTES) return 0;
            ++sprite_residency_blocks;
        }
        sprite_stage="residency_ack";
        if (!cup_pica_pages_ack(&sprite_cache,first_generation,frame-1) ||
            !cup_pica_pages_acquire(&sprite_cache,first_generation,fixture_page_key(b),&inner) ||
            outer.index==inner.index || sprite_cache.used!=FIXTURE_CACHE_BYTES) return 0;
        if (sprite_cache.used>sprite_peak_bytes) sprite_peak_bytes=(unsigned)sprite_cache.used;
        /* Both resident pages are now pinned: a third must fail safely. */
        if (cup_pica_pages_acquire(&sprite_cache,first_generation,fixture_page_key(c),&rejected)
            || rejected.owner || sprite_cache.used!=FIXTURE_CACHE_BYTES) return 0;
        ++sprite_residency_blocks;
        sprite_stage="residency_pixels";
        if (!probe_residency_pair(off,raw,renderer,pipeline,outer,inner) ||
            !cup_pica_pages_seal(&sprite_cache,first_generation)) return 0;
        previous_inner=inner;
        ++sprite_residency_frames;
    }
    return cup_pica_pages_ack(&sprite_cache,first_generation,1u+FIXTURE_RESIDENCY_FRAMES);
}
/* An independently specified timeline drives synthetic page selection.
 * Variable deltas sample both exact boundaries and multi-cycle skips.
 * The previously tested cache is reused, and pixels are checked each draw. */
static int probe_animation_timeline(C3D_RenderTarget *off,u32 *raw,unsigned char *renderer,
    const CupPicaSpriteDrawOps *pipeline)
{
    static const CtrTimelineFrame clip[]={{40,0},{110,1},{200,2}};
    static const uint32_t delta[]={0,17,23,0,69,1,89,1,16,231,30,400,23,100};
    static const uint32_t phase[]={0,17,40,40,109,110,199,0,16,47,77,77,100,0};
    static const unsigned expected[]={0,0,1,1,1,2,2,0,0,1,1,1,1,0};
    CtrTimeline timeline={0};
    if (!ctr_timeline_init(&timeline,clip,3,true)) return 0;
    unsigned previous=0;
    for (unsigned i=0;i<sizeof delta/sizeof delta[0];++i) {
        CtrTimelineSample sample={0};
        sprite_stage="animation_clock";
        if (!ctr_timeline_advance(&timeline,delta[i],&sample) ||
            sample.cursor!=phase[i] || sample.index!=expected[i] ||
            sample.value!=expected[i] || sample.finished) return 0;
        const uint64_t frame=2u+FIXTURE_RESIDENCY_FRAMES+i;
        CupPicaPageTicket inner={0},outer={0};
        sprite_stage="animation_cache";
        if (!cup_pica_pages_begin(&sprite_cache,first_generation,frame) ||
            !cup_pica_pages_acquire(&sprite_cache,first_generation,fixture_page_key(sample.value),&inner) ||
            !cup_pica_pages_acquire(&sprite_cache,first_generation,fixture_page_key((sample.value+2u)%3u),&outer) ||
            sprite_cache.used!=FIXTURE_CACHE_BYTES) return 0;
        sprite_stage="animation_pixels";
        if (!probe_residency_pair(off,raw,renderer,pipeline,outer,inner) ||
            !cup_pica_pages_seal(&sprite_cache,first_generation) ||
            !cup_pica_pages_ack(&sprite_cache,first_generation,frame)) return 0;
        if (i && previous!=sample.value) ++animation_changes;
        previous=sample.value;
        ++animation_frames;
    }
    return 1;
}
/* A standalone, generic rectangular motion fixture. The CPU integrates
 * fixed ticks, advances animation by simulated (not discarded) time, then
 * builds a tilted-screen quad from the resulting center. Verify the actual
 * GPU pixels inside and outside the moved quad, independent of draw counters. */
static int probe_motion_pixels(C3D_RenderTarget *off,u32 *raw,unsigned char *renderer,
    const CupPicaSpriteDrawOps *pipeline,CupPicaPageTicket page,int32_t cx,int32_t cy)
{
    const int32_t px[]={cx-12,cx+12,cx+12,cx-12};
    const int32_t py[]={cy-10,cy-10,cy+10,cy+10};
    CupPicaSpriteVertex verts[4];
    for (unsigned i=0;i<4;++i) {
        /* PICA's tilted viewport: screen right is -clipY and up +clipX. */
        verts[i]=(CupPicaSpriteVertex){{1.0f-2.0f*(float)py[i]/240.0f,
                         1.0f-2.0f*(float)px[i]/400.0f,-.5f,1.0f},
                         {.5f,.5f},{1,1,1,1}};
    }
    static const uint16_t idx[]={0,1,2,0,2,3};
    const CupPicaSpriteDraw draw={&sprite_links,renderer,probe_sprite,probe_material,
        0,0,verts,idx,4,6};
    if (!C3D_FrameBegin(0)) return 0;
    sprite_drained=false;
    int ok=0;
    const int bound=C3D_FrameDrawOn(off);
    if (bound) {
        C3D_RenderTargetClear(off,C3D_CLEAR_ALL,cup_opening_c3d_clear_rgba8(0,0,0,255),0);
        C3D_CullFace(GPU_CULL_NONE);
        C3D_DepthTest(false,GPU_ALWAYS,GPU_WRITE_COLOR);
        C3D_StencilTest(false,GPU_ALWAYS,0,0xff,0);
        C3D_AlphaTest(false,GPU_ALWAYS,0);
        C3D_AlphaBlend(GPU_BLEND_ADD,GPU_BLEND_ADD,GPU_ONE,GPU_ZERO,GPU_ONE,GPU_ZERO);
        if (cup_pica_sprite_begin(&sprite_frame,pipeline,NULL,0)) {
            sprite_ticket=page;
            ok=cup_pica_sprite_submit_on_page(&sprite_frame,&draw,&sprite_cache,&page)
                && sprite_frame.next_order==1;
            ok=cup_pica_sprite_end(&sprite_frame) && ok;
        }
    }
    C3D_FrameEnd(0);
    if (bound) sprite_drained=cup_opening_offscreen_3ds_readback(off,raw);
    if (sprite_drained) sprite_completed_frame=page.frame;
    CupOpeningRasterSurface surface={unpacked,400,240,1600,sizeof unpacked};
    ok=ok && sprite_drained && cup_opening_unpack_tilted_gx((const uint8_t *)raw,CUP_OPENING_RT_BYTES,&surface);
    const uint8_t *color=fixture_colors[page.key.page];
    static const uint8_t black[]={0,0,0,255};
    /* Exclude a narrow edge band because of rasterization rounding. All
     * interior values and all pixels well outside the quad must match. */
    for (int32_t y=0;y<240 && ok;++y)
        for (int32_t x=0;x<400 && ok;++x) {
            const bool inside=x>=cx-10 && x<cx+10 && y>=cy-8 && y<cy+8;
            const bool outside=x<cx-13 || x>=cx+13 || y<cy-11 || y>=cy+11;
            if (!inside && !outside) continue;
            const uint8_t *expected=inside?color:black;
            const uint8_t *actual=unpacked+(size_t)y*surface.stride+(size_t)x*4u;
            for (unsigned c=0;c<4;++c) if (actual[c]!=expected[c]) ok=0;
            if (!ok) {
                sprite_x=(unsigned)x; sprite_y=(unsigned)y;
                for (unsigned c=0;c<4;++c) sprite_seen[c]=actual[c];
            }
        }
    return ok;
}
static int probe_fixed_motion(C3D_RenderTarget *off,u32 *raw,unsigned char *renderer,
    const CupPicaSpriteDrawOps *pipeline)
{
    static const CtrTimelineFrame clip[]={{40,0},{110,1},{200,2}};
    static const uint32_t delta[]={0,16,4,20,13,47,0,100,20,40,250,10,10,40};
    static const struct { uint32_t steps,remainder,dropped; int32_t x,y; uint32_t phase,page; } expected[]={
        {0,0,0,110,75,0,0},{0,16,0,110,75,0,0},{1,0,0,120,80,20,0},
        {1,0,0,130,85,40,1},{0,13,0,130,85,40,1},{3,0,0,160,100,100,1},
        {0,0,0,160,100,100,1},{4,0,1,140,120,180,2},{1,0,0,130,125,0,0},
        {2,0,0,110,115,40,1},{4,10,8,150,95,120,2},{1,0,0,160,90,140,2},
        {0,10,0,160,90,140,2},{2,10,0,160,80,180,2}};
    CtrFixedClock clock={0};
    CtrTimeline timeline={0};
    CtrBody2D body={110,75,10,5};
    const CtrBounds2D bounds={110,170,75,125};
    if (!ctr_fixed_init(&clock,20,4) || !ctr_timeline_init(&timeline,clip,3,true)) return 0;
    for (unsigned i=0;i<sizeof delta/sizeof delta[0];++i) {
        CtrFixedBatch batch={0};
        CtrTimelineSample sample={0};
        sprite_stage="motion_clock";
        if (!ctr_fixed_advance(&clock,delta[i],&batch) || batch.steps!=expected[i].steps ||
            batch.remainder!=expected[i].remainder || batch.dropped_steps!=expected[i].dropped) return 0;
        for (unsigned j=0;j<batch.steps;++j) {
            uint32_t mask=0;
            if (!ctr_body_step(&body,&bounds,&mask)) return 0;
            motion_contacts+=(mask&CTR_HIT_X)!=0;
            motion_contacts+=(mask&CTR_HIT_Y)!=0;
        }
        motion_steps+=batch.steps;
        motion_dropped+=(unsigned)batch.dropped_steps;
        sprite_stage="motion_sync";
        if (body.x!=expected[i].x || body.y!=expected[i].y ||
            !ctr_timeline_advance(&timeline,(uint64_t)batch.steps*clock.step_ticks,&sample) ||
            sample.cursor!=expected[i].phase || sample.value!=expected[i].page) return 0;
        const uint64_t frame=2u+FIXTURE_RESIDENCY_FRAMES+animation_frames+i;
        CupPicaPageTicket ticket={0};
        sprite_stage="motion_cache";
        if (!cup_pica_pages_begin(&sprite_cache,first_generation,frame) ||
            !cup_pica_pages_acquire(&sprite_cache,first_generation,fixture_page_key(sample.value),&ticket) ||
            sprite_cache.used>FIXTURE_CACHE_BYTES) return 0;
        sprite_stage="motion_pixels";
        if (!probe_motion_pixels(off,raw,renderer,pipeline,ticket,body.x,body.y) ||
            !cup_pica_pages_seal(&sprite_cache,first_generation) ||
            !cup_pica_pages_ack(&sprite_cache,first_generation,frame)) return 0;
        ++motion_frames;
    }
    return 1;
}
static int probe_indexed_sprite(C3D_RenderTarget *off,u32 *raw)
{
    const CupRenderObjectKey material_key={1,3,0};
    const CupSpriteAuthoredLinks authored={{1,1,0},{1,2,0},&material_key,1};
    const CupPicaPageOps pages={fixture_page_resolve,fixture_page_done};
    const CupPicaSpriteDrawOps pipeline={fixture_sprite_authorize,fixture_sprite_configure};
    static const CupPicaSpriteVertex vertices[]={
        {{-.5f,-.5f,-.5f,1},{.5f,.5f},{1,1,1,1}},{{.5f,-.5f,-.5f,1},{.5f,.5f},{1,1,1,1}},
        {{.5f,.5f,-.5f,1},{.5f,.5f},{1,1,1,1}},{{-.5f,.5f,-.5f,1},{.5f,.5f},{1,1,1,1}}};
    /* Nested synthetic quads exercise ordered straight-alpha compositing.
     * The second draw halves the destination red/blue and preserves green.
     * A third draw with zero alpha must leave the blended center unchanged. */
    static const CupPicaSpriteVertex translucent[]={
        {{-.25f,-.25f,-.5f,1},{.5f,.5f},{0,1,0,.5f}},{{.25f,-.25f,-.5f,1},{.5f,.5f},{0,1,0,.5f}},
        {{.25f,.25f,-.5f,1},{.5f,.5f},{0,1,0,.5f}},{{-.25f,.25f,-.5f,1},{.5f,.5f},{0,1,0,.5f}}};
    static const CupPicaSpriteVertex transparent[]={
        {{-.125f,-.125f,-.5f,1},{.5f,.5f},{0,0,1,0}},{{.125f,-.125f,-.5f,1},{.5f,.5f},{0,0,1,0}},
        {{.125f,.125f,-.5f,1},{.5f,.5f},{0,0,1,0}},{{-.125f,.125f,-.5f,1},{.5f,.5f},{0,0,1,0}}};
    static const uint16_t indices[]={0,1,2,0,2,3};
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
    /* The typed linker requires the full renderer payload, not merely
     * an object header carrying the SpriteRenderer tag. */
    unsigned char *renderer=cup_rt_new(CUP_NATIVE_SPRITE_RENDERER,cup_u_sprite_renderer_payload_bytes());
    sprite_stage="sprite_links";
    probe_sprite=cup_u_new_render_asset_identity(CUP_U_SPRITE_ASSET,authored.sprite);
    probe_material=cup_u_new_render_asset_identity(CUP_U_MATERIAL_ASSET,material_key);
    if (!owner || !renderer || !cup_u_register(owner,owner) || !cup_u_register(renderer,owner) ||
        !probe_sprite || !probe_material ||
        !cup_u_bind_sprite_links(&sprite_links,renderer,authored.renderer,&authored,fixture_asset,NULL))
        return 0;
    sprite_stage="sprite_shader";
    DVLB_s *dvlb=DVLB_ParseFile((u32 *)fixture_sprite_shbin,sizeof fixture_sprite_shbin);
    if (!dvlb) return 0;
    shaderProgramInit(&sprite_program);
    shaderProgramSetVsh(&sprite_program,&dvlb->DVLE[0]);
    int ok=0;
    sprite_stage="sprite_page";
    if (!cup_pica_pages_init(&sprite_cache,first_generation,FIXTURE_CACHE_BYTES,&pages,NULL,
                            cup_pica_citro3d_ops(),&sprite_gate) ||
        !cup_pica_pages_begin(&sprite_cache,first_generation,1) ||
        !cup_pica_pages_acquire(&sprite_cache,first_generation,fixture_page_key(0),&sprite_ticket)) goto done;
    sprite_stage="sprite_frame";
    if (!C3D_FrameBegin(0)) goto done;
    int bound=C3D_FrameDrawOn(off);
    if (bound) {
        sprite_stage="sprite_submit";
        C3D_RenderTargetClear(off,C3D_CLEAR_ALL,cup_opening_c3d_clear_rgba8(0,0,0,255),0);
        C3D_CullFace(GPU_CULL_NONE);
        C3D_DepthTest(false,GPU_ALWAYS,GPU_WRITE_COLOR);
        C3D_StencilTest(false,GPU_ALWAYS,0,0xff,0);
        C3D_AlphaTest(false,GPU_ALWAYS,0);
        C3D_AlphaBlend(GPU_BLEND_ADD,GPU_BLEND_ADD,GPU_ONE,GPU_ZERO,GPU_ONE,GPU_ZERO);
        const CupPicaSpriteDraw draw={&sprite_links,renderer,probe_sprite,probe_material,0,0,vertices,indices,4,6};
        if (cup_pica_sprite_begin(&sprite_frame,&pipeline,NULL,0)) {
            ok=cup_pica_sprite_submit_on_page(&sprite_frame,&draw,&sprite_cache,&sprite_ticket) &&
                sprite_frame.next_order==1;
            const CupPicaSpriteDraw middle={&sprite_links,renderer,probe_sprite,probe_material,0,1,translucent,indices,4,6};
            const CupPicaSpriteDraw last={&sprite_links,renderer,probe_sprite,probe_material,0,2,transparent,indices,4,6};
            C3D_AlphaBlend(GPU_BLEND_ADD,GPU_BLEND_ADD,GPU_SRC_ALPHA,GPU_ONE_MINUS_SRC_ALPHA,
                           GPU_ONE,GPU_ONE_MINUS_SRC_ALPHA);
            /* A skipped order must be rejected without advancing the frame. */
            ok=ok && !cup_pica_sprite_submit_on_page(&sprite_frame,&last,&sprite_cache,&sprite_ticket) &&
                sprite_frame.next_order==1 &&
                cup_pica_sprite_submit_on_page(&sprite_frame,&middle,&sprite_cache,&sprite_ticket) &&
                sprite_frame.next_order==2 &&
                cup_pica_sprite_submit_on_page(&sprite_frame,&last,&sprite_cache,&sprite_ticket) &&
                sprite_frame.next_order==3;
            ok=cup_pica_sprite_end(&sprite_frame) && ok;
        }
    }
    C3D_FrameEnd(0);
    if (bound) sprite_drained=cup_opening_offscreen_3ds_readback(off,raw);
    if (sprite_drained) sprite_completed_frame=1;
    CupOpeningRasterSurface surface={unpacked,400,240,1600,sizeof unpacked};
    if (ok) sprite_stage="sprite_readback";
    ok=ok && sprite_drained && cup_opening_unpack_tilted_gx((const uint8_t *)raw,CUP_OPENING_RT_BYTES,&surface);
    if (ok) {
        sprite_stage="sprite_pixels";
        /* Stay away from rasterization edge conventions while distinguishing
         * a textured quad from a clear, untextured, or fullscreen draw. */
        for (unsigned y=70;y<170 && ok;++y)
            for (unsigned x=115;x<145 && ok;++x) {
                const uint8_t *p=unpacked+y*surface.stride+x*4u;
                ok=p[0]==255 && p[1]==128 && p[2]==64 && p[3]==255;
                if (!ok) { sprite_x=x; sprite_y=y; for (unsigned i=0;i<4;++i) sprite_seen[i]=p[i]; }
            }
        /* RGB blended on an opaque destination: (127.5,128,32).
         * Allow two codes for GPU alpha quantization and rounding. Check
         * both a middle-only region and the fully transparent center. */
        sprite_stage="sprite_alpha_order";
        for (unsigned y=100;y<140 && ok;++y)
            for (unsigned x=160;x<240 && ok;++x) {
                const uint8_t *p=unpacked+y*surface.stride+x*4u;
                ok=p[0]>=126 && p[0]<=129 && p[1]>=126 && p[1]<=130 &&
                    p[2]>=30 && p[2]<=34 && p[3]==255;
                if (!ok) { sprite_x=x; sprite_y=y; for (unsigned i=0;i<4;++i) sprite_seen[i]=p[i]; }
            }
        sprite_alpha_order=(unsigned)ok;
        for (unsigned y=0;y<20 && ok;++y)
            for (unsigned x=0;x<20 && ok;++x) {
                const uint8_t *p=unpacked+y*surface.stride+x*4u;
                ok=!p[0] && !p[1] && !p[2] && p[3]==255;
                if (!ok) { sprite_x=x; sprite_y=y; for (unsigned i=0;i<4;++i) sprite_seen[i]=p[i]; }
            }
    }
    if (ok) ok=cup_pica_pages_seal(&sprite_cache,first_generation) &&
        probe_texture_residency(off,raw,renderer,&pipeline) &&
        probe_animation_timeline(off,raw,renderer,&pipeline) &&
        probe_fixed_motion(off,raw,renderer,&pipeline);
done:
    if (ok) sprite_stage="sprite_retire";
    /* Failure cleanup must never force retirement of live GPU resources. */
    if (sprite_cache.open) (void)cup_pica_pages_seal(&sprite_cache,first_generation);
    if (sprite_completed_frame>sprite_cache.done)
        (void)cup_pica_pages_ack(&sprite_cache,first_generation,sprite_completed_frame);
    ok=cup_pica_pages_close(&sprite_cache,first_generation) && ok;
    if (sprite_drained && !sprite_cache.owner) {
        shaderProgramFree(&sprite_program);
        DVLB_Free(dvlb);
    }
    C2D_Prepare();
    return ok;
}

static int calibrate_offscreen(void)
{
    C3D_RenderTarget *off=C3D_RenderTargetCreate(CUP_OPENING_RT_WIDTH,
        CUP_OPENING_RT_HEIGHT,GPU_RB_RGBA8,GPU_RB_DEPTH24_STENCIL8);
    u32 *buffer=linearMemAlign(CUP_OPENING_RT_BYTES,128);
    unsigned first=0,second=0;
    const int ok=off && buffer && probe_readback(off,buffer,0,&first) &&
        probe_readback(off,buffer,1,&second) && first==second;
    const int tilted=ok && first==27u && probe_tilted_source(off,buffer);
    const int clear_rgba=tilted && probe_direct_clear_rgba8(off,buffer);
    const int clear_d24s8=clear_rgba && probe_direct_clear_d24s8(off,buffer);
    const int indexed_sprite=clear_d24s8 && probe_indexed_sprite(off,buffer);
    if (off) C3D_RenderTargetDelete(off);
    if (buffer) linearFree(buffer);
    FILE *f=fopen("sdmc:/sdk-offscreen-readback.txt","wb");
    if (!f) return 0;
    const int wrote=fprintf(f,"SDK_OFFSCREEN_READBACK_%s flip=%u rgba_offsets=%u,%u,%u,%u tilted=%u clear_rgba=%u clear_d24s8=%u indexed_sprite=%u alpha_order=%u residency_frames=%u residency_blocks=%u residency_hits=%u peak_bytes=%u animation_frames=%u animation_changes=%u motion_frames=%u motion_steps=%u motion_dropped=%u motion_contacts=%u\n",
        indexed_sprite?"PASS":"FAIL",first>>8,first&3,(first>>2)&3,(first>>4)&3,(first>>6)&3,(unsigned)tilted,
        (unsigned)clear_rgba,(unsigned)clear_d24s8,(unsigned)indexed_sprite,sprite_alpha_order,sprite_residency_frames,
        sprite_residency_blocks,sprite_residency_hits,sprite_peak_bytes,animation_frames,animation_changes,
        motion_frames,motion_steps,motion_dropped,motion_contacts);
    if (!indexed_sprite) fprintf(f,"SDK_INDEXED_SPRITE_FAILURE stage=%s pixel=%u,%u rgba=%u,%u,%u,%u\n",
        sprite_stage,sprite_x,sprite_y,sprite_seen[0],sprite_seen[1],sprite_seen[2],sprite_seen[3]);
    return fclose(f)==0 && wrote>=0 && ok && tilted && clear_rgba && indexed_sprite;
}

static unsigned startup_active;

int cup_original_startup_open(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        !cup_u_first_awake_request_frame_rate(60)) return 0;
    first_generation=cup_rt_generation();
    gfxInitDefault();
    consoleInit(GFX_BOTTOM,NULL);
    if (!C3D_Init(C3D_DEFAULT_CMDBUF_SIZE)) { gfxExit(); return 0; }
    if (!C2D_Init(C2D_DEFAULT_MAX_OBJECTS)) {
        C3D_Fini(); gfxExit(); return 0;
    }
    C2D_Prepare();
    target=C2D_CreateScreenTarget(GFX_TOP,GFX_LEFT);
    if (!target || !calibrate_offscreen()) { C2D_Fini(); C3D_Fini(); gfxExit(); return 0; }
    startup_active=1;
    puts("SDK platform loop integration test");
    return 1;
}

int cup_original_startup_tick(const Cup3dsHidSample *sample) {
    if (!sample || sample->frame!=frames+1 || loads!=frames ||
        sample->generation!=cup_rt_generation()) return CUP_STARTUP_FRAME_ERROR;
    ++frames;
    if (frames>12) {
        if (sample->generation==first_generation) return CUP_STARTUP_FRAME_ERROR;
        changed=1;
    }
    if (sample->down&KEY_START) return CUP_STARTUP_FRAME_EXIT;
    if (!C3D_FrameBegin(C3D_FRAME_SYNCDRAW)) return CUP_STARTUP_FRAME_ERROR;
    C2D_TargetClear(target,C2D_Color32(18,25,38,255));
    C2D_SceneBegin(target);
    int a=C2D_DrawRectSolid(30,40,0.5f,80,65,C2D_Color32(255,0,255,255));
    int b=C2D_DrawRectSolid(170+(float)(frames%50),120,0.5f,70,50,
                            C2D_Color32(0,255,0,255));
    C3D_FrameEnd(0);
    return a&&b ? CUP_STARTUP_FRAME_CONTINUE : CUP_STARTUP_FRAME_ERROR;
}

int cup_original_loader_step(void) {
    if (loads+1!=frames) return 0;
    ++loads;
    if (loads==12 && (!cup_rt_bind_arena(arena,sizeof arena) ||
                      !cup_u_first_awake_request_frame_rate(60))) return 0;
    if (loads>=24 && changed && !proof) {
        FILE *f=fopen("sdmc:/sdk-platform-pass.txt","wb");
        if (f) {
            int wrote=fputs("SDK_PLATFORM_LOOP_PASS\n",f);
            if (fclose(f)==0 && wrote>=0) {
                proof=1; puts("PASS: HID, loader, generation, GPU");
            }
        }
    }
    return 1;
}

int cup_original_startup_close(void) {
    if (startup_active) {
        startup_active=0;
        C2D_Fini(); C3D_Fini(); gfxExit();
    }
    return 1;
}
"""

def build(output):
    sdk=Path(os.environ.get("DEVKITPRO","/opt/devkitpro"))
    cc=sdk/"devkitARM/bin/arm-none-eabi-gcc"
    nm=sdk/"devkitARM/bin/arm-none-eabi-nm"
    ctru=sdk/"libctru"
    portlibs=sdk/"portlibs/3ds"
    conv=sdk/"tools/bin/3dsxtool"
    arch=(*core.FLAGS,"-mtp=soft")
    output.mkdir(parents=True,exist_ok=True)
    env={**os.environ,"DEVKITPRO":str(sdk),"DEVKITARM":str(sdk/"devkitARM")}
    with tempfile.TemporaryDirectory() as d:
        tmp=Path(d)
        runtime=tmp/"runtime.o"
        counts=core.build((str(cc),"-mtp=soft","-mword-relocations"),(str(nm),),runtime)
        print("Portable core units/private/system:",counts,flush=True)
        units=startup.compile_sdk_units(cc,arch,ctru,portlibs,tmp,env,diagnostic=True,test_entry=True)
        print("SDK production platform sources compiled (objects only; original game not linked)")
        binary=tmp/"sprite.shbin"
        subprocess.run([sdk/"tools/bin/picasso","-o",binary,
                        core.NATIVE/"cuphead_pica_sprite_passthrough.v.pica"],check=True,env=env)
        (tmp/"fixture_sprite_shbin.inc").write_text(
            "_Alignas(4) static unsigned char fixture_sprite_shbin[]={"
            +",".join(map(str,binary.read_bytes()))+"};\n",encoding="ascii")
        fixture=tmp/"fixture.c"
        fixture.write_text(FIXTURE,encoding="utf-8")
        obj=tmp/"fixture.o"
        subprocess.run([cc,*arch,"-std=gnu11","-O2","-Wall","-Wextra","-Werror",
                        "-D__3DS__","-mword-relocations","-ffunction-sections","-fdata-sections",
                        "-I"+str(core.NATIVE),"-I"+str(startup.PLATFORM),
                        "-isystem",ctru/"include","-isystem",portlibs/"include",
                        "-c",fixture,"-o",obj],check=True,env=env)
        elf=tmp/"sdk-platform-test.elf"
        image=output/"sdk-platform-test.3dsx"
        subprocess.run([cc,*arch,"-specs=3dsx.specs","-Wl,--gc-sections",
                        *units,runtime,obj,"-L"+str(portlibs/"lib"),"-L"+str(ctru/"lib"),
                        "-Wl,--start-group","-lcitro2d","-lcitro3d","-lctru","-lm",
                        "-Wl,--end-group","-o",elf],check=True,env=env)
        subprocess.run([conv,elf,image],check=True,env=env)
        with image.open("rb") as f:
            if f.read(4)!=b"3DSX": raise ValueError("invalid SDK integration test image")
        print(f"SDK integration test 3DSX: {image.stat().st_size} bytes")

if __name__=="__main__":
    build(Path(sys.argv[1]))
