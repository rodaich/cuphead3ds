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
#include "cuphead_unity_create.h"
#include "cuphead_unity_sprite_state.h"
#include <assert.h>

static const CupPicaArchiveRow pages[]=@C@;
static const CupStageSpritePageRoute routes[]={{{1,2,0},{1,3,0},{3,4,0},{0,0,0}}};
static const CupSpriteAuthoredLinks original={{1,2,0},{1,3,0},0,0};
static _Alignas(8) unsigned char arena[8192],scratch[256],slot;
static CupTitlePicaSession s;
static CupTitleSceneRequest title;
static CupBoundSpriteLinks links;
static unsigned on,fenced,uploaded,destroyed;
static unsigned char *asset;

int cup_title_scene_request_is_active(const CupTitleSceneRequest *p)
{ return p==&title && on; }
static const unsigned char *resolve(void *p,uint32_t type,CupRenderObjectKey key)
{ return !p && type==CUP_U_SPRITE_ASSET && key.file==1u && key.path_lo==3u && !key.path_hi?asset:0; }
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
    unsigned char *r=cup_rt_new(CUP_NATIVE_SPRITE_RENDERER,28u);
    asset=cup_u_new_render_asset_identity(CUP_U_SPRITE_ASSET,original.sprite);
    assert(cup_u_register(go,go) && cup_u_register(r,go) && asset);
    assert(cup_u_bind_sprite_links(&links,r,original.renderer,&original,resolve,0));
    assert(!cup_title_pica_open(&s,&title,pages,1,routes,1,argv[1],scratch,256,256,done,0,&ops,0));
    on=1;
    assert(!cup_title_pica_open(&s,&title,pages,1,routes,1,argv[1],scratch,256,255,done,0,&ops,0));
    assert(cup_title_pica_open(&s,&title,pages,1,routes,1,argv[1],scratch,256,256,done,0,&ops,0));
    CupPicaPageTicket t={0};
    assert(cup_title_pica_begin(&s,1u));
    assert(!cup_title_pica_get(&s,&links,r,asset,CUP_STAGE_SPRITE_ALPHA,0,&t) && !uploaded);
    assert(cup_title_pica_get(&s,&links,r,asset,CUP_STAGE_SPRITE_COLOR,0,&t) && uploaded==1u);
    assert(cup_title_pica_borrow(&s,&t)==&slot);
    on=0;
    assert(!cup_title_pica_borrow(&s,&t) && cup_title_pica_seal(&s));
    assert(!cup_title_pica_ack(&s,1u) && !cup_title_pica_close(&s));
    fenced=1;
    assert(cup_title_pica_ack(&s,1u) && cup_title_pica_close(&s) && destroyed==1u);
    return 0;
}
""".replace("@C@",catalog),encoding="ascii")
            native=Path(__file__).with_name("native")
            platform=Path(__file__).with_name("platform")
            units=("object_arena","unity_objects","unity_sprite_links","unity_sprite_state","stage_sprite_pages",
                   "pica_page_archive","pica_page_residency","pica_tex_upload","sha256")
            subprocess.run([cc,"-no-pie","-std=c11","-Wall","-Wextra","-Werror","-I",str(native),"-I",
                            str(platform),str(src),*(str(native/f"cuphead_{u}.c") for u in units),
                            str(platform/"cuphead_title_pica_session.c"),"-o",str(exe)],check=True)
            subprocess.run([str(exe),str(archive)],check=True)
