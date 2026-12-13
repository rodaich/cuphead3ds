"""Lower the exact original startup enum-to-font bundle dispatch order."""
from hashlib import sha256
import re

from .cuphead_start_fonts_arm import enum_values,prove as prove_waits,verify_archive as verify_waits
from .cuphead_transform_list_proof import GAME,at,exact_body

MAPPING=0x06000ba1
PREFIX=0x06000b6d
BODIES={
    MAPPING:(0x3ac,".cctor","000001","ace67834919bab293fc22b1e6e30a383cca9bc382f7f7b0b5c65f190577c5f0d"),
    PREFIX:(0x3a1,".cctor","000001","2ebdb845120a917c79570caf8b66b5c6c5232dafa328a70c5a46a2a5c13f4286"),
    0x06000b5e:(0x3a1,"LoadFont","000312450e0e15125d01128081","2d789600a0402a6a186d32e8fd099151eeb4adefadb93a38e3e10a716b1bd363"),
    0x06000b5f:(0x3a1,"LoadTMPFont","000212450e15125d011d128205","632cd2b5beddbf3dc0f3015206707254f7c4379e8787f08b8bd998a608a7c120"),
    0x06000b9b:(0x3ac,"GetFilename","00010e118eb4","30b5d9d1bc1b5deed0a3748544857e6d17e54e91925899690706c46edf12e498"),
    0x06005ac0:(0xe71,"<>m__0","200101128081","31f3195353337d04d16a021bae6f95ac0df48a19d82a6ace8e06ea083ec77978"),
    0x06005ac2:(0xe72,"<>m__0","2001011d128205","8fe1a2f8e187568f565c49f9ef6be21f59d208ec85b7bcb60a0e749ab7fd503c"),
}


def need(ok):
    if not ok:
        raise ValueError("start_font_dispatch_original_unverified")


def verify_archive(game):
    verify_waits(game)
    for token,(owner,name,sig,digest) in BODIES.items():
        r=game[token]
        need(tuple(r.get(k) for k in ("assembly","declaring_type_token","name","signature_hex","is_static",
                                     "exception_handlers"))==
             (GAME,f"0x{0x02000000|owner:08x}",name,sig,token not in (0x06005ac0,0x06005ac2),[]) and
             sha256(bytes.fromhex("".join(i["bytes"] for i in r["instructions"]))).hexdigest()==digest)


def plan(game,enum_names,string_at):
    """Read exact raw #US tokens at the authenticated .cctor sites."""
    verify_archive(game)
    cfg=game[PREFIX]["instructions"]
    def text(row):
        b=bytes.fromhex(row["bytes"])
        need(row["opcode"]=="ldstr" and len(b)==5 and b[0]==0x72 and b[4]==0x70)
        value=string_at(int.from_bytes(b[1:4],"little"))
        need(type(value) is str and value==row["operand"]["value"] and
             0<len(value)<=160 and value.isascii() and value.isprintable())
        return value
    prefixes=tuple(text(cfg[i]) for i in (4,6))
    need(all(re.fullmatch("[a-z0-9_]+_",p) for p in prefixes))
    mappings=game[MAPPING]["instructions"]
    result=[]
    for k,count,start,op in ((1,20,2,"ldloc.0"),(2,30,86,"ldloc.1")):
        names=enum_names[k-1]
        need(len(names)==count+1 and names[0]=="None" and len(set(names))==len(names))
        for n in range(1,count+1):
            group=mappings[start+4*(n-1):start+4*n]
            need(len(group)==4 and group[0]["opcode"]==op and group[3]["opcode"]=="callvirt")
            code=group[1]
            if n<=8:
                need(code["opcode"]==f"ldc.i4.{n}")
            else:
                need(code["opcode"]=="ldc.i4.s" and code["operand"]==n)
            filename=text(group[2])
            need(re.fullmatch(r"[A-Za-z0-9_ .~()-]{1,160}",filename) is not None and
                 re.fullmatch("[A-Za-z0-9_]+",names[n]) is not None)
            result.append((k,n,prefixes[k-1]+names[n].lower(),filename))
    need(len({r[2] for r in result})==50)
    return tuple(result)


def prove(md,game,digest,*,waits_verified=False):
    if not waits_verified:
        prove_waits(md,game,digest)
    verify_archive(game)
    t=md.game.net.mdtables
    for token,(owner,name,sig,_) in BODIES.items():
        exact_body(md.game,game,owner,token&0xffffff,name,sig)
    clr=md.load(md.directory/"mscorlib.dll").net.mdtables
    asm=at(clr,"Assembly",1)
    names=(enum_values(t,asm,0x3ad,"FontType","06118eb4"),enum_values(t,asm,0x3ae,"TMPFontType","06118eb8"))
    return plan(game,names,lambda rid:getattr(md.game.net.user_strings.get(rid),"value",None))


