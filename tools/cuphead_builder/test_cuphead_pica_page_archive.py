"""Exercise real file bytes through the native PICA cache, without a GPU."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

try:
    from .cuphead_pica_page_archive import PageArchiveError, c_catalog, write_archive
    from .cuphead_pica_texture import pack_rgba8
except ImportError:
    from cuphead_pica_page_archive import PageArchiveError, c_catalog, write_archive
    from cuphead_pica_texture import pack_rgba8

NATIVE=Path(__file__).resolve().parent/"native"


class PicaPageArchiveTests(unittest.TestCase):
    def test_builder_rejects_duplicates_and_does_not_overwrite_existing_file(self):
        a=pack_rgba8(8,8,bytes(256))
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"pages.rgba"
            with self.assertRaisesRegex(PageArchiveError,"invalid_private_pica_archive_order"):
                write_archive(p,[((1,2,0,0),a),((1,2,0,0),a)])
            self.assertFalse(p.exists())
            p.write_bytes(b"untouched")
            with self.assertRaises(FileExistsError):
                write_archive(p,[((1,2,0,0),a)])
            self.assertEqual(p.read_bytes(),b"untouched")

    def test_private_tiled_bytes_round_trip_via_native_archive_and_residency(self):
        cc=shutil.which("cc") or shutil.which("clang")
        if not cc or os.name=="nt":
            self.skipTest("host C compiler unavailable")
        a=pack_rgba8(8,8,bytes(range(256)))
        b=pack_rgba8(16,8,bytes(range(256))[::-1]*2)
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp); correct=d/"pages.rgba"; corrupt=d/"corrupt.rgba"; truncated=d/"truncated.rgba"
            catalog=write_archive(correct,[((1,2,3,0),a),((1,2,3,1),b)])
            raw=correct.read_bytes()
            self.assertEqual(raw,a.payload+b.payload)
            corrupt.write_bytes(raw[:256]+bytes((raw[256]^1,))+raw[257:])
            truncated.write_bytes(raw[:-1])
            c=d/"test.c"; exe=d/"test.exe"
            c.write_text(r"""
#include "cuphead_pica_page_archive.h"
#include "cuphead_stage_sprite_pages.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_sprite_state.h"
#include "cuphead_object_arena.h"
#include <assert.h>
#include <stdlib.h>
#include <string.h>

static const CupPicaArchiveRow rows[] = @rows@;
static const unsigned char want_a[] = @a@;
static const unsigned char want_b[] = @b@;
static unsigned uploads,destroyed;
static _Alignas(8) unsigned char arena[1024];
static unsigned char *bound_sprite;
static const CupRenderObjectKey sprite_source={7,101,99};
static const CupRenderObjectKey renderer_source={3,201,55};
static const unsigned char *link_asset(void *ctx,uint32_t type,CupRenderObjectKey key)
{
    (void)ctx;
    return type==CUP_U_SPRITE_ASSET && key.file==sprite_source.file &&
        key.path_lo==sprite_source.path_lo && key.path_hi==sprite_source.path_hi ? bound_sprite : NULL;
}

