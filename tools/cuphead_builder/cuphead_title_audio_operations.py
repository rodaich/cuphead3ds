"""Lower the original MusicLoader's closed title pending-operation storage."""
from hashlib import sha256
from pathlib import Path

from .cuphead_collision_layout import Metadata, blob
from .cuphead_stage_managed_storage import ASSET_LOADER_GAME_SHA, RawStorage
from .cuphead_transform_list_proof import CilMethodBody, _DnfileMethodBodyReader, at, check_opcodes, exact_method
from .cuphead_title_audio_completion import prove as prove_completion


def need(ok):
    if not ok:
        raise ValueError("title_audio_operations_original_contract")


def prove(md):
    prove_completion(md)
    p=md.game
    t=p.net.mdtables
    for owner,rid,name,sig,digest,edges,branches in (
        (0x3a4,0xb6f,".ctor","200001","f804445994e1033a4b1d8093bd843285df79b67efa8e63325845255ecf40f1db",
         {1:0x0a00058b,2:0x0a00058c},{}),
        (0x3a4,0xb80,"loadAssetFromAssetBundle","200312450e128e9c15125d011300",
         "f22fc1ab954e9ce2030e76d8534ceac2b7b984f592ca9d696b329d7e302629ad",
         {42:0x0a000575,46:0x0a000576,48:0x0a000577,55:0x0a000578,63:0x0a00057b,
          64:0x0a00057c,66:0x0a00057d,68:0x0a00057e,70:0x0a00057c},{47:65}),
        (0x3a6,0xb87,".ctor","200001","d2bd64301e75bf686a0e03cb106298bac0542fb4ff26d1fc37ed7957212c6ca4",
         {1:0x0a000553,2:0x0a000554},{}),
    ):
        m=exact_method(t,owner,rid,name,sig)
        body=CilMethodBody(_DnfileMethodBodyReader(p,m))
        need(not m.Flags.mdStatic and m.ImplFlags.miManaged and m.ImplFlags.miIL and
             not body.exception_handlers and sha256(b"".join(i.get_bytes() for i in body.instructions)).hexdigest()==digest)
        check_opcodes(body.instructions,edges=edges,branches=branches)
    public=exact_method(t,0x3a4,0xb74,"LoadAsset","000212450e128e9c")
    edge=CilMethodBody(_DnfileMethodBodyReader(p,public))
    need(public.Flags.mdStatic and public.ImplFlags.miManaged and public.ImplFlags.miIL and
         not edge.exception_handlers and
         sha256(b"".join(i.get_bytes() for i in edge.instructions)).hexdigest()==
         "9b9472f122bb93f47474c5efdcdee5c76d82ff5461456a5604aa1dcd1c9425da")
    check_opcodes(edge.instructions,ops="ldsfld ldarg.0 ldarg.1 ldnull callvirt ret",
                  edges={0:0x0a000555,4:0x0a00055b})
    raw=RawStorage(md,ASSET_LOADER_GAME_SHA)
    loader=at(t,"TypeDef",0x3af)
    need(not tuple(raw.row_fields(loader)))
    need(tuple(raw.row_fields(at(t,"TypeDef",0x3a6)))==(
        ("0x04001517","coroutine",bytes.fromhex("061245")),
        ("0x04001518","completionHandlers",bytes.fromhex("061512050115125d011300"))))
    lay=raw.asset_loader_prefix(loader)
    slot=lay["fields"]["0x04001512"]
    need(slot["reference"] and slot["width"]==4 and slot["offset"]+4<=lay["instance_payload_bytes"])
    return lay["instance_payload_bytes"],slot["offset"]


def source(assembly):
    assembly=Path(assembly)
    need(assembly.name=="Assembly-CSharp.dll" and assembly.is_file() and not assembly.is_symlink())
    md=Metadata(assembly)
    try:
        size,slot=prove(md)
    finally:
        md.close()
    return C.replace("@SIZE@",str(size)).replace("@SLOT@",str(slot))