def emit(rows):
    rows=tuple(rows)
    need(len(rows)==50)
    lists=[]
    for i,(kind,ordinal,bundle,asset) in enumerate(rows):
        need((kind,ordinal)==((1,i+1) if i<20 else (2,i-19)) and
             re.fullmatch("[a-z0-9_]{1,160}",bundle) and re.fullmatch(r"[A-Za-z0-9_ .~()-]{1,160}",asset))
        def units(s):
            return ",".join(str(ord(c))+"u" for c in s)+",0u"
        lists.extend((f"static const uint16_t font_bundle_{i}[]={{{units(bundle)}}};",
                      f"static const uint16_t font_asset_{i}[]={{{units(asset)}}};"))
    table=",\n".join(f"{{{kind}u,{ordinal}u,font_bundle_{i},font_asset_{i}}}"
                    for i,(kind,ordinal,_,_) in enumerate(rows))
    return r"""
#include "cuphead_start_font_dispatch.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"

typedef struct {
    uint32_t kind,ordinal;
    const uint16_t *bundle,*asset;
} CupAuthoredFontRoute;
"""+ "\n".join(lists)+ "\nstatic const CupAuthoredFontRoute font_routes[]={\n"+table+"\n};\n"+r"""
static unsigned char *font_route_string(const uint16_t *p)
{
    uint32_t n=0;
    while (p[n]) ++n;
    return cup_rt_intern_string(p,n);
}
int cup_start_font_dispatch_original(void *opaque,unsigned char **out)
{
    const CupStartFontLoadService *s=opaque;
    const uint32_t g=cup_rt_generation();
    if (!s || !s->legacy || !s->tmp || !out || !g) return 0;
    unsigned char *array=cup_rt_new_mapped_array(CUP_START_FONT_HANDLES,50u,4u,0u);
    if (!array) return 0;
    for (uint32_t i=0;i<50u;++i) {
        const CupAuthoredFontRoute *r=font_routes+i;
        unsigned char *bundle=font_route_string(r->bundle),*handle=0;
        if (!bundle) return 0;
        if (r->kind==CUP_START_FONT_LEGACY) {
            unsigned char *asset=font_route_string(r->asset);
            if (!asset || s->legacy(s->context,r->ordinal,bundle,asset,&handle)!=1) return 0;
        } else if (s->tmp(s->context,r->ordinal,bundle,&handle)!=1) return 0;
        if (g!=cup_rt_generation() || (handle && cup_rt_typeof(handle)!=CUP_START_TITLE_HANDLE)) return 0;
        unsigned char *slot=cup_rt_array_reference_slot(array,CUP_START_FONT_HANDLES,i);
        if (!slot || !cup_rt_store_ref(slot,handle,CUP_START_TITLE_HANDLE)) return 0;
    }
    *out=array;
    return 1;
}
"""


def verify_arm11(source,compiler):
    from .cuphead_player_template_native import run_private_arm11
    run_private_arm11(source+r"""
static _Alignas(8) unsigned char arena[32768];
static unsigned visits,next_null;
static unsigned char *seen[50];
static int matches(const unsigned char *managed,const uint16_t *source)
{
    uint32_t n=0,i=0;
    if (!cup_rt_string_length(managed,&n)) return 0;
    for (;source[i];++i) {
        uint16_t u;
        if (i>=n || !cup_rt_string_char_at(managed,i,&u) || u!=source[i]) return 0;
    }
    return i==n;
}
static int visit(void *ctx,uint32_t type,uint32_t ordinal,const unsigned char *bundle,
                 const unsigned char *asset,unsigned char **out)
{
    if (ctx!=&visits || visits>=50u) return 0;
    const CupAuthoredFontRoute *r=font_routes+visits;
    if (type!=r->kind || ordinal!=r->ordinal || !matches(bundle,r->bundle) ||
        (type==CUP_START_FONT_LEGACY ? !matches(asset,r->asset) : !!asset)) return 0;
    unsigned char *handle=0;
    if (visits==next_null) next_null+=3u;
    else {
        handle=cup_rt_new(CUP_START_TITLE_HANDLE,4u);
        if (!handle) return 0;
    }
    seen[visits++]=handle;
    *out=handle;
    return 1;
}
static int legacy(void *ctx,uint32_t n,const unsigned char *bundle,const unsigned char *asset,unsigned char **out)
{
    return visit(ctx,CUP_START_FONT_LEGACY,n,bundle,asset,out);
}
static int tmp(void *ctx,uint32_t n,const unsigned char *bundle,unsigned char **out)
{
    return visit(ctx,CUP_START_FONT_TMP,n,bundle,0,out);
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const CupStartFontLoadService svc={&visits,legacy,tmp};
    unsigned char *array=0;
    uint32_t count=0;
    if (!cup_start_font_dispatch_original((void *)&svc,&array) || visits!=50u ||
        !cup_rt_read_mapped_array_count(array,CUP_START_FONT_HANDLES,4u,0u,&count) || count!=50u)
        return 2;
    for (uint32_t i=0;i<count;++i) {
        const unsigned char *slot=cup_rt_array_reference_slot(array,CUP_START_FONT_HANDLES,i);
        if (!slot) return 3;
        uint32_t value=(uint32_t)slot[0]|(uint32_t)slot[1]<<8|(uint32_t)slot[2]<<16|(uint32_t)slot[3]<<24;
        if ((uint32_t)(uintptr_t)seen[i]!=value) return 4;
    }
    return 0;
}
""",compiler,extra_sources=("cuphead_managed_string.c",))