static bool fence(void *ctx,uint32_t g,uint64_t frame)
{ return ctx==&uploads && g && frame && uploads==2; }
static bool permit(void *ctx,void *handle,CupPicaTextureUse why)
{ return ctx==&uploads && ((why==CUP_PICA_BEFORE_CREATE)==(handle==NULL)); }
static void *create(void *ctx,uint16_t w,uint16_t h)
{
    if (ctx!=&uploads || (w!=8 && w!=16) || h!=8) return NULL;
    return malloc((size_t)w*h*4);
}
static bool upload(void *ctx,void *h,const void *data,size_t n)
{
    if (ctx!=&uploads || !h || !data ||
        (n!=sizeof want_a && n!=sizeof want_b) ||
        memcmp(data,n==sizeof want_a ? want_a : want_b,n)) return false;
    ++uploads;
    return true;
}
static void destroy(void *ctx,void *h)
{
    assert(ctx==&uploads);
    ++destroyed;
    free(h);
}
int main(int argc,char **argv)
{
    assert(argc==4);
    unsigned char scratch[512];
    CupPicaArchive archive={0};
    CupPicaPageCache cache={0};
    const CupPicaTextureOps gpu={permit,create,upload,destroy};
    const CupPicaPageOps *source=cup_pica_archive_ops();
    assert(!cup_pica_archive_open(&archive,1,argv[3],rows,2,scratch,sizeof scratch,fence,&uploads));
    assert(!cup_pica_archive_open(&archive,1,argv[1],rows,2,scratch,256,fence,&uploads));
    assert(cup_pica_archive_open(&archive,1,argv[1],rows,2,scratch,sizeof scratch,fence,&uploads));
    assert(cup_pica_pages_init(&cache,1,768,source,&archive,&gpu,&uploads));
    assert(cup_pica_pages_begin(&cache,1,1));
    assert(cup_rt_bind_arena(arena,sizeof arena) && cup_rt_generation()==1);
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *renderer=cup_rt_new(CUP_NATIVE_SPRITE_RENDERER,cup_u_sprite_renderer_payload_bytes());
    bound_sprite=cup_u_new_render_asset_identity(CUP_U_SPRITE_ASSET,sprite_source);
    assert(owner && renderer && bound_sprite && cup_u_register(owner,owner) && cup_u_register(renderer,owner));
    CupBoundSpriteLinks links={0};
    const CupSpriteAuthoredLinks authored={renderer_source,sprite_source,NULL,0};
    assert(cup_u_bind_sprite_links(&links,renderer,renderer_source,&authored,link_asset,NULL));
    CupStageSpritePageRoute route={renderer_source,sprite_source,{1,2,3},{0,0,0}};

    CupPicaPageTicket ticket={0};
    const CupPicaPageKey wrong={1,2,4,0};
    assert(!cup_pica_pages_acquire(&cache,1,wrong,&ticket) && !ticket.owner);

    assert(!cup_u_acquire_stage_sprite_page(&route,&links,renderer,bound_sprite,CUP_STAGE_SPRITE_ALPHA,0,&cache,&ticket));
    ++route.sprite.file;
    assert(!cup_u_acquire_stage_sprite_page(&route,&links,renderer,bound_sprite,CUP_STAGE_SPRITE_COLOR,0,&cache,&ticket));
    --route.sprite.file;
    --route.renderer.path_lo;
    assert(!cup_u_acquire_stage_sprite_page(&route,&links,renderer,bound_sprite,CUP_STAGE_SPRITE_COLOR,0,&cache,&ticket));
    ++route.renderer.path_lo;
    assert(!ticket.owner && !uploads);
    assert(cup_u_acquire_stage_sprite_page(&route,&links,renderer,bound_sprite,CUP_STAGE_SPRITE_COLOR,0,&cache,&ticket));
    assert(cup_pica_pages_ticket_slot(&cache,&ticket));
    assert(cup_u_acquire_stage_sprite_page(&route,&links,renderer,bound_sprite,CUP_STAGE_SPRITE_COLOR,1,&cache,&ticket));
    assert(cup_pica_pages_ticket_slot(&cache,&ticket) && uploads==2);
    assert(cup_pica_pages_seal(&cache,1) && cup_pica_pages_ack(&cache,1,1));
    assert(cup_pica_pages_close(&cache,1) && destroyed==2);
    assert(cup_pica_archive_close(&archive,1));
    assert(!cup_pica_archive_open(&archive,1,argv[1],rows,2,scratch,sizeof scratch,fence,&uploads));
    assert(cup_pica_archive_open(&archive,2,argv[2],rows,2,scratch,sizeof scratch,fence,&uploads));
    CupPicaPageData out={77,0,NULL,0};
    assert(!source->resolve(&archive,1,rows[0].key,&out) && out.width==77);
    assert(source->resolve(&archive,2,rows[0].key,&out) && out.width==8);
    assert(!source->resolve(&archive,2,rows[1].key,&out) && out.width==8);
    assert(cup_pica_archive_close(&archive,2));
    return 0;
}
""".replace("@rows@",c_catalog(catalog))
   .replace("@a@","{"+",".join(map(str,a.payload))+"}")
   .replace("@b@","{"+",".join(map(str,b.payload))+"}"),encoding="ascii")
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-fsanitize=undefined","-I",str(NATIVE),
                            str(c),*(str(NATIVE/n) for n in ("cuphead_pica_page_archive.c", "cuphead_sha256.c",
                              "cuphead_pica_page_residency.c","cuphead_pica_tex_upload.c",
                              "cuphead_stage_sprite_pages.c","cuphead_unity_sprite_links.c","cuphead_unity_sprite_state.c",
                              "cuphead_unity_objects.c","cuphead_object_arena.c")),
                            "-o",str(exe)],check=True)
            subprocess.run([str(exe),str(correct),str(corrupt),str(truncated)],check=True)
