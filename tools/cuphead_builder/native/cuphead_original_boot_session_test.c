#include "cuphead_original_boot_session.h"
#include "cuphead_first_awake.h"
#include "cuphead_boot_statics.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"
#include "../platform/cuphead_original_title_loader.h"

static _Alignas(8) unsigned char arena[8192];
static CupOriginalBootSession session;
static CupBootStartPipeline pipeline;
static CupOriginalTitleLoader title_loader;
static unsigned char *boot,*boot_owner,*boot_transform,*title_owner,*title_transform;
static uint32_t awake_count, inputs, draws, label, activated, delta_calls, hydration, retired, materialized;
static unsigned char *wait;
static unsigned fail_activation;

static int order(const CupSceneComponentRow *rows,uint32_t n,uint32_t *out,void *opaque)
{
    (void)opaque;
    if (n && (!rows || !out)) return 0;
    for (uint32_t i=0;i<n;++i) out[i]=i;
    return 1;
}

static int awake(unsigned char *receiver)
{
    if (receiver!=boot || ++awake_count!=1u || !cup_u_first_awake_request_frame_rate(60)) return 0;
    return cup_u_scene_membership_world_epoch(cup_rt_generation())==1u;
}
static int input(void *opaque,const Cup3dsHidSample *sample)
{
    return opaque==&inputs && ++inputs==sample->frame && !cup_original_boot_session_step(&session,sample);
}
static int draw(void *opaque,uint32_t g,uint32_t epoch,uint32_t frame,uint32_t scene)
{
    if (opaque!=&inputs || g!=cup_rt_generation() || epoch!=scene+1u || frame!=inputs || scene>1)
        return 0;
    ++draws;
    label=scene;
    return 1;
}
static int advance(void *opaque,unsigned char *it,uint32_t *more,unsigned char **value)
{
    if (opaque!=&session) return 0;
    if (session.frame==1u) {
        *more=1u;
        *value=wait;
        return 1;
    }
    const uint16_t label_units[]={'s','c','e','n','e','_','t','i','t','l','e'};
    unsigned char *name=cup_rt_intern_string(label_units,sizeof label_units/sizeof *label_units);
    unsigned char *operation=0;
    for (uint32_t i=88u;i<92u;++i) it[i]=255u;
    if (session.frame!=4u || !name || !cup_rt_store_ref(it+40u,name,CUP_MANAGED_STRING_TAG) ||
        !cup_u_boot_store_flag(0x8c91cu,1u) ||
        !pipeline.services.preload.load_scene_async(pipeline.services.preload.context,1u,0u,&operation))
        return 0;
    *more=0;
    return 1;
}
static CupFirstStartStep start(CupFirstStart *s,uint32_t frame,unsigned char *receiver,CupFirstStartContinuation *hook)
{
    (void)hook;
    unsigned char *iterator=cup_rt_new(CUP_FIRST_START_ITERATOR,92u);
    return cup_first_start(s,frame,receiver,iterator,advance,&session);
}
static int scaled_dt(void *ctx,uint32_t *word)
{
    if (ctx!=&delta_calls || session.frame!=++delta_calls+1u) return 0;
    *word=session.frame==2u?0u:UINT32_C(0x3d800000); /* paused, then 1/16 each frame */
    return 1;
}
static int test_invalid_wait_samples(unsigned char *object)
{
    CupStartWaitClock s={0};
    uint32_t ready=9;
    if (!cup_start_wait_clock_begin(&s,1u,object) ||
        cup_start_wait_clock_begin(&s,1u,object) ||
        cup_start_wait_clock_advance(&s,1u,object,0,&ready) ||
        cup_start_wait_clock_advance(&s,3u,object,0,&ready) ||
        cup_start_wait_clock_advance(&s,2u,0,0,&ready) ||
        cup_start_wait_clock_advance(&s,2u,object,UINT32_C(0x7f800000),&ready) ||
        cup_start_wait_clock_advance(&s,2u,object,UINT32_C(0x7fc00000),&ready) ||
        cup_start_wait_clock_advance(&s,2u,object,UINT32_C(0xbc800000),&ready) ||
        ready!=9u || s.last_frame!=1u ||
        !cup_start_wait_clock_advance(&s,2u,object,UINT32_C(0x80000000),&ready) || ready) return 0;
    return 1;
}
static int init_world(unsigned char **owner,unsigned char **transform)
{
    *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
    *transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4u);
    return *owner && *transform && cup_u_register(*owner,*owner) &&
        cup_u_register(*transform,*owner) && cup_u_publish_transform_parent(*transform,0,CUP_NATIVE_TRANSFORM) &&
        cup_u_publish_gameobject_active_self(*owner,1u);
}

