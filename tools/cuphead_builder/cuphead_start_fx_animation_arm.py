"""Lower original film-grain frame advancement and its exact RNG draw order."""
from hashlib import sha256

from .cuphead_collision_layout import blob,table_name,type_name
from .cuphead_start_fx_initialize_arm import prove as prove_init,verify_archive as verify_init
from .cuphead_transform_list_proof import GAME,CilMethodBody,_DnfileMethodBodyReader,at,exact_body,exact_method

MOVE,SIGN=0x06005b42,0x06000b24
BODIES={
    MOVE:(0xe8a,"MoveNext","200002","4d391ee20fde0b66bf352a255236dcb53f85b3b254a839e6b79410e4325ce9ef"),
    SIGN:(0x396,"PlusOrMinus","000008","1158fda88c6e4b47fc1bb94b0e5620d5cc5350f488d0d81d2f1e3296ee9aca46"),
}


def need(ok):
    if not ok:
        raise ValueError("start_fx_animation_original_unverified")


def verify_archive(game):
    verify_init(game)
    for token,(owner,name,sig,digest) in BODIES.items():
        row=game[token]
        need(tuple(row.get(k) for k in ("assembly","declaring_type_token","name","signature_hex",
                                       "is_static","exception_handlers"))==
             (GAME,f"0x{0x02000000|owner:08x}",name,sig,token==SIGN,[]) and
             sha256(bytes.fromhex("".join(i["bytes"] for i in row["instructions"]))).hexdigest()==digest)


def prove(md,game,digest,*,initializer_verified=False):
    if not initializer_verified:
        prove_init(md,game,digest)
    verify_archive(game)
    t=md.game.net.mdtables
    for token,(owner,name,sig,_) in BODIES.items():
        exact_body(md.game,game,owner,token&0xffffff,name,sig)
    for rid,typ,name,sig,owner,method,internal in (
        (0x172,"UnityEngine.Random","Range","0002080808",0x91,0xb40,False),
        (0x182,"UnityEngine.Time","get_deltaTime","00000c",0xc1,0xf6c,True),
        (0x2fd,"UnityEngine.Random","get_value","00000c",0x91,0xb42,True),
    ):
        member=at(t,"MemberRef",rid)
        need(table_name(member.Class)=="TypeRef" and type_name(member.Class.row)==typ and
             str(member.Name)==name and blob(member.Signature).hex()==sig)
        core,engine,module=md.resolve_ref(t,member.Class.row)
        raw=exact_method(core,owner,method,name,sig)
        need(module=="UnityEngine.CoreModule" and engine is at(core,"TypeDef",owner) and raw.Flags.mdStatic and
             bool(raw.ImplFlags.miInternalCall)==internal and (not raw.Rva)==internal)
        if not internal:
            leaf=exact_method(core,owner,0xb41,"RandomRangeInt",sig)
            need(leaf.Flags.mdStatic and leaf.ImplFlags.miInternalCall and not leaf.Rva)
            pe=md.files[md.directory/(module+".dll")]
            wrapper=CilMethodBody(_DnfileMethodBodyReader(pe,raw))
            need(not wrapper.exception_handlers and
                 " ".join(i.opcode.name for i in wrapper.instructions)=="nop ldarg.0 ldarg.1 call stloc.0 br ldloc.0 ret"
                 and wrapper.instructions[3].operand.value==0x06000b41)
    m=at(t,"MemberRef",0x638)
    sig="2004010c0c0c0c"
    need(table_name(m.Class)=="TypeRef" and str(m.Name)==".ctor" and blob(m.Signature).hex()==sig and
         type_name(m.Class.row)=="UnityEngine.Vector4")
    core,vector,module=md.resolve_ref(t,m.Class.row)
    need(module=="UnityEngine.CoreModule" and vector is at(core,"TypeDef",0x203))
    pe=md.files[md.directory/(module+".dll")]
    ctor=exact_method(core,0x203,0x1748,".ctor",sig)
    body=CilMethodBody(_DnfileMethodBodyReader(pe,ctor))
    need(not body.exception_handlers and sha256(b"".join(i.get_bytes() for i in body.instructions)).hexdigest()
         =="524008733c86ab5ca45b9aa92c606060201910f58518c2df1f075568d6f72d96")
    return True


