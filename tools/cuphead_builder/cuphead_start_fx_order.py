"""Join an authenticated, privately observed Unity order to original CAB identities."""
import json
from pathlib import Path
import re

from .cuphead_start_fx_source import data_directory,read_exact_texture_bundle,verified_route
from .cuphead_original_boot_scene import file_sha
from .cuphead_levels_private_data import exclusive_write

MAX_ROWS=4096
LIMIT=8*1024*1024
HEADER="cuphead-screen-fx-order-v1"
LABEL="start_fx_order_unverified"


def need(ok):
    if not ok:
        raise ValueError(LABEL)


def key(name,w,h,mips):
    need(type(name) is str and len(name)<=256 and all(type(n) is int for n in (w,h,mips))
         and 0<w<=32768 and 0<h<=32768 and 0<mips<=32)
    units=name.encode("utf-16-be","surrogatepass").hex()
    need(0<len(units)<=1024)
    return (units,w,h,mips)


def identities(serialized,unused_companion):
    result=[]
    for cab,file in serialized.items():
        for path_id,obj in file.objects.items():
            if obj.type.name!="Texture2D":
                continue
            need(type(cab) is str and 0<len(cab)<=256 and type(path_id) is int and path_id!=0)
            tex=obj.read()
            match=key(tex.m_Name,tex.m_Width,tex.m_Height,tex.m_MipCount)
            result.append((*match,cab,path_id))
            need(len(result)<=MAX_ROWS)
    return result


def parse_order(raw):
    need(type(raw) is bytes and 0<len(raw)<=LIMIT and raw.endswith(b"\n"))
    lines=raw.decode("ascii").splitlines()
    h=re.fullmatch(HEADER+r" ([1-9][0-9]{0,3})",lines[0]) if lines else None
    need(h is not None and lines[-1]=="end")
    count=int(h[1])
    need(count<=MAX_ROWS and len(lines)==count+2)
    rows=[]
    for i,line in enumerate(lines[1:-1]):
        m=re.fullmatch(r"T (0|[1-9][0-9]{0,3}) ([1-9][0-9]{0,4}) ([1-9][0-9]{0,4}) ([1-9][0-9]?) U([0-9a-f]{4,1024})",line)
        need(m is not None and len(m[5])%4==0 and int(m[1])==i)
        need(int(m[2])<=32768 and int(m[3])<=32768 and int(m[4])<=32)
        rows.append((m[5],int(m[2]),int(m[3]),int(m[4])))
    need(len(set(rows))==len(rows))
    return rows


def join_order(source,observed):
    need(type(source) is list and 0<len(source)<=MAX_ROWS and len(source)==len(observed))
    by_key={}
    seen=set()
    for r in source:
        need(type(r) in (list,tuple) and len(r)==6)
        match=tuple(r[:4])
        origin=tuple(r[4:])
        need(match not in by_key and origin not in seen and
             type(origin[0]) is str and 0<len(origin[0])<=256 and type(origin[1]) is int and origin[1]!=0)
        by_key[match]=origin
        seen.add(origin)
    need(len(set(observed))==len(observed) and set(observed)==set(by_key))
    return tuple(by_key[k] for k in observed)


def prepare(root,player,game,digest,*,bundle_root=None):
    bundles=(data_directory(player).resolve(strict=True)/"StreamingAssets"/"AssetBundles"
             if bundle_root is None else Path(bundle_root).absolute())
    path=bundles/verified_route(game)
    need(path.is_file() and path.resolve(strict=True)==path and not path.is_symlink() and
         0<path.stat().st_size<=512*1024**2)
    bundle_sha=file_sha(path)
    rows=read_exact_texture_bundle(player,game,identities,bundle_root=bundle_root)
    need(0<len(rows)<=MAX_ROWS and len({tuple(row[:4]) for row in rows})==len(rows))
    need(file_sha(path)==bundle_sha)
    private={"source_sha":digest,"bundle_sha":bundle_sha,"bundle_route":path.name,"textures":rows}
    exclusive_write(root/"screen-fx-source.private.json",json.dumps(private,separators=(",",":")).encode("ascii"))
    return len(rows)

