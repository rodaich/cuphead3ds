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