/* Test-only counterparts of the private builder-generated title translation
 * unit. They never enter the startup device link or emit original data. */
const CupTitleSceneStructureInfo cup_title_scene_source_info={1u,1u,1u};
static const CupPrefabOwnerSpec title_owners[]={{.payload_bytes=4u,.parent_owner_index=UINT32_MAX,.active_self=1u}};
static const CupPrefabComponentSpec title_components[]={{0u,CUP_NATIVE_TRANSFORM,4u}};
const CupSceneForestContract cup_title_scene_forest_contract={1u,1u,1u,1u,title_owners,title_components};
int cup_title_scene_materialize_structure(uint32_t g,unsigned char **owners,uint32_t n,
                                          unsigned char **components,uint32_t c)
{
    if (g!=cup_rt_generation() || n!=1u || c!=1u || ++materialized!=1u ||
        session.frame!=5u || cup_original_title_loader_step(&title_loader)!=CUP_TITLE_LOADER_REJECT ||
        !init_world(&title_owner,&title_transform)) return 0;
    owners[0]=title_owner;
    components[0]=title_transform;
    return 1;
}
static int hydrate_title(void *opaque,const CupVerifiedSceneForestInstance *scene)
{
    if (opaque!=&hydration || scene->generation!=cup_rt_generation() ||
        !scene->loader_handle || scene->loader_handle!=title_loader.ticket || scene->owners[0]!=title_owner ||
        scene->components[0]!=title_transform || session.frame!=5u+hydration ||
        cup_original_title_loader_step(&title_loader)!=CUP_TITLE_LOADER_REJECT ||
        cup_title_scene_request_is_active(&session.title))
        return -1;
    return hydration++!=0u;
}
static int retire_opening(void *opaque,uint32_t g,uint32_t epoch)
{
    return opaque==&hydration && g==cup_rt_generation() && epoch==1u && hydration==2u &&
        ++retired==1u && cup_u_finalize_destroy(boot) &&
        cup_u_finalize_destroy(boot_transform) && cup_u_finalize_destroy(boot_owner);
}
static int activate_title(void *opaque,const CupVerifiedSceneForestInstance *scene)
{
    return opaque==&hydration && retired==1u && ++activated==1u &&
        session.frame==6u && scene->loader_handle==title_loader.ticket &&
        cup_u_scene_membership_world_epoch(scene->generation)==2u &&
        !cup_title_scene_request_is_active(&session.title) &&
        cup_original_title_loader_step(&title_loader)==CUP_TITLE_LOADER_REJECT && !fail_activation;
}