def emit_plan(source,order):
    """Private TU consumed by the original runtime's ordered texture cache."""
    by_id={tuple(r[4:]):r for r in source["textures"]}
    digest=source["bundle_sha"]
    need(re.fullmatch("[0-9a-f]{64}",digest) is not None and
         0<len(order)<=MAX_ROWS and len(by_id)==len(order)==len(set(order)) and set(order)==set(by_id))
    lines=[]
    for cab,path in order:
        _,w,h,mips,_,_=by_id[cab,path]
        need(re.fullmatch(r"[A-Za-z0-9_.-]{1,256}",cab) is not None and
             type(path) is int and -(1<<63)<=path<(1<<63) and path!=0
             and all(type(n) is int for n in (w,h,mips)) and
             0<w<=32768 and 0<h<=32768 and 0<mips<=32)
        word=f"INT64_C({path})" if path>0 else f"(-INT64_C({-path-1})-1)"
        lines.append(f'{{"{cab}",{word},{w}u,{h}u,{mips}u}}')
    return (
        '#include "cuphead_start_fx_cache.h"\n'
        'static const CupStartFxTextureId observed_order[]={\n'+",\n".join(lines)+'\n};\n'
        'const CupStartFxTexturePlan cup_original_screen_fx_textures={'
        'observed_order,(uint32_t)(sizeof observed_order/sizeof *observed_order),'
        f'"{digest}"'+'};\n'
    )


def verify_cache_arm11(plan,compiler=None):
    import sys
    from .cuphead_player_template_native import run_private_arm11
    arch="-march=armv6k" if compiler else "-mcpu=mpcore"
    compiler=compiler or (sys.executable,"-m","ziglang","cc","-target","arm-freestanding-eabihf")
    run_private_arm11(plan+r"""
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"

static _Alignas(8) unsigned char arena[262144];
static CupStartFxTextureCache cache;
static unsigned char *key,*first;
static const CupStartFxTexturePlan *plan=&cup_original_screen_fx_textures;
static uint32_t visits,opened,mode;

static int fixture_open(void *ctx,const char *hash)
{
    if (ctx!=&cache || !cache.busy || hash!=plan->bundle_sha256) return 0;
    ++opened;
    visits=0;
    unsigned char *probe=0;
    return !cup_start_fx_get_cached(ctx,key,&probe) && !cup_start_fx_load_retained(ctx,key,&probe) && !probe;
}
static int fixture_get(void *ctx,const CupStartFxTextureId *r,unsigned char **out)
{
    if (ctx!=&cache || visits>=plan->count || r!=plan->order+visits || !r->path || mode==1u) return 0;
    uint32_t slot=visits++;
    if (mode==2u && slot) { *out=first; return 1; }
    unsigned char *v=cup_rt_new(CUP_START_FX_TEXTURE,4u);
    if (!v) return 0;
    for (uint32_t i=0;i<4u;++i) v[i]=(unsigned char)(slot>>(8u*i));
    if (!slot) first=v;
    *out=v;
    return 1;
}
static uint32_t number(const unsigned char *s)
{
    return (uint32_t)s[0]|(uint32_t)s[1]<<8|(uint32_t)s[2]<<16|(uint32_t)s[3]<<24;
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    uint32_t g=cup_rt_generation();
    static const uint16_t text[]={'s','c','r','e','e','n','_','f','x'}, other[]={'s'};
    key=cup_rt_intern_string(text,9u);
    unsigned char *wrong=cup_rt_intern_string(other,1u),*out=0,*saved=0;
    const CupStartFxTextureInput in={&cache,fixture_open,fixture_get};
    if (!key || !wrong || cup_start_fx_bind(&cache,g+1u,plan,&in) ||
        !cup_start_fx_bind(&cache,g,plan,&in) || cup_start_fx_bind(&cache,g,plan,&in) ||
        cup_start_fx_get_cached(&cache,key,&out) ||
        cup_start_fx_load_retained(&cache,wrong,&out) || opened || out) return 2;
    mode=1u;
    if (cup_start_fx_load_retained(&cache,key,&out) || opened!=1u ||
        cup_start_fx_get_cached(&cache,key,&out) || out || cache.cached || cache.busy) return 3;
    if (plan->count>1u) {
        mode=2u;
        if (cup_start_fx_load_retained(&cache,key,&out) || out || cache.cached || cache.busy) return 4;
    }
    const uint32_t attempts=opened+1u;
    mode=0u;
    if (!cup_start_fx_load_retained(&cache,key,&out) || visits!=plan->count || opened!=attempts) return 5;
    saved=out;
    if (!cup_start_fx_get_cached(&cache,key,&out) || !out || out!=saved ||
        !cup_start_fx_load_retained(&cache,key,&out) || opened!=attempts || saved!=out) return 6;
    for (uint32_t i=0;i<plan->count;++i) {
        const unsigned char *slot=cup_rt_array_reference_slot(saved,CUP_START_FX_TEXTURES,i);
        const unsigned char *v=slot ? (const unsigned char *)(uintptr_t)number(slot) : 0;
        if (cup_rt_typeof(v)!=CUP_START_FX_TEXTURE || number(v)!=i) return 7;
    }
    if (!cup_rt_bind_arena(arena,sizeof arena) || cup_start_fx_get_cached(&cache,key,&out) ||
        cup_start_fx_load_retained(&cache,key,&out)) return 8;
    return 0;
}
""",compiler,architecture=arch,extra_sources=("cuphead_start_fx_cache.c","cuphead_managed_string.c"))