C=r'''#include "cuphead_title_audio_operations.h"
#include "cuphead_object_arena.h"
#include "cuphead_arena_fresh_internal.h"
#define MUSIC UINT32_C(0x020003af)

static unsigned char *ref(const unsigned char *p)
{
    return (unsigned char *)(uintptr_t)((uint32_t)p[0]|(uint32_t)p[1]<<8|
                                        (uint32_t)p[2]<<16|(uint32_t)p[3]<<24);
}
static int live(const CupTitleAudioOperations *s)
{
    return s && s->owner==s && s->generation==cup_rt_generation() && s->generation &&
           cup_rt_matches_payload(s->loader,MUSIC,@SIZE@) &&
           cup_rt_matches_payload(s->dictionary,CUP_MUSIC_OPERATIONS_MAP,4u) &&
           ref(s->loader+@SLOT@)==s->dictionary;
}
static int route_index(const CupTitleAudioOperations *s,unsigned char *key,uint32_t *out)
{
    uint32_t i;
    if (!live(s) || !cup_title_preload_names_ordinal(s->names,MUSIC,key,&i) || i>=s->count) return 0;
    const CupAuthoredPreloadString *names=s->names->catalog->rows[1].names;
    for (uint32_t j=0;j<i;++j) {
        if (names[j].length!=names[i].length) continue;
        uint32_t k=0;
        while (k<names[i].length && names[j].units[k]==names[i].units[k]) ++k;
        if (k==names[i].length) { i=j; break; }
    }
    *out=i;
    return 1;
}
static CupTitleAudioOperation *entry(CupTitleAudioOperations *s,const unsigned char *h,int is_list)
{
    if (!live(s) || !h) return 0;
    for (uint32_t i=0;i<s->count;++i) {
        CupTitleAudioOperation *e=s->entries+i;
        if ((is_list?e->list:e->operation)!=h) continue;
        if (!cup_rt_matches_payload(e->operation,CUP_MUSIC_LOAD_OPERATION,8u) ||
            !cup_rt_matches_payload(e->list,CUP_MUSIC_HANDLERS_LIST,4u) ||
            ref(e->operation+4)!=e->list || ref(e->operation)!=e->coroutine) return 0;
        return e;
    }
    return 0;
}
int cup_aot_title_audio_operations_initialize(CupTitleAudioOperations *s,unsigned char *loader,
    const CupTitlePreloadNames *names,uint32_t coroutine_tag,uint32_t handler_tag)
{
    const uint32_t g=cup_rt_generation();
    if (!s || s->owner || s->generation || s->dictionary || !names || names->owner!=names ||
        !names->catalog || names->generation!=g || !g || names->catalog->rows[1].loader_tag!=MUSIC ||
        !names->catalog->rows[1].count || names->catalog->rows[1].count>CUP_MUSIC_OPERATIONS_LIMIT ||
        coroutine_tag<=0x02000000u || coroutine_tag>0x02ffffffu ||
        handler_tag<=0x02000000u || handler_tag>0x02ffffffu || handler_tag==coroutine_tag ||
        !cup_rt_matches_payload(loader,MUSIC,@SIZE@) || ref(loader+@SLOT@)) return 0;
    for (unsigned i=0;i<CUP_MUSIC_OPERATIONS_LIMIT;++i)
        if (s->entries[i].operation || s->entries[i].list || s->entries[i].count) return 0;
    unsigned char *d=cup_rt_new(CUP_MUSIC_OPERATIONS_MAP,4u);
    if (!d || !cup_rt_store_ref(loader+@SLOT@,d,CUP_MUSIC_OPERATIONS_MAP)) return 0;
    s->owner=s;
    s->names=names;
    s->loader=loader;
    s->dictionary=d;
    s->generation=g;
    s->count=names->catalog->rows[1].count;
    s->coroutine_tag=coroutine_tag;
    s->handler_tag=handler_tag;
    return 1;
}
static int make_operation(unsigned char *const *p,uint32_t n,void *opaque)
{
    CupTitleAudioOperation *e=opaque;
    if (n!=2u || !cup_rt_store_ref(p[0]+4,p[1],CUP_MUSIC_HANDLERS_LIST)) return 0;
    *e=(CupTitleAudioOperation){.operation=p[0],.list=p[1]};
    return 1;
}
int cup_aot_title_audio_operation_reserve(CupTitleAudioOperations *s,unsigned char *key,unsigned char **out)
{
    uint32_t i;
    if (!out || !route_index(s,key,&i) || s->entries[i].operation) return 0;
    const CupArenaFreshSpec specs[]={{CUP_MUSIC_LOAD_OPERATION,8u},{CUP_MUSIC_HANDLERS_LIST,4u}};
    if (!cup_rt_publish_fresh_batch(s->generation,specs,2,make_operation,s->entries+i)) return 0;
    *out=s->entries[i].operation;
    return 1;
}
int cup_aot_title_audio_operation_attach(CupTitleAudioOperations *s,unsigned char *operation,unsigned char *coroutine)
{
    CupTitleAudioOperation *e=entry(s,operation,0);
    if (!e || !coroutine || e->coroutine || !cup_rt_store_ref(e->operation,coroutine,s->coroutine_tag)) return 0;
    e->coroutine=coroutine;
    return 1;
}
int cup_aot_title_audio_operation_get(void *opaque,unsigned char *loader,unsigned char *key,unsigned char **out)
{
    CupTitleAudioOperations *s=opaque;
    uint32_t i;
    if (!out || !s || loader!=s->loader || !route_index(s,key,&i) || !entry(s,s->entries[i].operation,0)) return 0;
    *out=s->entries[i].operation;
    return 1;
}
int cup_aot_title_audio_operation_unattached(CupTitleAudioOperations *s,unsigned char *operation)
{
    CupTitleAudioOperation *e=entry(s,operation,0);
    return e && !e->coroutine;
}
int cup_aot_title_audio_operation_coroutine(CupTitleAudioOperations *s,unsigned char *operation,unsigned char **out)
{
    CupTitleAudioOperation *e=entry(s,operation,0);
    if (!out || !e || cup_rt_typeof(e->coroutine)!=s->coroutine_tag) return 0;
    *out=e->coroutine;
    return 1;
}
int cup_aot_title_audio_operation_subscribe(CupTitleAudioOperations *s,unsigned char *operation,unsigned char *handler)
{
    CupTitleAudioOperation *e=entry(s,operation,0);
    if (!e || !e->coroutine || e->count>=CUP_MUSIC_HANDLERS_LIMIT ||
        (handler && cup_rt_typeof(handler)!=s->handler_tag)) return 0;
    e->handlers[e->count++]=handler;
    ++e->version;
    return 1;
}
int cup_aot_title_audio_operation_handlers(void *opaque,unsigned char *operation,uint32_t cursor[4])
{
    CupTitleAudioOperation *e=entry(opaque,operation,0);
    if (!e || !cursor || !e->coroutine || (uintptr_t)e->list>UINT32_MAX) return 0;
    cursor[0]=(uint32_t)(uintptr_t)e->list;
    cursor[1]=0;
    cursor[2]=e->version;
    cursor[3]=0;
    return 1;
}
int cup_aot_title_audio_operation_next(void *opaque,uint32_t cursor[4],uint32_t *more)
{
    if (!cursor || !more) return 0;
    CupTitleAudioOperation *e=entry(opaque,(unsigned char *)(uintptr_t)cursor[0],1);
    if (!e || cursor[2]!=e->version) return 0;
    if ((cursor[1]&0x80000000u) || cursor[1]>=e->count) {
        cursor[1]=UINT32_MAX;
        *more=0;
        return 1;
    }
    const uintptr_t value=(uintptr_t)e->handlers[cursor[1]];
    if (value>UINT32_MAX) return 0;
    cursor[3]=(uint32_t)value;
    ++cursor[1];
    *more=1;
    return 1;
}
int cup_aot_title_audio_operation_current(void *opaque,const uint32_t cursor[4],unsigned char **out)
{
    CupTitleAudioOperations *s=opaque;
    if (!live(s) || !cursor || !out) return 0;
    unsigned char *value=(unsigned char *)(uintptr_t)cursor[3];
    if (value && cup_rt_typeof(value)!=s->handler_tag) return 0;
    *out=value;
    return 1;
}
int cup_aot_title_audio_operation_dispose(void *opaque,uint32_t cursor[4])
{
    if (!live(opaque) || !cursor) return 0;
    cursor[0]=0;
    return 1;
}
int cup_aot_title_audio_operation_remove(void *opaque,unsigned char *loader,unsigned char *key)
{
    CupTitleAudioOperations *s=opaque;
    uint32_t i;
    if (!s || loader!=s->loader || !route_index(s,key,&i)) return 0;
    if (s->entries[i].operation) s->entries[i]=(CupTitleAudioOperation){0};
    return 1; /* Dictionary.Remove's returned bool was discarded by the original. */
}
'''
