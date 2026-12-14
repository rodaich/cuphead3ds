from hashlib import sha256
from pathlib import Path
from os import environ
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Obj
import unittest

from tools.cuphead_builder.cuphead_start_fx_order import emit_plan,key
from tools.cuphead_builder.cuphead_start_fx_payload import OpeningTextureFormat,emit_payload_catalog,encoded_chain,prepare_payload


class OpeningMipArchiveTests(unittest.TestCase):
    def setUp(self):
        d=TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root=Path(d.name).resolve(strict=True)
        route="tex_screen_fx"
        self.bundle=self.root/"Cuphead_Data"/"StreamingAssets"/"AssetBundles"/route
        self.bundle.parent.mkdir(parents=True)
        self.bundle.write_bytes(b"bounded test input")
        self.out=self.root/"private.bin"
        self.order=(("CAB-fixture",-2),("CAB-fixture",7))
        self.encoded=[b"B"*320,b"A"*320]
        self.source={"bundle_route":route,"bundle_sha":sha256(self.bundle.read_bytes()).hexdigest(),
                     "textures":[(*key(name,8,8,2),cab,pid)
                                 for name,(cab,pid) in reversed(list(zip("BA",self.order)))]}
        m=self.member=Obj(objects={})
        for (_,pid),raw in zip(self.order,self.encoded):
            companion=pid<0
            tree=dict(m_Width=8,m_Height=8,m_MipCount=2,m_TextureDimension=2,m_TextureFormat=4,
                      m_ImageCount=1,m_CompleteImageSize=320,
                      m_StreamData=dict(offset=91,size=320,path="CAB-fixture.resS") if companion
                      else dict(offset=0,size=0,path=""),image_data=b"" if companion else raw)
            obj=Obj(assets_file=m,path_id=pid,type=Obj(name="Texture2D"),platform=5,
                    version=Obj(major=2017),tree=tree,read=lambda t=tree:Obj(m_TextureFormat=t["m_TextureFormat"]),read_typetree=lambda *,check_read,t=tree:t if check_read else None)
            m.objects[pid]=obj

    def load(self,path,stamp,visit):
        self.assertEqual(path,self.bundle)
        self.assertEqual(stamp[2],len(self.bundle.read_bytes()))
        def companion(cab,name,off,n):
            self.assertEqual((cab,name,off,n),("CAB-fixture","CAB-fixture.resS",91,320))
            return self.encoded[0]
        return visit({"CAB-fixture":self.member},companion)

    def prepare(self,loader=None):
        return prepare_payload(self.root,self.source,self.order,self.out,loader=loader or self.load)

    def test_observed_order_including_original_mip_tails(self):
        catalog=self.prepare()
        self.assertEqual(self.out.read_bytes(),b"".join(self.encoded))
        self.assertEqual(catalog["bytes"],640)
        self.assertEqual(catalog["bundle_sha256"],self.source["bundle_sha"])
        self.assertEqual(catalog["rows"],[dict(offset=i*320,bytes=320,base_bytes=256,format=4,
                                              sha256=sha256(raw).hexdigest())
                                          for i,raw in enumerate(self.encoded)])
        with self.assertRaises(FileExistsError):
            self.prepare()
        self.assertEqual(self.out.read_bytes(),b"".join(self.encoded))

    def test_reject_authored_shape_or_exact_path_drift_without_partial_archive(self):
        second=self.member.objects[7]
        for field,wrong in (("m_MipCount",1),("m_Width",16),("m_CompleteImageSize",319),
                            ("m_TextureFormat",255)):
            old=second.tree[field]
            second.tree[field]=wrong
            with self.assertRaises(ValueError):
                self.prepare()
            self.assertFalse(self.out.exists())
            second.tree[field]=old
        second.assets_file=Obj()
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertFalse(self.out.exists())

    def test_reject_unobserved_texture_or_source_replacement(self):
        self.member.objects[123]=Obj(type=Obj(name="Texture2D"))
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertFalse(self.out.exists())
        del self.member.objects[123]
        def swapping(path,stamp,visit):
            self.load(path,stamp,visit)
            path.write_bytes(b"unrelated input")
        with self.assertRaises(ValueError):
            self.prepare(swapping)
        self.assertFalse(self.out.exists())
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertFalse(self.out.exists())

    def test_refuses_route_escape(self):
        self.source["bundle_route"]="../tex_screen_fx"
        with self.assertRaises(ValueError):
            self.prepare()
        self.assertFalse(self.out.exists())

    def test_encoded_alpha_and_small_mips_not_limited_by_pica_layout(self):
        obj=self.member.objects[7]
        pixels=bytes(range(11))
        tree=dict(obj.tree,m_Width=3,m_Height=3,m_TextureFormat=1,
                  m_CompleteImageSize=10,image_data=pixels[:10])
        result=encoded_chain(tree,obj,lambda *_: self.fail("unexpected companion"))
        self.assertEqual(result,(pixels[:10],1,9))
        tree["image_data"]=pixels
        with self.assertRaises(ValueError):
            encoded_chain(tree,obj,lambda *_: self.fail("unexpected companion"))

    def test_preserves_dxt5_crunch_container_and_all_level_offsets(self):
        from binascii import crc_hqx
        row=self.member.objects[7]
        data=bytearray(96)
        def write(at,n,v):
            data[at:at+n]=v.to_bytes(n,"big")
        def checksums():
            write(10,2,crc_hqx(data[78:],0xffff)^0xffff)
            write(4,2,crc_hqx(data[6:78],0xffff)^0xffff)
        data[:2]=b"Hx"
        for at,n,v in ((2,2,78),(6,4,96),(12,2,8),(14,2,8),(16,1,2),(17,1,1),(18,1,2),
                       (33,3,78),(36,3,3),(39,2,1),(65,2,3),(67,3,81),(70,4,84),(74,4,90)):
            write(at,n,v)
        data[78:]=bytes(range(18))
        checksums()
        row.tree.update(m_TextureFormat=29,m_CompleteImageSize=80,image_data=bytes(data))
        catalog=self.prepare()
        self.assertEqual(self.out.read_bytes()[320:],bytes(data))
        self.assertEqual(catalog["rows"][1]["base_bytes"],0)
        self.assertIn("0u,29u",emit_payload_catalog(catalog))
        self.out.unlink()
        bad=data.copy()
        bad[-1]^=1
        row.tree["image_data"]=bytes(bad)
        with self.assertRaisesRegex(ValueError,"start_fx_crunch_crc"):
            self.prepare()
        self.assertFalse(self.out.exists())
        write(74,4,83)
        checksums()
        row.tree["image_data"]=bytes(data)
        with self.assertRaisesRegex(ValueError,"start_fx_crunch_layout"):
            self.prepare()
        self.assertFalse(self.out.exists())

    def test_reports_only_unsupported_format_set_before_emitting_data(self):
        self.member.objects[7].tree["m_TextureFormat"]=30
        self.member.objects[-2].tree["m_TextureFormat"]=28
        with self.assertRaises(OpeningTextureFormat) as error:
            self.prepare()
        self.assertEqual(error.exception.formats,(28,30))
        self.assertFalse(self.out.exists())

    @unittest.skipUnless(environ.get("ARM11_CC"),"ARM11 compiler not configured")
    def test_verified_payload_provider_through_ordered_cache_arm11(self):
        from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
        source=emit_plan(self.source,self.order)+emit_payload_catalog(self.prepare())+r"""
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"

static _Alignas(8) unsigned char arena[32768],scratch[320];
static unsigned char *wrappers[2];
static CupStartFxPayload bank;
static CupStartFxTextureCache cache;
static const CupStartFxTexturePlan *plan=&cup_original_screen_fx_textures;
static const CupStartFxPayloadCatalog *catalog=&cup_original_screen_fx_payloads;
static unsigned reject,corrupt,reads,rebind;
static int size(void *ctx,uint32_t *out) {
    if (ctx!=&bank || !bank.busy) return 0;
    *out=640u-reject;
    return 1;
}
static int read(void *ctx,uint32_t off,void *out,uint32_t n) {
    if (ctx!=&bank || !bank.busy || (off!=0u && off!=320u) || n!=320u) return 0;
    ++reads;
    unsigned char *v=out;
    for (uint32_t i=0;i<n;++i) v[i]=(unsigned char)(off?'A':'B');
    if (corrupt) v[n-1u]=0;
    if (rebind) return cup_rt_bind_arena(arena,sizeof arena);
    return 1;
}
static unsigned char *ref(const unsigned char *p) {
    return p ? (unsigned char *)(uintptr_t)((uint32_t)p[0]|(uint32_t)p[1]<<8|
        (uint32_t)p[2]<<16|(uint32_t)p[3]<<24) : 0;
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    const CupStartFxPayloadIO io={&bank,size,read};
    CupStartFxTextureInput in={0};
    if (cup_start_fx_payload_bind(&bank,g,plan,catalog,&io,wrappers,1u,&in) ||
        !cup_start_fx_payload_bind(&bank,g,plan,catalog,&io,wrappers,2u,&in)) return 2;
    static const uint16_t name[]={'s','c','r','e','e','n','_','f','x'};
    unsigned char *key=cup_rt_intern_string(name,9u),*arr=0,*a=0,*b=0;
    const CupStartFxTextureId clone=plan->order[0];
    reject=1u;
    if (!key || !cup_start_fx_bind(&cache,g,plan,&in) ||
        cup_start_fx_load_retained(&cache,key,&arr) || arr || bank.opened) return 3;
    reject=0u;
    if (!cup_start_fx_load_retained(&cache,key,&arr) || reads ||
        in.get(&bank,&clone,&a) || a) return 4;
    a=ref(cup_rt_array_reference_slot(arr,CUP_START_FX_TEXTURES,0));
    b=ref(cup_rt_array_reference_slot(arr,CUP_START_FX_TEXTURES,1));
    if (!a || !b || a==b || wrappers[0]!=a || wrappers[1]!=b) return 5;
    CupStartFxEncodedInfo info={0};
    unsigned char *impostor=cup_rt_new(CUP_START_FX_TEXTURE,4u);
    if (!impostor || cup_start_fx_payload_read(&bank,impostor,scratch,320u,&info) ||
        cup_start_fx_payload_read(&bank,a,scratch,319u,&info) || reads || info.width) return 6;
    corrupt=1u;
    if (cup_start_fx_payload_read(&bank,a,scratch,320u,&info) || info.width || reads!=1u) return 7;
    corrupt=0u;
    if (!cup_start_fx_payload_read(&bank,a,scratch,320u,&info) || scratch[319]!='B' ||
        info.width!=8u || info.height!=8u || info.mips!=2u || info.format!=4u ||
        info.bytes!=320u || info.base_bytes!=256u) return 8;
    if (!cup_start_fx_payload_read(&bank,b,scratch,320u,&info) || scratch[0]!='A') return 9;
    rebind=1u;
    if (cup_start_fx_payload_read(&bank,b,scratch,320u,&info) ||
        in.get(&bank,plan->order,&a) || cup_start_fx_get_cached(&cache,key,&arr)) return 10;
    return 0;
}
"""
        run_private_arm11(source,environ["ARM11_CC"],extra_sources=("cuphead_start_fx_payload.c",
                              "cuphead_start_fx_cache.c","cuphead_sha256.c","cuphead_managed_string.c"))

    @unittest.skipUnless(environ.get("ARM11_CC"),"ARM11 compiler not configured")
    def test_ordered_payload_sampler_binding_arm11(self):
        from tools.cuphead_builder.cuphead_start_fx_sampler_source import verify_sampler_arm11
        for i, (_,pid) in enumerate(self.order):
            self.member.objects[pid].tree.update(
                m_ColorSpace=i,
                m_TextureSettings=dict(m_FilterMode=2-i,m_Aniso=1,m_WrapU=3-i,
                                       m_WrapV=i,m_WrapW=0,m_MipBias=-0.0 if i else 0.5))
        verify_sampler_arm11(emit_plan(self.source,self.order),self.prepare(),environ["ARM11_CC"])