def emit(game):
    verify_archive(game)
    return r"""
#include <float.h>
#include "cuphead_start_fx_animation.h"
#include "cuphead_object_arena.h"
#include "cuphead_startup_random.h"
#include "cuphead_unity_objects.h"

_Static_assert(FLT_RADIX==2 && FLT_MANT_DIG==24 && FLT_MAX_EXP==128 && sizeof(float)==4,
               "Unity binary32 required");

typedef union { float f; uint32_t bits; } CupFxFloat;
static uint32_t fx_anim_word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static void fx_anim_put(unsigned char *p,uint32_t v)
{
    for (uint32_t i=0;i<4u;++i) p[i]=(unsigned char)(v>>(8u*i));
}
static int fx_positive_time(uint32_t x)
{
    return x<=0x7f7fffffu || x==0x80000000u;
}
static int fx_before(uint32_t a,uint32_t b)
{
    return (a^0x80000000u)<(b^0x80000000u);
}
static int fx_anim_uv(unsigned char *effect)
{
    uint32_t x,z;
    /* MathUtils.PlusOrMinus uses Random.value > 0.5 in the same stream. */
    if (!cup_u_startup_random_value(&x) || !cup_u_startup_random_value(&z)) return 0;
    fx_anim_put(effect+12u,x<=0x3f000000u || x==0x80000000u?0xbf800000u:0x3f800000u);
    fx_anim_put(effect+16u,0u);
    fx_anim_put(effect+20u,0u);
    fx_anim_put(effect+24u,z<=0x3f000000u || z==0x80000000u?0xbf800000u:0x3f800000u);
    return 1;
}
int cup_start_fx_animate_move_original(void *opaque,unsigned char *it,uint32_t *more,unsigned char **current)
{
    const CupStartFxAnimation *s=opaque;
    const uint32_t g=cup_rt_generation();
    if (!s || !s->delta_time || !more || !current ||
        !cup_rt_matches_payload(it,CUP_START_FX_ANIMATION_ITERATOR,24u)) return 0;
    const uint32_t pc=fx_anim_word(it+20u);
    fx_anim_put(it+20u,UINT32_MAX);
    if (pc>1u) {
        *more=0;
        return 1;
    }
    unsigned char *effect=(unsigned char *)(uintptr_t)fx_anim_word(it+8u),*owner=0;
    if (!cup_rt_matches_payload(effect,CUP_START_FX_COMPONENT,96u) ||
        !cup_u_read_component_gameobject(effect,&owner)) return 0;
    uint32_t loops=fx_anim_word(it+4u);
    if (pc==0u) {
        fx_anim_put(it,0u);
        if (!cup_u_fx_loop_random_range(&loops)) return 0;
        fx_anim_put(it+4u,loops);
    }
    uint32_t delta=UINT32_MAX;
    if (!s->delta_time(s->context,&delta) || g!=cup_rt_generation() || !fx_positive_time(delta) ||
        !fx_positive_time(fx_anim_word(it))) return 0;
    CupFxFloat a={.bits=fx_anim_word(it)},b={.bits=delta},unit={.bits=0x3ccccccdu};
    a.f=a.f+b.f;
    if (!fx_positive_time(a.bits)) return 0;
    fx_anim_put(it,a.bits);
    for (unsigned step=0;a.f>unit.f;++step) {
        /* Reject an invalid platform time feed instead of hanging a frame. */
        if (step==4096u) return 0;
        a.f=a.f-unit.f;
        fx_anim_put(it,a.bits);
        if (!effect[32u]) continue;
        uint32_t texture=fx_anim_word(effect+40u)+1u;
        fx_anim_put(effect+40u,texture);
        if (loops && !(loops&0x80000000u)) {
            if (fx_before(texture,fx_anim_word(effect+36u))) continue;
            fx_anim_put(effect+40u,0u);
            fx_anim_put(it+4u,--loops);
            if (!fx_anim_uv(effect)) return 0;
        } else {
            const unsigned char *array=(const unsigned char *)(uintptr_t)fx_anim_word(effect+68u);
            uint32_t count=0;
            if (!cup_rt_read_mapped_array_count(array,CUP_START_FX_TEXTURES,4u,0u,&count) || !count ||
                count>0x7fffffffu) return 0;
            if (fx_before(texture,count)) continue;
            fx_anim_put(effect+40u,0u);
            if (!cup_u_fx_loop_random_range(&loops)) return 0;
            fx_anim_put(it+4u,loops);
            if (!fx_anim_uv(effect)) return 0;
        }
    }
    fx_anim_put(it+12u,0u);
    if (!it[16u]) fx_anim_put(it+20u,1u);
    *current=0;
    *more=1;
    return 1;
}
"""


