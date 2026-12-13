"""Compose previously authenticated original startup fragments in one engine flow."""


def emit():
    return r"""
#include "cuphead_boot_start_flow.h"
static const CupBootStartMethods linked_start_methods={
    cup_aot_06000d9c,cup_first_start_move_screen_fx,cup_start_title_move_parent,
    cup_start_title_move_original,cup_start_fx_animate_move_original,cup_start_fonts_move_parent,
    cup_start_fx_find_original,cup_start_fx_initialize_original,cup_start_font_dispatch_original,
};
int cup_boot_start_flow_bind_original(CupBootStartFlow *s,uint32_t generation,const CupBootStartServices *services)
{
    return cup_boot_start_flow_bind(s,generation,&linked_start_methods,services);
}
"""


def emit_pipeline():
    return r"""
#include "cuphead_boot_start_pipeline.h"
int cup_boot_start_pipeline_bind_original(CupBootStartPipeline *p,uint32_t g,const CupBootStartPipelineServices *s)
{
    CupBootStartPipelineMethods m={linked_start_methods,cup_start_loaded_move_parent,
                                   cup_start_preload_move_parent,cup_boot_full_init_original};
    return cup_boot_start_pipeline_bind(p,g,&m,s);
}
"""


def verify_arm11(source,settings_at,compiler,*,full_layout=None):
    from .cuphead_player_template_native import run_private_arm11
    prefix="#define VERIFY_BOOT_PIPELINE 1\n" if full_layout else ""
    fixed_size,fields=full_layout or (12,((0,0x02000c59),(4,0x02000441),(8,0x02000c0d)))
    run_private_arm11(prefix+source+r"""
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
void __aeabi_memcpy4(void *out,const void *in,__SIZE_TYPE__ count)
{ (void)memcpy(out,in,count); }
void __aeabi_memcpy8(void *out,const void *in,__SIZE_TYPE__ count)
{ (void)memcpy(out,in,count); }

static _Alignas(8) unsigned char arena[65536];
#ifdef VERIFY_BOOT_PIPELINE
#include "cuphead_boot_start_pipeline.h"
#include "cuphead_boot_statics.h"
static CupBootStartPipeline pipeline;
#define flow pipeline.flow
static unsigned char *init_owners[3],*online,*plm,*atlas_list,*music_list,*asset_handles[2];
static uint32_t activation,services,preloads,loads,scene_call;
#else
static CupBootStartFlow flow;
#endif
static CupBootStartFlow invalid;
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
#ifdef VERIFY_BOOT_PIPELINE
    if (ctx==&frame && now==frame && awaited==50u && now>=57u) {
        uint32_t bits=0;
        if (!((now==57u && cup_start_wait_for_seconds_bits(handle,&bits) && bits==0x3dcccccdu) ||
              (now==60u && handle==asset_handles[0]) || (now==61u && handle==asset_handles[1]))) return 0;
        *ready=1u;
        return 1;
    }
#endif
    if (ctx!=&frame || now!=frame || now<6u || requests!=50u ||
        awaited>=50u || handle!=seen_fonts[awaited] ||
        cup_boot_start_flow_resume(&flow)!=CUP_FIRST_START_REJECT) return 0;
    ++awaited;
    *ready=1u;
    return 1;
}
#ifdef VERIFY_BOOT_PIPELINE
static int count(void *ctx,uint32_t *out)
{ if (ctx!=&frame || frame!=55u || awaited!=50u) return 0; *out=0u; return 1; }
static int persistent(void *ctx,uint32_t owner,uint32_t *out)
{
    if (ctx!=&frame || frame!=55u || (owner!=0x020003afu && owner!=0x020003b2u && owner!=0x020003b3u))
        return 0;
    *out=1u;
    return 1;
}
static int no_prefab(void *ctx) { (void)ctx;return 0; }
static int activate(void *ctx,unsigned char *who,uint32_t on)
{
    return ctx==&frame && frame==56u && activation<3u && init_owners[activation++]==who && on==1u;
}
static int player_awake(void *ctx) { return ctx==&frame && activation==3u && services++==0u; }
static int get_online(void *ctx,unsigned char **out)
{ if (ctx!=&frame || services++!=1u) return 0; *out=online;return 1; }
static int init_online(void *ctx,unsigned char *who)
{ return ctx==&frame && services++==2u && who==online; }
static int get_plm(void *ctx,unsigned char **out)
{ if (ctx!=&frame || services++!=3u) return 0; *out=plm;return 1; }
static int init_plm(void *ctx,unsigned char *who)
{ return ctx==&frame && services++==4u && who==plm; }
static int player_init(void *ctx) { return ctx==&frame && services++==5u; }
static int refresh(void *ctx) { return ctx==&frame && frame==57u && services++==6u; }
static int dlc(void *ctx,unsigned char **out)
{ if (ctx!=&frame || frame!=59u || services++!=7u) return 0; *out=0;return 1; }
static int names_for(void *ctx,uint32_t type,const unsigned char *key,unsigned char **out)
{
    uint32_t n=0;
    if (ctx!=&frame || !cup_rt_string_length(key,&n) || !n || preloads>=2u ||
        type!=(preloads?0x020003afu:0x020003b2u) || frame!=59u+preloads) return 0;
    *out=preloads++?music_list:atlas_list;
    return 1;
}
static int load_asset(void *ctx,uint32_t type,const unsigned char *key,
                      unsigned char *option,unsigned char **out)
{
    uint32_t n=0;
    if (ctx!=&frame || !cup_rt_string_length(key,&n) || n!=1u || loads>=2u ||
        type!=(loads?0x020003afu:0x020003b2u) || frame!=59u+loads ||
        !cup_rt_matches_payload(option,CUP_START_ASSET_OPTION,8u)) return 0;
    *out=asset_handles[loads++];
    return 1;
}
static int scene(void *ctx,uint32_t index,uint32_t mode,unsigned char **out)
{
    if (ctx!=&frame || frame!=63u || index!=1u || mode || loads!=2u || services!=8u || ++scene_call!=1u)
        return 0;
    *out=cup_rt_new(CUP_START_ASYNC_OPERATION,4u);
    return !!*out;
}

static int setup_pipeline(CupBootStartServices boot)
{
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u),*cup=cup_rt_new(0x020003edu,@FULLSIZE@u);
    online=cup_rt_new(0x020009c7u,4u);
    plm=cup_rt_new(0x02000ae2u,4u);
    if (!go || !cup || !online || !plm || !cup_u_register(go,go) || !cup_u_register(cup,go) ||
        !cup_u_boot_store_current(cup) || !cup_u_boot_store_flag(0x8c8aau,1u)) return 0;
    static const uint32_t offsets[]={@FULLOFFSETS@},types[]={@FULLTYPES@};
    for (unsigned i=0;i<3u;++i) {
        init_owners[i]=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
        unsigned char *component=cup_rt_new(types[i],4u);
        if (!init_owners[i] || !component || !cup_u_register(init_owners[i],init_owners[i]) ||
            !cup_u_register(component,init_owners[i]) ||
            !cup_rt_store_ref(cup+offsets[i],component,types[i])) return 0;
    }
    static const uint16_t a[]={'a'}, m[]={'m'};
    unsigned char *list_a=cup_rt_intern_string(a,1u),*list_m=cup_rt_intern_string(m,1u);
    atlas_list=cup_rt_new_mapped_array(CUP_START_PRELOAD_NAMES,1u,4u,0u);
    music_list=cup_rt_new_mapped_array(CUP_START_PRELOAD_NAMES,1u,4u,0u);
    asset_handles[0]=cup_rt_new(CUP_START_TITLE_HANDLE,4u);
    asset_handles[1]=cup_rt_new(CUP_START_TITLE_HANDLE,4u);
    if (!list_a || !list_m || !atlas_list || !music_list || !asset_handles[0] || !asset_handles[1] ||
        !cup_rt_store_ref(cup_rt_array_reference_slot(atlas_list,CUP_START_PRELOAD_NAMES,0u),list_a,CUP_MANAGED_STRING_TAG) ||
        !cup_rt_store_ref(cup_rt_array_reference_slot(music_list,CUP_START_PRELOAD_NAMES,0u),list_m,CUP_MANAGED_STRING_TAG)) return 0;
    boot.later=(CupFirstStartContinuation){0,0};
    static CupBootStartPipelineServices s;
    s.boot=boot;
    s.context=&frame;s.load_counter=count;s.persistent_loaded=persistent;s.refresh_dlc=refresh;
    s.full=(CupBootFullInit){&frame,no_prefab,activate,player_awake,get_online,init_online,get_plm,init_plm,player_init};
    s.preload=(CupStartPreload){&frame,dlc,names_for,load_asset,scene};
    return cup_boot_start_pipeline_bind_original(&pipeline,cup_rt_generation(),&s);
}
#endif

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
#ifdef VERIFY_BOOT_PIPELINE
    if (!setup_pipeline(service)) return 6;
    const uint32_t limit=63u;
#else
    if (!cup_boot_start_flow_bind_original(&flow,g,&service)) return 6;
    const uint32_t limit=55u;
#endif
    if (cup_boot_start_flow_bind_original(&flow,g,&service) ||
        cup_boot_start_flow_start(&flow,receiver)!=CUP_FIRST_START_REJECT) return 6;
    for (frame=1u;frame<=limit;++frame) {
        if (!cup_boot_start_flow_begin_frame(&flow,frame)) return 7;
        CupFirstStartStep result=frame==1u?cup_boot_start_flow_start(&flow,receiver):
                                           cup_boot_start_flow_resume(&flow);
#ifdef VERIFY_BOOT_PIPELINE
        CupFirstStartStep want=frame==63u?CUP_FIRST_START_DONE:
            (frame>=3u && frame<=54u) || frame==56u || frame==59u || frame==60u?
                CUP_FIRST_START_HANDOFF:CUP_FIRST_START_WAIT;
#else
        CupFirstStartStep want=frame<3u?CUP_FIRST_START_WAIT:
                               frame<55u?CUP_FIRST_START_HANDOFF:CUP_FIRST_START_DONE;
#endif
        if (result!=want || cup_boot_start_flow_resume(&flow)!=CUP_FIRST_START_REJECT ||
            !cup_boot_start_flow_tick_effect(&flow) || !cup_boot_start_flow_tick_effect(&flow))
            return 8;
    }
#ifdef VERIFY_BOOT_PIPELINE
    if (dt_calls!=61u || scene_call!=1u || finals || services!=8u || loads!=2u) return 9;
#else
    if (dt_calls!=53u || finals!=1u) return 9;
#endif
    if (rng_calls!=1u || !flow.title_task.done || !flow.grain.iterator || !textures.cached) return 9;
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        cup_boot_start_flow_begin_frame(&flow,limit+1u) || cup_boot_start_flow_tick_effect(&flow)) return 10;
    return 0;
}
""".replace("@OFFSET@",str(settings_at)).replace("@FULLSIZE@",str(fixed_size))
        .replace("@FULLOFFSETS@",",".join(f"{i}u" for i,_ in fields))
        .replace("@FULLTYPES@",",".join(f"0x{t:08x}u" for _,t in fields)),compiler,extra_sources=(
        "cuphead_boot_start_flow.c","cuphead_first_start.c","cuphead_start_title_coroutine.c",
        "cuphead_start_fx_animation_task.c","cuphead_startup_random.c","cuphead_start_fx_cache.c",
        "cuphead_managed_string.c","cuphead_unity_create.c","cuphead_scene_membership.c","cuphead_scene_component_query.c",
    )+(("cuphead_boot_start_pipeline.c","cuphead_boot_statics.c","cuphead_delegate.c","cuphead_player_manager_players.c") if full_layout else ()))
