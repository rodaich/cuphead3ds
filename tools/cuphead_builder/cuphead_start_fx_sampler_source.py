"""Retain authentic Unity 2017 GLTextureSettings from the ordered FX bank."""
import math
import re
import struct


def settings(tree):
    row=tree.get("m_TextureSettings")
    if not isinstance(row,dict):
        return None
    mode,aniso,u,v,w,color=(row.get("m_FilterMode"),row.get("m_Aniso"),
                          row.get("m_WrapU"),row.get("m_WrapV"),row.get("m_WrapW"),
                          tree.get("m_ColorSpace"))
    bias=row.get("m_MipBias")
    if not (all(type(n) is int for n in (mode,aniso,u,v,w,color)) and mode in range(3) and
            aniso in range(17) and all(n in range(4) for n in (u,v,w)) and color in (0,1) and
            type(bias) in (int,float) and math.isfinite(bias) and abs(bias)<=3.4028234663852886e38):
        return None
    word=struct.unpack("<I",struct.pack("<f",bias))[0]
    return dict(filter=mode, aniso=aniso, wrap_u=u, wrap_v=v, wrap_w=w,color_space=color,
                mip_bias_bits=word)


def emit_sampler_catalog(catalog):
    rows=[r.get("sampler") for r in catalog["rows"]]
    if not rows or len(rows)>4096 or not all(rows) or not re.fullmatch("[a-f0-9]{64}",catalog["bundle_sha256"]):
        raise ValueError("start_fx_sampler_unverified")
    text=['#include "cuphead_start_fx_sampler.h"', 'static const CupStartFxSamplerRow sampler_rows[]={']
    for row in rows:
        values=tuple(row[k] for k in ("mip_bias_bits","filter","aniso","wrap_u","wrap_v","wrap_w","color_space"))
        word,mode,aniso,u,v,w,color=values
        if not (all(type(n) is int for n in values) and 0<=word<=0xffffffff and
                word&0x7f800000!=0x7f800000 and mode in range(3) and aniso in range(17) and
                all(n in range(4) for n in (u,v,w)) and color in (0,1)):
            raise ValueError("start_fx_sampler_unverified")
        text.append("    {"+",".join(f"{n}u" for n in values)+"},")
    text.extend(["};",f'const CupStartFxSamplerCatalog cup_original_screen_fx_samplers='
                 f'{{"{catalog["bundle_sha256"]}",sampler_rows,{len(rows)}u}};'])
    return "\n".join(text)+"\n"


def verify_sampler_arm11(plan, catalog, compiler=None):
    """Bind ordered wrappers to the serialized sampler rows on ARM11.

    Uses the real cache/payload identity services, not the archive decoder or a
    draw. Fixture I/O supplies only the expected length and refuses reads.
    """
    import sys
    from .cuphead_player_template_native import run_private_arm11
    from .cuphead_start_fx_payload import emit_payload_catalog

    samples = emit_sampler_catalog(catalog)
    expected = []
    for row in catalog["rows"]:
        s = row["sampler"]
        expected.append("{"+",".join(str(s[k])+"u" for k in
                        ("mip_bias_bits","filter","aniso","wrap_u","wrap_v","wrap_w","color_space"))+"}")
    source = (plan + emit_payload_catalog(catalog) + samples +
              "static const uint32_t expected[][7]={\n"+",\n".join(expected)+"\n};\n" + r"""
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
static _Alignas(8) unsigned char arena[262144];
static unsigned char *wrappers[CUP_START_FX_ORDER_MAX];
static CupStartFxPayload bank;
static CupStartFxTextureCache cache;
static unsigned reads;
static int size(void *ctx,uint32_t *out) {
    if (ctx!=&bank || !bank.busy) return 0;
    *out=cup_original_screen_fx_payloads.bytes;
    return 1;
}
static int refuse_read(void *ctx,uint32_t off,void *data,uint32_t n) {
    (void)ctx; (void)off; (void)data; (void)n;
    ++reads;
    return 0;
}
int main(void) {
    const CupStartFxTexturePlan *plan=&cup_original_screen_fx_textures;
    const CupStartFxPayloadIO io={&bank,size,refuse_read};
    CupStartFxTextureInput in={0};
    CupStartFxSamplerRow result={0};
    if (plan->count!=sizeof expected/sizeof expected[0] ||
        !cup_rt_bind_arena(arena,sizeof arena)) return 1;
    uint32_t g=cup_rt_generation();
    if (!cup_start_fx_payload_bind(&bank,g,plan,&cup_original_screen_fx_payloads,
                                    &io,wrappers,CUP_START_FX_ORDER_MAX,&in) ||
        !cup_start_fx_bind(&cache,g,plan,&in)) return 2;
    static const uint16_t name[]={'s','c','r','e','e','n','_','f','x'};
    unsigned char *key=cup_rt_intern_string(name,9u),*array=0;
    unsigned char *foreign=cup_rt_new(CUP_START_FX_TEXTURE,4u);
    if (!key || !foreign || cup_start_fx_read_sampler(&bank,foreign,&result) ||
        !cup_start_fx_load_retained(&cache,key,&array) || !array ||
        cup_start_fx_read_sampler(&bank,foreign,&result)) return 3;
    for (uint32_t i=0;i<plan->count;++i) {
        const unsigned char *p=cup_rt_array_reference_slot(array,CUP_START_FX_TEXTURES,i);
        if (!p) return 4;
        uintptr_t value=(uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
        if (!value || wrappers[i]!=(unsigned char *)value ||
            !cup_start_fx_read_sampler(&bank,(unsigned char *)value,&result)) return 5;
        const uint32_t *row=expected[i];
        if (result.mip_bias_bits!=row[0] || result.filter!=row[1] ||
            result.aniso!=row[2] || result.wrap_u!=row[3] || result.wrap_v!=row[4] ||
            result.wrap_w!=row[5] || result.color_space!=row[6]) return 6;
    }
    if (reads || !cup_rt_bind_arena(arena,sizeof arena) ||
        cup_start_fx_read_sampler(&bank,wrappers[0],&result)) return 7;
    return 0;
}
""")
    arch = "-march=armv6k" if compiler else "-mcpu=mpcore"
    compiler = compiler or (sys.executable,"-m","ziglang","cc","-target","arm-freestanding-eabihf")
    run_private_arm11(source, compiler, architecture=arch, extra_sources=(
        "cuphead_start_fx_sampler.c","cuphead_start_fx_payload.c",
        "cuphead_start_fx_cache.c","cuphead_sha256.c","cuphead_managed_string.c"))
