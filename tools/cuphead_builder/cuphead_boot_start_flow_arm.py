"""Compose previously authenticated original startup fragments in one engine flow."""


def emit():
    return r"""
#include "cuphead_boot_start_flow.h"
int cup_boot_start_flow_bind_original(CupBootStartFlow *s,uint32_t generation,const CupBootStartServices *services)
{
    static const CupBootStartMethods linked={
        cup_aot_06000d9c,cup_first_start_move_screen_fx,cup_start_title_move_parent,
        cup_start_title_move_original,cup_start_fx_animate_move_original,cup_start_fonts_move_parent,
        cup_start_fx_find_original,cup_start_fx_initialize_original,cup_start_font_dispatch_original,
    };
    return cup_boot_start_flow_bind(s,generation,&linked,services);
}
"""


def verify_arm11(source,settings_at,compiler):
    from .cuphead_player_template_native import run_private_arm11
    run_private_arm11(source+r"""
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_scene_membership.h"
#include "cuphead_scene_component_query.h"
#include "cuphead_startup_random.h"
#include "cuphead_managed_string.h"

/* Target ABI helper only for this freestanding fixture. */
void *memcpy(void *out,const void *in,__SIZE_TYPE__ count)
{
    unsigned char *d=out;
    const unsigned char *s=in;
    while (count--) *d++=*s++;
    return out;
}

static _Alignas(8) unsigned char arena[65536];
static CupBootStartFlow flow,invalid;
static CupStartFxTextureCache textures;
static const CupStartFxTextureId id={"CAB-fixture",1,8u,8u,1u};
static const CupStartFxTexturePlan texture_plan={
    &id,1u,"0000000000000000000000000000000000000000000000000000000000000000"
};
static unsigned char *settings_value,*grain_effect,*seen_fonts[50];
static uint32_t frame,requests,awaited,dt_calls,rng_calls,finals;
static int open_texture(void *ctx,const char *sha)
{
    return ctx==&textures && sha==texture_plan.bundle_sha256;
}
static int acquire_texture(void *ctx,const CupStartFxTextureId *ask,unsigned char **out)
{
    if (ctx!=&textures || ask!=&id) return 0;
    *out=cup_rt_new(CUP_START_FX_TEXTURE,4u);
    return !!*out;
}
static int scene_order(const CupSceneComponentRow *rows,uint32_t n,uint32_t *indices,void *ctx)
{
    if (ctx!=&flow || n!=1u || !rows || rows[0].component!=grain_effect) return 0;
    indices[0]=0u;
    return 1;
}
static int clock(void *ctx,uint32_t *bits)
{
    if (ctx!=&frame || frame<3u) return 0;
    ++dt_calls;
    *bits=0;
    return 1;
}
static int rng(void *ctx,uint32_t min,uint32_t max,uint32_t *value)
{
    if (ctx!=&frame || frame!=3u || min!=7u || max!=15u || rng_calls) return 0;
    ++rng_calls;
    *value=7u;
    return 1;
}
static int supports(void *ctx,uint32_t *yes)
{
    if (ctx!=&frame || frame!=3u) return 0;
    *yes=1u;
    return 1;
}
static int material_truth(void *ctx,const unsigned char *o,uint32_t *out)
{
    (void)ctx;(void)o;(void)out;
    return 0;
}
static int destroy(void *ctx,unsigned char *o)
{
    (void)ctx;(void)o;
    return 0;
}
static int settings(void *ctx,unsigned char **out)
{
    if (ctx!=&frame || frame!=5u) return 0;
    *out=settings_value;
    return 1;
}
static int request(void *ctx,uint32_t kind,uint32_t index,const unsigned char *bundle,unsigned char **out)
{
    unsigned char *data=0;
    uint32_t size=0;
    if (ctx!=&frame || frame!=5u || requests>=50u ||
        (requests<20u ? (kind!=1u || index!=requests+1u) : (kind!=2u || index!=requests-19u)) ||
        !cup_start_title_initial_data(&data) || !data || data[0]!=1u ||
        !cup_rt_string_length(bundle,&size) || !size) return 0;
    unsigned char *h=cup_rt_new(CUP_START_TITLE_HANDLE,4u);
    if (!h) return 0;
    seen_fonts[requests++]=h;
    *out=h;
    return 1;
}
static int legacy(void *ctx,uint32_t index,const unsigned char *bundle,const unsigned char *asset,unsigned char **out)
{
    uint32_t size=0;
    return cup_rt_string_length(asset,&size) && size && request(ctx,1u,index,bundle,out);
}
static int tmp(void *ctx,uint32_t index,const unsigned char *bundle,unsigned char **out)
{
    return request(ctx,2u,index,bundle,out);
}
static int poll(void *ctx,uint32_t now,const unsigned char *handle,uint32_t *ready)
{
    if (ctx!=&frame || now!=frame || now<6u || requests!=50u ||
        awaited>=50u || handle!=seen_fonts[awaited] ||
        cup_boot_start_flow_resume(&flow)!=CUP_FIRST_START_REJECT) return 0;
    ++awaited;
    *ready=1u;
    return 1;
}
static int later(void *ctx,unsigned char *iterator,uint32_t *more,unsigned char **current)
{
    (void)current;
    if (ctx!=&frame || frame!=55u || iterator!=flow.parent.iterator ||
        iterator[88]!=8u || awaited!=50u || requests!=50u || finals) return 0;
    ++finals;
    *more=0;
    return 1;
}

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    static const uint16_t letters[]={'t'};
    unsigned char *name=cup_rt_intern_string(letters,1u);
    unsigned char *go=cup_u_create_named_gameobject(name);
    if (!go) return 2;
    unsigned char *tr=cup_u_get_transform(go,CUP_NATIVE_TRANSFORM);
    unsigned char *receiver=cup_rt_new(CUP_FIRST_START_RECEIVER,4u);
    grain_effect=cup_rt_new(CUP_START_FX_COMPONENT,96u);
    settings_value=cup_rt_new(CUP_BOOT_SETTINGS_TYPE,56u);
    if (!tr || !receiver || !grain_effect || !settings_value || !cup_u_register(receiver,go) ||
        !cup_u_register(grain_effect,go) || !cup_u_publish_transform_parent(tr,0,CUP_NATIVE_TRANSFORM) ||
        !cup_u_publish_gameobject_active_self(go,1u)) return 3;
    settings_value[@OFFSET@]=1u;
    const CupSceneMembershipComponent rows[]={{tr,tr,0},{receiver,tr,0},{grain_effect,tr,0}};
    const CupAuthoredBehaviour authored={grain_effect,CUP_START_FX_COMPONENT,0u};
    const CupStartFxTextureInput asset={&textures,open_texture,acquire_texture};
    if (!cup_u_scene_membership_open(g,scene_order,&flow) || !cup_u_scene_membership_admit(g,tr,rows,3u) ||
        !cup_u_scene_membership_set_complete(g,1u) ||
        !cup_u_bind_scene_enumerator(cup_u_scene_membership_enumerate,0) ||
        !cup_u_restore_authored_behaviour_batch(g,&authored,1u) ||
        !cup_start_fx_bind(&textures,g,&texture_plan,&asset) ||
        !cup_u_bind_startup_random_stream(rng,0,&frame)) return 4;
    static CupBootStartServices service;
    service=(CupBootStartServices){&textures,{&frame,clock},{&frame,supports,material_truth,destroy,0},
                                    {&frame,settings},{&frame,legacy,tmp},{later,&frame},poll,&frame};
    const CupFirstStartAwaitPoll valid=service.await_engine;
    service.await_engine=0;
    if (cup_boot_start_flow_bind_original(&invalid,g,&service)) return 5;
    service.await_engine=valid;
    if (!cup_boot_start_flow_bind_original(&flow,g,&service) ||
        cup_boot_start_flow_bind_original(&flow,g,&service) ||
        cup_boot_start_flow_start(&flow,receiver)!=CUP_FIRST_START_REJECT) return 6;
    for (frame=1u;frame<=55u;++frame) {
        if (!cup_boot_start_flow_begin_frame(&flow,frame)) return 7;
        CupFirstStartStep result=frame==1u?cup_boot_start_flow_start(&flow,receiver):
                                           cup_boot_start_flow_resume(&flow);
        CupFirstStartStep want=frame<3u?CUP_FIRST_START_WAIT:
                               frame<55u?CUP_FIRST_START_HANDOFF:CUP_FIRST_START_DONE;
        if (result!=want || cup_boot_start_flow_resume(&flow)!=CUP_FIRST_START_REJECT ||
            !cup_boot_start_flow_tick_effect(&flow) || !cup_boot_start_flow_tick_effect(&flow))
            return 8;
    }
    if (dt_calls!=53u || rng_calls!=1u || finals!=1u ||
        !flow.title_task.done || !flow.grain.iterator || !textures.cached) return 9;
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        cup_boot_start_flow_begin_frame(&flow,56u) || cup_boot_start_flow_tick_effect(&flow)) return 10;
    return 0;
}
""".replace("@OFFSET@",str(settings_at)),compiler,extra_sources=(
        "cuphead_boot_start_flow.c","cuphead_first_start.c","cuphead_start_title_coroutine.c",
        "cuphead_start_fx_animation_task.c","cuphead_startup_random.c","cuphead_start_fx_cache.c",
        "cuphead_managed_string.c","cuphead_unity_create.c","cuphead_scene_membership.c","cuphead_scene_component_query.c",
    ))