int main(int argc,char **argv)
{
    (void)argv;
    fail_activation=argc>1;
    if (!cup_rt_bind_arena(arena,sizeof arena) || !init_world(&boot_owner,&boot_transform)) return 1;
    const uint32_t g=cup_rt_generation();
    boot=cup_rt_new(CUP_FIRST_START_RECEIVER,4u);
    if (!boot || !cup_u_register(boot,boot_owner)) return 2;
    static const CupPrefabOwnerSpec owners[]={{.payload_bytes=4u,.parent_owner_index=UINT32_MAX,.active_self=1u}};
    static const CupPrefabComponentSpec comps[]={{0,CUP_NATIVE_TRANSFORM,4u},{0,CUP_FIRST_START_RECEIVER,4u}};
    static const uint8_t excluded[]={0,0};
    static const uint32_t root_order[]={0};
    const CupSceneForestContract boot_plan={0u,1u,1u,2u,owners,comps};
    unsigned char *bo[]={boot_owner},*bc[]={boot_transform,boot};
    const CupVerifiedSceneForestInstance boot_info={g,0u,1u,2u,bo,bc,excluded,order,0,root_order,1u};
    const CupOriginalBootFrameServices callbacks={&inputs,awake,input,draw};
    const CupOriginalTitleLoaderServices title_services={&hydration,hydrate_title,retire_opening,
        activate_title,excluded,root_order,1u,1u,order,0};
    CupTitleSceneBackend loader={0};
    if (!cup_original_title_loader_bind(&title_loader,&session,&title_services,&loader) ||
        cup_original_title_loader_bind(&title_loader,&session,&title_services,&loader)) return 15;
    const CupStartFxAnimation clock={&delta_calls,scaled_dt};
    wait=cup_rt_new(CUP_START_WAIT_FOR_SECONDS,4u);
    if (!wait) return 12;
    wait[0]=0xcd; wait[1]=0xcc; wait[2]=0xcc; wait[3]=0x3d;
    if (!test_invalid_wait_samples(wait)) return 13;
    pipeline.flow.services.clock=clock;
    pipeline.owner=&pipeline;
    pipeline.generation=g;
    pipeline.flow.owner=&pipeline.flow;
    pipeline.flow.generation=g;
    pipeline.flow.original.start=start;
    pipeline.services.preload.context=&session;
    pipeline.services.preload.load_scene_async=cup_original_boot_session_request_title;
    if (!cup_start_fx_animation_task_bind(&pipeline.flow.grain,g,&clock,advance) ||
        !cup_original_boot_session_open(&session,&pipeline,&boot_plan,&boot_info,1u,&loader,&callbacks)) return 3;
    unsigned char *op=0;
    if (cup_original_boot_session_request_title(&session,1,0,&op) ||
        cup_original_boot_session_activate_title(&session,97u)) return 4;
    Cup3dsHidSample sample={.generation=g,.frame=1u};
    if (!cup_original_boot_session_step(&session,&sample) || draws!=1u || label!=0u ||
        cup_original_boot_session_step(&session,&sample) || title_loader.ticket) return 5;
    for (sample.frame=2u;sample.frame<4u;++sample.frame)
        if (!cup_original_boot_session_step(&session,&sample) || draws!=sample.frame || title_loader.ticket ||
            delta_calls!=sample.frame-1u || session.phase!=CUP_ORIGINAL_BOOT_OPENING) return 14;
    if (!cup_original_boot_session_step(&session,&sample) || draws!=3u || !title_loader.ticket ||
        delta_calls!=3u || session.phase!=CUP_ORIGINAL_BOOT_LOADING ||
        cup_original_title_loader_step(&title_loader)!=CUP_TITLE_LOADER_WAIT || materialized || hydration) return 6;
    sample.frame=5u;
    if (!cup_original_boot_session_step(&session,&sample) || draws!=3u ||
        cup_original_title_loader_step(&title_loader)!=CUP_TITLE_LOADER_WAIT || materialized!=1u || hydration!=1u ||
        cup_original_title_loader_step(&title_loader)!=CUP_TITLE_LOADER_WAIT || hydration!=1u || retired) return 7;
    sample.frame=6u;
    if (!cup_original_boot_session_step(&session,&sample) || draws!=3u) return 10;
    const CupOriginalTitleLoadStep step=cup_original_title_loader_step(&title_loader);
    if (materialized!=1u || hydration!=2u || retired!=1u || activated!=1u) return 10;
    if (fail_activation) {
        sample.frame=7u;
        return step==CUP_TITLE_LOADER_FAIL && session.failed && !cup_title_scene_request_is_active(&session.title) &&
            !cup_original_boot_session_step(&session,&sample) && draws==3u &&
            cup_original_title_loader_step(&title_loader)==CUP_TITLE_LOADER_REJECT ? 0 : 16;
    }
    if (step!=CUP_TITLE_LOADER_ACTIVE || cup_original_title_loader_step(&title_loader)!=CUP_TITLE_LOADER_ACTIVE ||
        activated!=1u) return 10;
    sample.frame=7u;
    if (!cup_original_boot_session_step(&session,&sample) || draws!=4u || label!=1u ||
        !cup_rt_bind_arena(arena,sizeof arena) || cup_original_boot_session_step(&session,&sample) ||
        cup_original_title_loader_step(&title_loader)!=CUP_TITLE_LOADER_REJECT) return 11;
    return 0;
}

#if defined(__arm__)
/* Freestanding fixture shim; the production link uses its normal CRT. */
void __aeabi_memcpy4(void *dst,const void *src,unsigned n)
{
    volatile unsigned char *d=dst;
    const volatile unsigned char *s=src;
    for (unsigned i=0;i<n;++i) d[i]=s[i];
}
#endif
