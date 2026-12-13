"""Exercise the real on-disk FX upload path with a controlled GPU backend."""
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from tools.cuphead_builder.cuphead_pica_page_archive import write_archive
from tools.cuphead_builder.cuphead_pica_texture import pack_rgba8
from tools.cuphead_builder.cuphead_start_fx_order import emit_plan,key
from tools.cuphead_builder.cuphead_start_fx_pica import FX_NAMESPACE,emit_catalog


class PicaSessionTest(unittest.TestCase):
    def test_disk_bytes_reach_the_device_gate_and_wait_for_real_fence(self):
        cc=shutil.which("cc") or shutil.which("clang")
        if not cc or os.name=="nt":
            self.skipTest("requires host C toolchain")
        domain="b"*64
        ids=(("CAB-test",1),("CAB-test",2))
        source={"bundle_sha":domain,"textures":[(*key(n,8,8,1),*a) for n,a in zip(("a","b"),ids)]}
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            good,bad,c,out=(root/name for name in ("good.rgba","bad.rgba","test.c","test"))
            rows=write_archive(good,[((FX_NAMESPACE,i,0,0),pack_rgba8(8,8,bytes([i])*256)) for i in (1,2)])
            damaged=bytearray(good.read_bytes())
            damaged[256]^=1
            bad.write_bytes(damaged)
            c.write_text(emit_plan(source,ids)+emit_catalog(domain,rows)+r"""
#include "cuphead_start_fx_pica_session.h"
#include "cuphead_object_arena.h"
#include <assert.h>

static _Alignas(8) unsigned char arena[8192],scratch[256],slot;
static CupStartFxPicaSession session,corrupt;
static CupStartFxPayload payload;
static unsigned char *wrappers[2];
static uint32_t uploads,retired,fenced;
static const CupStartFxPayloadRow payload_rows[]={{0,64,64,12,{0}},{64,64,64,12,{0}}};
static const CupStartFxPayloadCatalog cpu={@HASH@,payload_rows,2u,128u};

static int fake_size(void *ctx,uint32_t *out)
{ (void)ctx; *out=128u; return 1; }
static int not_read(void *ctx,uint32_t off,void *bytes,uint32_t n)
{ (void)ctx;(void)off;(void)bytes;(void)n;return 0; }
static bool permit(void *ctx,void *h,CupPicaTextureUse use)
{ return ctx==&slot && ((use==CUP_PICA_BEFORE_CREATE && !h) || (use!=CUP_PICA_BEFORE_CREATE && h==&slot)); }
static void *create(void *ctx,uint16_t width,uint16_t height)
{ return ctx==&slot && width==8u && height==8u ? &slot : 0; }
static bool transfer(void *ctx,void *h,const void *pixels,size_t n)
{
    const unsigned char *p=pixels;
    if (ctx!=&slot || h!=&slot || !p || n!=256u) return false;
    for (size_t i=0;i<n;++i) if (p[i]!=uploads+1u) return false;
    ++uploads;
    return true;
}
static void retire(void *ctx,void *h)
{ assert(ctx==&slot && h==&slot);++retired; }
static bool fence(void *ctx,uint32_t generation,uint64_t frame)
{ return ctx==&fenced && generation==1u && frame<=fenced; }

int main(int argc,char **argv)
{
    assert(argc==3 && cup_rt_bind_arena(arena,sizeof arena));
    const uint32_t g=cup_rt_generation();
    const CupStartFxPayloadIO io={0,fake_size,not_read};
    CupStartFxTextureInput in={0};
    assert(cup_start_fx_payload_bind(&payload,g,&cup_original_screen_fx_textures,&cpu,&io,wrappers,2u,&in));
    assert(in.open(in.context,cpu.bundle_sha256));
    for (unsigned i=0;i<2u;++i) {
        unsigned char *wrapper=0;
        assert(in.get(in.context,cup_original_screen_fx_textures.order+i,&wrapper));
        assert(wrapper && wrapper==wrappers[i]);
    }
    const CupPicaTextureOps ops={permit,create,transfer,retire};
    const CupStartFxPicaCatalog *plan=&cup_original_screen_fx_pica;
    assert(!cup_start_fx_pica_session_open(&session,g,&payload,plan,argv[1],scratch,256u,255u,fence,&fenced,&ops,&slot));
    assert(cup_start_fx_pica_session_open(&session,g,&payload,plan,argv[1],scratch,256u,256u,fence,&fenced,&ops,&slot));
    CupPicaPageTicket a={0},b={0};
    assert(!cup_start_fx_pica_session_select(&session,wrappers[0],&a));
    assert(cup_start_fx_pica_session_begin(&session,1u));
    assert(cup_start_fx_pica_session_select(&session,wrappers[0],&a) && uploads==1u);
    assert(cup_start_fx_pica_session_borrow(&session,&a)==&slot);
    assert(cup_start_fx_pica_session_select(&session,wrappers[0],&a) && uploads==1u);
    assert(cup_start_fx_pica_session_seal(&session) && !cup_start_fx_pica_session_close(&session));
    assert(cup_start_fx_pica_session_begin(&session,2u) && !cup_start_fx_pica_session_borrow(&session,&a));
    assert(!cup_start_fx_pica_session_select(&session,wrappers[1],&b) && !retired && uploads==1u);
    assert(!cup_start_fx_pica_session_ack(&session,1u));
    fenced=1u;
    assert(cup_start_fx_pica_session_ack(&session,1u));
    assert(cup_start_fx_pica_session_select(&session,wrappers[1],&b) && retired==1u && uploads==2u);
    assert(cup_start_fx_pica_session_borrow(&session,&b)==&slot && cup_start_fx_pica_session_seal(&session));
    fenced=2u;
    assert(cup_start_fx_pica_session_ack(&session,2u) && cup_start_fx_pica_session_close(&session) && retired==2u);
    assert(cup_start_fx_pica_session_open(&corrupt,g,&payload,plan,argv[2],scratch,256u,256u,fence,&fenced,&ops,&slot));
    assert(cup_start_fx_pica_session_begin(&corrupt,1u));
    assert(!cup_start_fx_pica_session_select(&corrupt,wrappers[1],&b) && uploads==2u);
    assert(cup_start_fx_pica_session_seal(&corrupt) && cup_start_fx_pica_session_ack(&corrupt,1u) &&
           cup_start_fx_pica_session_close(&corrupt));
    return 0;
}
""".replace("@HASH@",'"'+domain+'"'),encoding="ascii")
            repo=Path(__file__).parent
            native,platform=repo/"native",repo/"platform"
            modules=("cuphead_object_arena","cuphead_start_fx_payload","cuphead_start_fx_pica",
                     "cuphead_pica_page_archive","cuphead_pica_page_residency","cuphead_pica_tex_upload","cuphead_sha256")
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-I",str(native),"-I",str(platform),
                            str(c),*(str(native/(n+".c")) for n in modules),
                            str(platform/"cuphead_start_fx_pica_session.c"),"-o",str(out)],check=True)
            subprocess.run([str(out),str(good),str(bad)],check=True)
