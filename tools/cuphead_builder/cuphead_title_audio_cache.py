"""Lower the original MusicLoader title-domain loadedAssets operations."""
from hashlib import sha256
from pathlib import Path

from .cuphead_collision_layout import Metadata, blob, rows
from .cuphead_stage_managed_storage import ASSET_LOADER_GAME_SHA, RawStorage
from .cuphead_transform_list_proof import CilMethodBody, _DnfileMethodBodyReader, at, check_opcodes, exact_method

BODIES=(
    (0x3a4,0xb6f,".ctor","200001","f804445994e1033a4b1d8093bd843285df79b67efa8e63325845255ecf40f1db",
     {4:0x0a00058d,5:0x0a00058e},{}),
    (0x3a4,0xb7e,"cacheAsset","2002010e15128e940213001300","4e1f29e6e0dbd1b5d61693d7e160846ebdada94a52525ca19f87afd31453df83",
     {1:0x0a000562,4:0x0a00056d},{}),
    (0x3a4,0xb7f,"tryGetAsset","2002020e101300","7a62144dc1e870651998bcc76e018e13521cf689335f5b135850ca6c12f32350",
     {5:0x0a000562,8:0x0a00056e,12:0x0a000567},{9:16}),
    (0x3a5,0xb86,".ctor","2002011301128e9c","0fef9a20598da935c5ca8c5a1819dbb46cba08d354a2ccbb71501c8bcd5e3bfa",
     {1:0x0a00018c,4:0x0a000551,7:0x0a000552},{}),
)


def need(ok):
    if not ok:
        raise ValueError("title_audio_cache_original_contract")


def prove(md):
    raw=RawStorage(md,ASSET_LOADER_GAME_SHA)
    p=md.game
    need(sha256(p.__data__).hexdigest()==ASSET_LOADER_GAME_SHA)
    t=p.net.mdtables
    for owner,rid,name,sig,digest,edges,branches in BODIES:
        m=exact_method(t,owner,rid,name,sig)
        b=CilMethodBody(_DnfileMethodBodyReader(p,m))
        need(not m.Flags.mdStatic and m.ImplFlags.miManaged and m.ImplFlags.miIL and
             not b.exception_handlers and sha256(b"".join(i.get_bytes() for i in b.instructions)).hexdigest()==digest)
        check_opcodes(b.instructions,edges=edges,branches=branches)
    container=at(t,"TypeDef",0x3a5)
    need(tuple(raw.row_fields(container))==(
        ("0x04001515","asset",b"\x06\x13\x01"),
        ("0x04001516","assetOption",b"\x06\x12\x8e\x9c")))
    loader=at(t,"TypeDef",0x3af)
    need(not tuple(raw.row_fields(loader)))
    prefix=raw.asset_loader_prefix(loader)
    field=prefix["fields"]["0x04001513"]
    need(field["reference"] and field["width"]==4 and 0<=field["offset"]<=prefix["instance_payload_bytes"]-4)
    clr=md.load(md.directory/"mscorlib.dll")
    object_type=[r for r in rows(clr.net.mdtables,"TypeDef") if
                 str(r.TypeNamespace)=="System" and str(r.TypeName)=="Object"]
    need(len(object_type)==1 and not object_type[0].FieldList)
    ctor=[e.row for e in object_type[0].MethodList if str(e.row.Name)==".ctor" and blob(e.row.Signature)==b"\x20\x00\x01"]
    need(len(ctor)==1)
    obj=CilMethodBody(_DnfileMethodBodyReader(clr,ctor[0]))
    need(not obj.exception_handlers and b"".join(i.get_bytes() for i in obj.instructions)==b"\x2a")
    return prefix["instance_payload_bytes"],field["offset"]


