from hashlib import sha256
from os import environ
from pathlib import Path
from struct import pack as le
from tempfile import TemporaryDirectory
import importlib.util
import unittest

from tools.cuphead_builder.cuphead_start_fx_order import key
from tools.cuphead_builder.cuphead_start_fx_pica import (
    FX_NAMESPACE,OpeningPicaError,decode_frame,emit_catalog,pack,
)


def block(rgb565,alpha):
    # Choose exact color/alpha endpoint zero in all 16 texels.
    return le("<BB6sHHI",alpha,0,b"\0"*6,rgb565,0,0)


@unittest.skipUnless(importlib.util.find_spec("PIL"),"Pillow not installed")
class OpeningPicaTests(unittest.TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        root=Path(d.name)
        self.src=root/"source"
        self.dst=root/"tiled"
        a=block(0xf800,14)+block(0x07e0,48)+block(0x001f,129)+block(0xffff,247)
        b=block(0x07e0,64)*4
        self.src.write_bytes(a+b)
        self.source={"bundle_sha":"c"*64,"textures":[
            (*key("fruit",8,8,1),"CAB-original",-9),(*key("flower",8,8,1),"CAB-original",41)]}
        self.order=(("CAB-original",41),("CAB-original",-9))
        self.catalog=dict(schema=1,bundle_sha256="c"*64,bytes=128,rows=[
            dict(offset=i*64,bytes=64,base_bytes=64,format=12,sha256=sha256(raw).hexdigest())
            for i,raw in enumerate((a,b))])

    def test_full_quadrants_and_opening_order(self):
        rows=pack(self.src,self.source,self.order,self.catalog,self.dst)
        self.assertEqual([r.key for r in rows],[(FX_NAMESPACE,i,0,0) for i in (1,2)])
        # Morton traversal covers each BC3 quadrant of this 8x8 image
        # consecutively. Verify orientation, channel order and straight alpha.
        first=b"".join(bytes(t)*16 for t in ((14,0,0,255),(48,0,255,0),(129,255,0,0),(247,255,255,255)))
        self.assertEqual(self.dst.read_bytes(),first+bytes((64,0,255,0))*64)
        self.assertEqual(rows[0].digest,sha256(first).digest())
        self.assertIn("cup_original_screen_fx_pica=",emit_catalog("c"*64,rows))
        # BC3 is four-colour even when color0 < color1: index 3 remains
        # opaque/colored rather than becoming the BC1 transparent sentinel.
        raw=le("<BB6sHHI",219,0,b"\0"*6,0x0000,0xf800,0xffffffff)*4
        self.assertEqual(decode_frame(raw,8,8).getpixel((0,0)),(170,0,0,219))

    def test_rejects_tampered_second_page_before_publication(self):
        data=bytearray(self.src.read_bytes())
        data[-1]^=1
        self.src.write_bytes(data)
        with self.assertRaisesRegex(OpeningPicaError,"fx_pica_bc3_hash"):
            pack(self.src,self.source,self.order,self.catalog,self.dst)
        self.assertFalse(self.dst.exists())

    def test_no_implicit_padding_or_mip_discard(self):
        for width,mips,status in ((12,1,"shape_requires_paging"),(8,2,"mip_chain_requires_specialization")):
            self.source["textures"][0]=(*key("fruit",width,8,mips),"CAB-original",-9)
            with self.subTest(status=status),self.assertRaisesRegex(OpeningPicaError,status):
                pack(self.src,self.source,self.order,self.catalog,self.dst)
            self.assertFalse(self.dst.exists())

    @unittest.skipUnless(environ.get("ARM11_CC"),"ARM11 compiler not configured")
    def test_only_live_texture_bank_wrappers_resolve_original_ordinals_on_arm11(self):
        from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
        from tools.cuphead_builder.cuphead_start_fx_order import emit_plan
        from tools.cuphead_builder.cuphead_start_fx_payload import emit_payload_catalog

        rows=pack(self.src,self.source,self.order,self.catalog,self.dst)
        source=emit_plan(self.source,self.order)+emit_payload_catalog(self.catalog,bc3=True)
        source+=emit_catalog(self.source["bundle_sha"],rows)
        run_private_arm11(source+r"""
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
static _Alignas(8) unsigned char arena[4096];
static CupStartFxPayload payload;
static CupStartFxTextureCache cache;
static CupStartFxPicaBinding binding;
static unsigned char *wrappers[2];

static int size(void *context,uint32_t *out) {
    if (context!=&payload) return 0;
    *out=128u;
    return 1;
}
static int no_read(void *context,uint32_t offset,void *out,uint32_t n) {
    (void)context;(void)offset;(void)out;(void)n;
    return 0;
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    const CupStartFxPayloadIO io={&payload,size,no_read};
    CupStartFxTextureInput in={0};
    if (!cup_start_fx_payload_bind(&payload,g,&cup_original_screen_fx_textures,
            &cup_original_screen_fx_bc3,&io,wrappers,2u,&in) ||
        !cup_start_fx_bind(&cache,g,&cup_original_screen_fx_textures,&in)) return 2;
    const CupStartFxPicaCatalog *p=&cup_original_screen_fx_pica;
    CupStartFxPicaCatalog bad={p->bundle_sha256,p->rows,1u};
    if (cup_start_fx_pica_bind(&binding,g,&payload,&bad) ||
        !cup_start_fx_pica_bind(&binding,g,&payload,p)) return 3;
    static const uint16_t key[]={'s','c','r','e','e','n','_','f','x'};
    unsigned char *name=cup_rt_intern_string(key,9u),*arr=0;
    if (!name || !cup_start_fx_load_retained(&cache,name,&arr) || !arr) return 4;
    CupPicaPageKey selected={0};
    for (uint32_t i=0;i<2u;++i) {
        if (!cup_start_fx_pica_page_key(&binding,wrappers[i],&selected) ||
            selected.file!=CUP_START_FX_PAGE_NAMESPACE || selected.path_lo!=i+1u ||
            selected.path_hi || selected.page) return 5;
    }
    unsigned char *impostor=cup_rt_new(CUP_START_FX_TEXTURE,4u);
    if (!impostor || cup_start_fx_pica_page_key(&binding,impostor,&selected) || selected.path_lo!=2u ||
        !cup_rt_bind_arena(arena,sizeof arena) ||
        cup_start_fx_pica_page_key(&binding,wrappers[1],&selected) || selected.path_lo!=2u) return 6;
    return 0;
}
""",environ["ARM11_CC"],extra_sources=("cuphead_start_fx_payload.c","cuphead_start_fx_cache.c",
                            "cuphead_start_fx_pica.c","cuphead_sha256.c","cuphead_managed_string.c"))
