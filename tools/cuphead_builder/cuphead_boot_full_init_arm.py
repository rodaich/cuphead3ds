"""Lower the complete original Cuphead.Init(false) dispatch sequence."""
from hashlib import sha256

from .cuphead_arm11_aot import class_token_at
from .cuphead_boot_statics_proof import prove_boot_statics
from .cuphead_playerinput_layout import playerinput_layout_from_metadata
from .cuphead_stage_managed_storage import RawStorage
from .cuphead_startup_prefab_source import ACTIVATION_FIELDS,bound_resource
from .cuphead_transform_list_proof import GAME,exact_body,exact_method

INIT,PRELOAD=0x06000d92,0x06000a54
DIGEST="6cee413cd4047fd443967f23b436b8990638cd20fa63b4a370472b56bfbc38cb"


def need(ok):
    if not ok:
        raise ValueError("original_full_init_unverified")


def verify_archive(game):
    row=game[INIT]
    need(tuple(row.get(k) for k in ("assembly","declaring_type_token","name","signature_hex","is_static",
                                   "exception_handlers"))==(GAME,"0x020003ed","Init","00010102",True,[]) and
         sha256(bytes.fromhex("".join(i["bytes"] for i in row["instructions"]))).hexdigest()==DIGEST)
    row=game[PRELOAD]
    need(tuple(row.get(k) for k in ("assembly","declaring_type_token","name","signature_hex","is_static",
                                   "exception_handlers"))==(GAME,"0x02000379","get_PreloadSettingsData","000002",True,[]) and
         "".join(i["bytes"] for i in row["instructions"])=="162a")


def prove(md,game,digest,*,boot_statics_verified=False):
    verify_archive(game)
    if not boot_statics_verified:
        prove_boot_statics(md,game)
    bound_resource(md,game)
    exact_body(md.game,game,0x3ed,0xd92,"Init","00010102")
    exact_body(md.game,game,0x379,0xa54,"get_PreloadSettingsData","000002","ldc.i4.0 ret")
    t=md.game.net.mdtables
    for owner,method,name,sig,static in (
        (0x9c7,0x3ad6,"get_Instance","000012a71c",True),
        (0x9c7,0x3ad9,"Init","200001",False),
        (0xae2,0x4335,"get_Instance","000012ab88",True),
        (0xae2,0x4338,"Init","200001",False),
        (0xacb,0x4255,"Awake","000001",True),
        (0xacb,0x4256,"Init","000001",True),
    ):
        need(bool(exact_method(t,owner,method,name,sig).Flags.mdStatic)==static)
    storage=RawStorage(md,digest).build((GAME,"","Cuphead"),(playerinput_layout_from_metadata(md,digest),))
    fields=[]
    size=storage["object_sizes"]["0x020003ed"]
    by_rid={r[0]:r for r in ACTIVATION_FIELDS}
    for rid in (0x170c,0x170e,0x170d):
        expected=by_rid[rid]
        f=storage["fields"][f"0x{0x04000000|rid:08x}"]
        sig=bytes.fromhex(f["signature_hex"])
        tok,end=class_token_at(sig,2)
        need(sig[:2]==b"\x06\x12" and end==len(sig) and tok==f"0x{expected[2]:08x}" and
             f["owner_token"]=="0x020003ed" and f["object_size"]==size)
        fields.append((f["offset"],expected[2]))
    return size,tuple(fields)


def emit(game,size,fields):
    verify_archive(game)
    need(type(size) is int and 4<=size<=65532 and size%4==0 and len(fields)==3)
    need(all(type(offset) is int and 0<=offset<=size-4 and offset%4==0 and type(tag) is int
             and 0x02000000<tag<0x02f00000 for offset,tag in fields) and
         len({offset for offset,_ in fields})==3)
    offsets=",".join(f"{off}u" for off,_ in fields)
    types=",".join(f"0x{tag:08x}u" for _,tag in fields)
    return r"""
#include "cuphead_boot_full_init.h"
#include "cuphead_boot_statics.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

#define CUP_BOOT_FULL_GAME UINT32_C(0x020003ed)

static uint32_t full_init_word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}

int cup_boot_full_init_original(void *opaque)
{
    const CupBootFullInit *s=opaque;
    const uint32_t g=cup_rt_generation();
    unsigned char *root=0;
    uint32_t did_light=0;
    if (!s || !g || !cup_u_boot_read_current(&root)) return 0;
    if (cup_u_equal(root,0)) {
        if (!s->instantiate_prefab || !s->instantiate_prefab(s->context) || g!=cup_rt_generation()) return 0;
    } else {
        if (!cup_u_boot_read_flag(0x04001708u,&did_light)) return 0;
        if (!did_light) return 1; /* Original current/non-light idempotent return. */
        if (!cup_u_boot_store_flag(0x0008c898u,0u)) return 0;
    }
    if (!s->activate || !s->player_awake || !s->online_get || !s->online_init ||
        !s->plm_get || !s->plm_init || !s->player_init) return 0;
    static const uint32_t offsets[]={@OFFSETS@},types[]={@TYPES@};
    for (unsigned i=0;i<3u;++i) {
        /* Original reads Cuphead.Current again before each same-owner lookup. */
        if (!cup_u_boot_read_current(&root) || cup_u_equal(root,0) ||
            !cup_rt_matches_payload(root,CUP_BOOT_FULL_GAME,@SIZE@u)) return 0;
        const unsigned char *ref=(const unsigned char *)(uintptr_t)full_init_word(root+offsets[i]);
        unsigned char *owner=0;
        if (cup_rt_typeof(ref)!=types[i] || !cup_u_read_component_gameobject(ref,&owner) ||
            !s->activate(s->context,owner,1u) || g!=cup_rt_generation()) return 0;
    }
    unsigned char *online=0,*plm=0;
    /* Exact PlatformHelper.get_PreloadSettingsData() is false. */
    if (!s->player_awake(s->context) || g!=cup_rt_generation() ||
        !s->online_get(s->context,&online) || g!=cup_rt_generation() || cup_rt_typeof(online)!=0x020009c7u ||
        !s->online_init(s->context,online) || g!=cup_rt_generation() ||
        !s->plm_get(s->context,&plm) || g!=cup_rt_generation() || cup_rt_typeof(plm)!=0x02000ae2u ||
        !s->plm_init(s->context,plm) || g!=cup_rt_generation() ||
        !s->player_init(s->context) || g!=cup_rt_generation()) return 0;
    return cup_u_boot_store_flag(0x0008c91cu,1u);
}
""".replace("@OFFSETS@",offsets).replace("@TYPES@",types).replace("@SIZE@",str(size))