def source(assembly):
    assembly=Path(assembly)
    need(assembly.name=="Assembly-CSharp.dll" and assembly.is_file() and not assembly.is_symlink())
    md=Metadata(assembly)
    try:
        size,slot=prove(md)
    finally:
        md.close()
    return r"""#include "cuphead_title_audio_cache.h"
#include "cuphead_title_audio_clip_type.h"
#include "cuphead_object_arena.h"
#include "cuphead_arena_fresh_internal.h"
#include "cuphead_unity_objects.h"

#define MUSIC UINT32_C(0x020003af)

static unsigned char *ref(const unsigned char *p)
{
    return (unsigned char *)(uintptr_t)((uint32_t)p[0]|(uint32_t)p[1]<<8|
                                        (uint32_t)p[2]<<16|(uint32_t)p[3]<<24);
}

static int live(const CupTitleAudioCache *s,unsigned char *loader)
{
    return s && s->owner==s && s->generation && cup_rt_generation()==s->generation &&
        loader && s->loader==loader && cup_rt_matches_payload(loader,MUSIC,@SIZE@) &&
        cup_rt_matches_payload(s->dictionary,CUP_TITLE_AUDIO_CACHE_TAG,4u) &&
        ref(loader+@SLOT@)==s->dictionary;
}

int cup_aot_title_audio_cache_initialize(CupTitleAudioCache *s,unsigned char *loader,const CupTitlePreloadNames *names)
{
    const uint32_t g=cup_rt_generation();
    if (!s || s->owner || s->generation || s->dictionary || !g || !names ||
        names->owner!=names || names->generation!=g || !names->catalog ||
        names->catalog->rows[1].loader_tag!=MUSIC || !names->catalog->rows[1].count ||
        names->catalog->rows[1].count>CUP_TITLE_AUDIO_CACHE_LIMIT ||
        !cup_rt_matches_payload(loader,MUSIC,@SIZE@) || ref(loader+@SLOT@)) return 0;
    for (unsigned i=0;i<CUP_TITLE_AUDIO_CACHE_LIMIT;++i) if (s->containers[i]) return 0;
    unsigned char *dictionary=cup_rt_new(CUP_TITLE_AUDIO_CACHE_TAG,4u);
    if (!dictionary || !cup_rt_store_ref(loader+@SLOT@,dictionary,CUP_TITLE_AUDIO_CACHE_TAG)) return 0;
    s->owner=s;
    s->names=names;
    s->generation=g;
    s->loader=loader;
    s->dictionary=dictionary;
    s->count=names->catalog->rows[1].count;
    return 1;
}

/* Title route admission still requires the exact authored array reference.
 * Once admitted, the original Dictionary<string,...> compares code units,
 * not the identities of two equal strings in that array. */
static int cache_slot(const CupTitleAudioCache *s,unsigned char *key,uint32_t *out)
{
    uint32_t i;
    if (!cup_title_preload_names_ordinal(s->names,MUSIC,key,&i) || i>=s->count) return 0;
    const CupAuthoredPreloadString *names=s->names->catalog->rows[1].names;
    const CupAuthoredPreloadString row=names[i];
    for (uint32_t j=0;j<i;++j) {
        if (names[j].length!=row.length) continue;
        uint32_t k=0;
        while (k<row.length && names[j].units[k]==row.units[k]) ++k;
        if (k==row.length) { i=j; break; }
    }
    *out=i;
    return 1;
}

typedef struct { unsigned char *clip,*option,*container; } Container;
static int publish(unsigned char *const *objects,uint32_t n,void *opaque)
{
    Container *p=opaque;
    if (n!=1 || !cup_rt_store_ref(objects[0],p->clip,CUP_TITLE_AUDIO_CLIP_HANDLE) ||
        !cup_rt_store_ref(objects[0]+4,p->option,CUP_START_ASSET_OPTION)) return 0;
    p->container=objects[0];
    return 1;
}

int cup_aot_title_audio_cache_add(void *opaque,unsigned char *loader,unsigned char *key,
                                  unsigned char *clip,unsigned char *option)
{
    CupTitleAudioCache *s=opaque;
    uint32_t i;
    if (!live(s,loader) || !cache_slot(s,key,&i) || s->containers[i] || !cup_rt_matches_payload(clip,CUP_TITLE_AUDIO_CLIP_HANDLE,12u) ||
        !cup_rt_matches_payload(option,CUP_START_ASSET_OPTION,8u) ||
        !cup_u_is_known_object(clip,CUP_TITLE_AUDIO_CLIP_HANDLE) || cup_u_equal(clip,0)) return 0;
    for (unsigned n=0;n<8u;++n) if (option[n]) return 0;
    Container p={clip,option,0};
    const CupArenaFreshSpec spec={CUP_TITLE_AUDIO_CONTAINER_TAG,8u};
    if (!cup_rt_publish_fresh_batch(s->generation,&spec,1u,publish,&p)) return 0;
    s->containers[i]=p.container;
    return 1;
}

int cup_aot_title_audio_cache_try_get(CupTitleAudioCache *s,unsigned char *loader,unsigned char *key,
                                      uint32_t *found,unsigned char **clip)
{
    uint32_t i;
    if (!found || !clip || !live(s,loader) || !cache_slot(s,key,&i)) return 0;
    unsigned char *entry=s->containers[i],*value=0;
    if (entry) {
        if (!cup_rt_matches_payload(entry,CUP_TITLE_AUDIO_CONTAINER_TAG,8u)) return 0;
        value=ref(entry);
        if (!cup_rt_matches_payload(value,CUP_TITLE_AUDIO_CLIP_HANDLE,12u)) return 0;
    }
    /* The CLR getter returns the same reference, without Unity equality.
       A destroyed registered engine object therefore is not a cache miss. */
    *clip=value;
    *found=entry!=0;
    return 1;
}
""".replace("@SIZE@",str(size)).replace("@SLOT@",str(slot))
