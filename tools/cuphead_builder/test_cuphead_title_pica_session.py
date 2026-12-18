import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from tools.cuphead_builder.cuphead_pica_page_archive import c_catalog,write_archive
from tools.cuphead_builder.cuphead_pica_texture import pack_rgba8


class TitlePicaSessionTests(unittest.TestCase):
    def test_live_title_renderer_reads_a_verified_page_and_retires_after_fence(self):
        cc=shutil.which("cc") or shutil.which("clang")
        if not cc or os.name=="nt":
            self.skipTest("requires C11 host toolchain")
        with TemporaryDirectory() as temp:
            root=Path(temp)
            archive,src,exe=(root/x for x in ("title.bin","test.c","test"))
            catalog=c_catalog(write_archive(archive,[((3,4,0,0),pack_rgba8(8,8,bytes([11])*256))]))
            src.write_text(r"""
#include "cuphead_title_pica_session.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_sprite_state.h"
#include <assert.h>

static const CupPicaArchiveRow pages[]=@C@;
static const CupStageSpritePageRoute routes[]={{{1,2,0},{1,3,0},{3,4,0},{0,0,0}}};
static const CupPicaPageGeometryRow geometry[]={{{3,4,0,0},{8,8},{0,0,8,8},{0,0,8,8},1,{1,1,1,1}}};
static const CupRenderObjectKey material_key={1,4,0};
static const CupSpriteAuthoredLinks original={{1,2,0},{1,3,0},&material_key,1};
static _Alignas(8) unsigned char arena[8192],scratch[256],slot;
static CupTitlePicaSession s;
static CupTitleSceneRequest title;
static CupBoundSpriteLinks links;
static unsigned on,fenced,uploaded,destroyed,approved,mutate;
static unsigned char *asset,*material,*persist_owner;

int cup_title_scene_request_is_active(const CupTitleSceneRequest *p)
{ return p==&title && on; }
static const unsigned char *resolve(void *p,uint32_t type,CupRenderObjectKey key)
{
    if (p || key.file!=1u || key.path_hi) return 0;
    if (type==CUP_U_SPRITE_ASSET && key.path_lo==3u) return asset;
    return type==CUP_U_MATERIAL_ASSET && key.path_lo==4u ? material : 0;
}
static int ordered(const CupSceneComponentRow *rows,uint32_t n,uint32_t *perm,void *p)
{ (void)rows;(void)n;(void)perm;(void)p; return 0; }
static bool witnessed(void *p,uint32_t generation,uint32_t revision,uint64_t frame,
    const CupStageSpritePageRoute *route,uint32_t page,const CupPicaSpriteDraw *draw)
{
    assert(!cup_title_pica_seal(&s) && !cup_title_pica_begin(&s,2u));
    ++approved;
    assert(revision==(frame==1u?1u:2u));
    if (mutate) assert(cup_u_scene_membership_mark_persistent(generation,persist_owner));
    return !p && generation==title.generation &&
           route==routes && !page && draw->order==4u;
}
static bool done(void *p,uint32_t g,uint64_t f)
{ return !p && g==title.generation && f<=fenced; }
static bool permit(void *p,void *h,CupPicaTextureUse u)
{ return !p && (u==CUP_PICA_BEFORE_CREATE ? !h : h==&slot); }
static void *create(void *p,uint16_t w,uint16_t h)
{ return !p && w==8u && h==8u ? &slot : 0; }
static bool upload(void *p,void *h,const void *data,size_t n)
{
    if (p || h!=&slot || n!=sizeof scratch || data!=scratch) return false;
    for (size_t i=0;i<n;++i) if (scratch[i]!=11u) return false;
    ++uploaded;
    return true;
}
static void destroy(void *p,void *h)
{ assert(!p && h==&slot); ++destroyed; }

int main(int argc,char **argv)
{
    const CupPicaTextureOps ops={permit,create,upload,destroy};
    assert(argc==2 && cup_rt_bind_arena(arena,sizeof arena));
    title.generation=cup_rt_generation();
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
    unsigned char *r=cup_rt_new(CUP_NATIVE_SPRITE_RENDERER,cup_u_sprite_renderer_payload_bytes());
    unsigned char *x=cup_rt_new(CUP_NATIVE_TRANSFORM,4u);
    material=cup_u_new_render_asset_identity(CUP_U_MATERIAL_ASSET,material_key);
    asset=cup_u_new_render_asset_identity(CUP_U_SPRITE_ASSET,original.sprite);
    assert(cup_u_register(go,go) && cup_u_register(r,go) && cup_u_register(x,go) &&
           cup_u_publish_transform_parent(x,0,CUP_NATIVE_TRANSFORM) &&
           cup_u_publish_gameobject_active_self(go,1) && asset && material);
    const CupSpriteRendererAppearance appearance={1,0,0,0,0,0,{0,0,0,0x3f800000}};
    assert(cup_u_publish_sprite_renderer_appearance(r,&appearance));
    const CupSceneMembershipComponent c[]={{x,x,0},{r,x,0}};
    persist_owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
    unsigned char *persist_tr=cup_rt_new(CUP_NATIVE_TRANSFORM,4u);
    assert(cup_u_register(persist_owner,persist_owner) && cup_u_register(persist_tr,persist_owner) &&
           cup_u_publish_transform_parent(persist_tr,0,CUP_NATIVE_TRANSFORM));
    const CupSceneMembershipComponent persist_row={persist_tr,persist_tr,0u};
    const CupSceneWorldRoot roots[]={{x,c,2},{persist_tr,&persist_row,1}};
    assert(cup_u_scene_membership_publish_world(title.generation,roots,2,ordered,0));
    assert(cup_u_bind_sprite_links(&links,r,original.renderer,&original,resolve,0));
    assert(!cup_title_pica_open(&s,&title,pages,1,routes,1,argv[1],scratch,256,256,done,0,&ops,0));
    on=1;
    assert(!cup_title_pica_open(&s,&title,pages,1,routes,1,argv[1],scratch,256,255,done,0,&ops,0));
    CupTitlePageCatalog source={0,1,1,pages,geometry,routes};
#define OPEN() cup_title_pica_open_catalog(&s,&title,&source,argv[1],scratch,256,256,done,0,&ops,0)
    assert(!OPEN() && !s.owner);
    source.build_index=1;
    CupPicaPageGeometryRow wrong=geometry[0];
    wrong.key.page=1;
    source.geometry=&wrong;
    assert(!OPEN() && !s.owner);
    source.geometry=geometry;
    CupStageSpritePageRoute bad=routes[0];
    bad.alpha=(CupRenderObjectKey){4,4,0};
    source.routes=&bad;
    assert(!OPEN() && !s.owner);
    source.routes=routes;
    assert(OPEN());
#undef OPEN
    CupPicaPageTicket t={.frame=99};
    assert(cup_title_pica_begin(&s,1u));
    assert(!cup_title_pica_geometry(&s,&t));
    assert(!cup_title_pica_get(&s,&links,r,asset,CUP_STAGE_SPRITE_ALPHA,0,&t) && !uploaded);
    const CupPicaSpriteVertex vertices[]={{{0,0,0,1},{0,0},{1,1,1,1}},
        {{1,0,0,1},{1,0},{1,1,1,1}},{{0,1,0,1},{0,1},{1,1,1,1}}};
    uint16_t indices[]={0,1,2};
    CupPicaSpriteDraw draw={&links,r,asset,material,0,4,vertices,indices,3,3};
#define DRAW(tf,fn) cup_title_pica_prepare_draw(&s,tf,0,&draw,fn,0,&t)
    assert(!DRAW(go,witnessed) && !DRAW(x,0) && !uploaded && !approved);
    indices[2]=3;
    assert(!DRAW(x,witnessed) && !uploaded && !approved);
    indices[2]=2;
    assert(cup_u_publish_gameobject_active_self(go,0));
    assert(!DRAW(x,witnessed) && !uploaded && !approved);
    assert(cup_u_publish_gameobject_active_self(go,1));
    draw.order=3;
    assert(!DRAW(x,witnessed) && !uploaded && approved==1u && t.frame==99u);
    draw.order=4;
    assert(DRAW(x,witnessed) && uploaded==1u && approved==2u && t.frame==1u);
    assert(cup_title_pica_get(&s,&links,r,asset,CUP_STAGE_SPRITE_COLOR,0,&t) && uploaded==1u);
    assert(cup_title_pica_geometry(&s,&t)==geometry);
    mutate=1;
    assert(!DRAW(x,witnessed) && approved==3u && t.frame==1u);
    mutate=0;
    assert(!DRAW(x,witnessed) && approved==3u);
    assert(cup_title_pica_seal(&s) && cup_title_pica_begin(&s,2u));
    assert(!cup_title_pica_geometry(&s,&t));
    assert(DRAW(x,witnessed) && uploaded==1u && approved==4u && t.frame==2u);
    assert(cup_u_scene_membership_remove(title.generation,x));
    assert(!DRAW(x,witnessed) && approved==4u);
    assert(cup_title_pica_borrow(&s,&t)==&slot);
    on=0;
    assert(!cup_title_pica_borrow(&s,&t) && cup_title_pica_seal(&s));
    assert(!cup_title_pica_ack(&s,1u) && !cup_title_pica_close(&s));
    fenced=2;
    assert(cup_title_pica_ack(&s,2u) && cup_title_pica_close(&s) && destroyed==1u);
    return 0;
}
""".replace("@C@",catalog),encoding="ascii")
            native=Path(__file__).with_name("native")
            platform=Path(__file__).with_name("platform")
            units=("object_arena","unity_objects","unity_sprite_links","unity_sprite_state","stage_sprite_pages",
                   "pica_page_archive","pica_page_residency","pica_tex_upload","sha256",
                   "scene_membership","pica_sprite_draw")
            subprocess.run([cc,"-no-pie","-std=c11","-Wall","-Wextra","-Werror","-I",str(native),"-I",
                            str(platform),str(src),*(str(native/f"cuphead_{u}.c") for u in units),
                            str(platform/"cuphead_title_pica_session.c"),"-o",str(exe)],check=True)
            subprocess.run([str(exe),str(archive)],check=True)