def verify_arm11(source,compiler):
    from .cuphead_player_template_native import run_private_arm11
    run_private_arm11(source+r"""
#include "cuphead_unity_create.h"
static _Alignas(8) unsigned char arena[12288];
static unsigned calls,ints,dt_calls;
static uint32_t delta=0x3ccccccdu;

static int loop_rng(void *ctx,uint32_t lo,uint32_t hi,uint32_t *out)
{
    if (ctx!=&calls || lo!=7u || hi!=15u || (calls!=0u && calls!=3u)) return 0;
    *out=ints++ ? 14u : 7u;
    ++calls;
    return 1;
}
static int unit_rng(void *ctx,uint32_t *out)
{
    if (ctx!=&calls || calls==0u || calls==3u || calls>=6u) return 0;
    const uint32_t seq[]={0,0x3f000000u,0x3f000001u,0,0x3f800000u,0};
    *out=seq[calls++];
    return 1;
}
static int clock_dt(void *ctx,uint32_t *out)
{
    if (ctx!=&delta) return 0;
    ++dt_calls;
    *out=delta;
    return 1;
}

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        !cup_u_bind_startup_random_stream(loop_rng,unit_rng,&calls)) return 1;
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
    unsigned char *fx=cup_rt_new(CUP_START_FX_COMPONENT,96u);
    unsigned char *it=cup_rt_new(CUP_START_FX_ANIMATION_ITERATOR,24u);
    unsigned char *tex=cup_rt_new_mapped_array(CUP_START_FX_TEXTURES,3u,4u,0u);
    if (!go || !fx || !it || !tex || !cup_u_register(go,go) || !cup_u_register(fx,go) ||
        !cup_rt_store_ref(it+8u,fx,CUP_START_FX_COMPONENT) ||
        !cup_rt_store_ref(fx+68u,tex,CUP_START_FX_TEXTURES)) return 2;
    fx[32u]=1u;
    fx_anim_put(fx+36u,2u);
    CupStartFxAnimation s={&delta,clock_dt};
    static CupStartFxAnimationTask task;
    if (!cup_start_fx_animation_task_bind(&task,cup_rt_generation(),&s,cup_start_fx_animate_move_original) ||
        !cup_start_fx_animation_task_frame(&task,1u) ||
        !cup_start_fx_animation_task_start(&task,fx,it) ||
        !cup_start_fx_animation_task_tick(&task) || dt_calls!=1u ||
        calls!=1u || fx_anim_word(it)!=delta || fx_anim_word(fx+40u) || fx_anim_word(it+4u)!=7u) return 3;
    if (!cup_start_fx_animation_task_frame(&task,2u) || cup_start_fx_animation_task_frame(&task,3u) ||
        !cup_start_fx_animation_task_tick(&task) || !cup_start_fx_animation_task_tick(&task) || dt_calls!=2u ||
        calls!=1u || fx_anim_word(fx+40u)!=1u || fx_anim_word(it+4u)!=7u) return 4;
    if (!cup_start_fx_animation_task_frame(&task,3u) || !cup_start_fx_animation_task_tick(&task) ||
        calls!=3u || fx_anim_word(fx+40u) || fx_anim_word(it+4u)!=6u ||
        fx_anim_word(fx+12u)!=0xbf800000u || fx_anim_word(fx+16u) || fx_anim_word(fx+20u) ||
        fx_anim_word(fx+24u)!=0x3f800000u) return 5;
    fx_anim_put(it+4u,0u); /* controlled snapshot at the first complete cycle */
    fx_anim_put(fx+40u,2u);
    if (!cup_start_fx_animation_task_frame(&task,4u) || !cup_start_fx_animation_task_tick(&task) ||
        calls!=6u || ints!=2u || fx_anim_word(fx+40u) || fx_anim_word(it+4u)!=14u ||
        fx_anim_word(fx+12u)!=0x3f800000u || fx_anim_word(fx+24u)!=0xbf800000u) return 6;
    fx[32u]=0;
    it[16u]=1u;
    if (!cup_start_fx_animation_task_frame(&task,5u) || !cup_start_fx_animation_task_tick(&task) ||
        fx_anim_word(it+20u)!=UINT32_MAX || fx_anim_word(fx+40u) || dt_calls!=5u || task.done ||
        !cup_start_fx_animation_task_frame(&task,6u) || !cup_start_fx_animation_task_tick(&task) ||
        !task.done || dt_calls!=5u || calls!=6u || !cup_rt_bind_arena(arena,sizeof arena) ||
        cup_start_fx_animation_task_tick(&task)) return 7;
    return 0;
}
""",compiler,extra_sources=("cuphead_startup_random.c","cuphead_start_fx_animation_task.c"))