def verify_arm11(source,size,fields,compiler):
    from .cuphead_player_template_native import run_private_arm11
    return run_private_arm11(source+r"""
#include "cuphead_unity_create.h"
static _Alignas(8) unsigned char arena[16384];
static unsigned char *owners[3],*online_obj,*plm_obj,*root;
static uint32_t action,resource_calls;
static int instantiate(void *ctx)
{
    return ctx==&action && ++resource_calls==1u && cup_u_boot_store_current(root);
}
static int activate(void *ctx,unsigned char *object,uint32_t on)
{
    uint32_t light=2u;
    if (ctx!=&action || action>=3u || owners[action]!=object || on!=1u ||
        !cup_u_boot_read_flag(0x04001708u,&light) || light) return 0;
    ++action;
    return 1;
}
static int player_awake(void *ctx) { return ctx==&action && action++==3u; }
static int online_get(void *ctx,unsigned char **out)
{
    if (ctx!=&action || action++!=4u) return 0;
    *out=online_obj;
    return 1;
}
static int online_init(void *ctx,unsigned char *manager)
{ return ctx==&action && action++==5u && manager==online_obj; }
static int plm_get(void *ctx,unsigned char **out)
{
    if (ctx!=&action || action++!=6u) return 0;
    *out=plm_obj;
    return 1;
}
static int plm_init(void *ctx,unsigned char *manager)
{ return ctx==&action && action++==7u && manager==plm_obj; }
static int player_init(void *ctx)
{
    uint32_t full=2u;
    return ctx==&action && action++==8u && cup_u_boot_read_flag(0x04001709u,&full) && !full;
}
static int create(void)
{
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
    root=cup_rt_new(CUP_BOOT_FULL_GAME,@SIZE@u);
    online_obj=cup_rt_new(0x020009c7u,4u);
    plm_obj=cup_rt_new(0x02000ae2u,4u);
    if (!go || !root || !online_obj || !plm_obj || !cup_u_register(go,go) || !cup_u_register(root,go)) return 0;
    static const uint32_t slots[]={@OFFSETS@},types[]={@TYPES@};
    for (unsigned i=0;i<3u;++i) {
        owners[i]=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
        unsigned char *c=cup_rt_new(types[i],4u);
        if (!owners[i] || !c || !cup_u_register(owners[i],owners[i]) || !cup_u_register(c,owners[i]) ||
            !cup_rt_store_ref(root+slots[i],c,types[i])) return 0;
    }
    return 1;
}

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena) || !create() || !cup_u_boot_store_current(root) ||
        !cup_u_boot_store_flag(0x8c8aau,1u)) return 1;
    const CupBootFullInit services={&action,instantiate,activate,player_awake,online_get,online_init,
                                    plm_get,plm_init,player_init};
    uint32_t light=2u,full=2u;
    if (!cup_boot_full_init_original((void *)&services) || action!=9u || resource_calls ||
        !cup_u_boot_read_flag(0x04001708u,&light) || light ||
        !cup_u_boot_read_flag(0x04001709u,&full) || full!=1u) return 2;
    if (!cup_boot_full_init_original((void *)&services) || action!=9u || resource_calls) return 3;

    if (!cup_rt_bind_arena(arena,sizeof arena) || !create()) return 4;
    action=0u;
    if (!cup_boot_full_init_original((void *)&services) || action!=9u || resource_calls!=1u ||
        !cup_u_boot_read_flag(0x04001709u,&full) || full!=1u) return 5;
    return 0;
}
""".replace("@SIZE@",str(size)).replace("@OFFSETS@",",".join(f"{x}u" for x,_ in fields))
   .replace("@TYPES@",",".join(f"0x{y:08x}u" for _,y in fields)),compiler,
        extra_sources=("cuphead_boot_statics.c",))
