#include "cuphead_boot_renderer_setup.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"

static _Alignas(8) unsigned char arena[8192];
static unsigned char *renderer,*asset_source,*clone,*after,*parent,*child,*replacement;
static uint32_t step,fail_parent,awakes,destroys;
static unsigned char *expected_destroy;
static CupBootRendererAwakeState awake_state;
static CupBootRendererSetupLayout layout={24u,4u,12u};

static unsigned char *read_ref(const unsigned char *p)
{
    uint32_t v=(uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
    return (unsigned char *)(uintptr_t)v;
}

static int spawn(uint32_t tag,uint32_t n,unsigned char **receiver,unsigned char **transform)
{
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
    *receiver=cup_rt_new(tag,n);
    *transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4u);
    return owner && *receiver && *transform && cup_u_register(owner,owner) &&
        cup_u_register(*receiver,owner) && cup_u_register(*transform,owner);
}

static int instantiate(void *ctx,unsigned char *source,unsigned char **out)
{
    if (ctx!=&layout || awake_state.instance!=renderer || !awakes ||
        source!=asset_source || step++!=0u ||
        read_ref(renderer+layout.renderer_camera_offset)) return 0;
    *out=clone;
    return 1;
}

static int transform(void *ctx,unsigned char *r,uint32_t virt,unsigned char **out)
{
    if (ctx!=&layout || read_ref(renderer+layout.renderer_camera_offset)!=(step<4u?clone:after))
        return 0;
    switch (step++) {
        case 1: if (r==clone && virt==1u) {*out=child;return 1;} break;
        case 2: if (r==renderer && virt==0u) {*out=parent;return 1;} break;
        case 4: if (r==after && virt==1u) {*out=replacement;return 1;} break;
        default: break;
    }
    return 0;
}

static int set_parent(void *ctx,unsigned char *a,unsigned char *b)
{
    if (ctx!=&layout || a!=child || b!=parent || step++!=3u || fail_parent) return 0;
    return cup_rt_store_ref(renderer+layout.renderer_camera_offset,after,CUP_BOOT_RENDERER_CAMERA);
}

static int reset(void *ctx,unsigned char *r)
{
    unsigned char *out=asset_source;
    return ctx==&layout && r==replacement && step++==5u &&
        !cup_boot_renderer_live_camera(&awake_state,&layout,&out) && out==asset_source;
}

static int base_awake(void *ctx,unsigned char *self)
{
    if (ctx!=&layout || !self) return 0;
    awakes++;
    return 1;
}

static int destroy(void *ctx,unsigned char *owner)
{
    if (ctx!=&layout || owner!=expected_destroy || awakes!=2u) return 0;
    destroys++;
    return 1; /* Scheduled, not finalized during Awake. */
}

int test_setup(uint32_t refuse_parent)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    step=awakes=destroys=0;
    fail_parent=refuse_parent;
    asset_source=cup_rt_new(CUP_BOOT_RENDERER_CAMERA,4u);
    if (!asset_source || !spawn(CUP_BOOT_RENDERER,layout.renderer_bytes,&renderer,&parent) ||
        !spawn(CUP_BOOT_RENDERER_CAMERA,4u,&clone,&child) ||
        !spawn(CUP_BOOT_RENDERER_CAMERA,4u,&after,&replacement) ||
        !cup_rt_store_ref(renderer+layout.camera_prefab_offset,asset_source,CUP_BOOT_RENDERER_CAMERA)) return 2;
    const CupBootRendererSetupServices svc={&layout,instantiate,transform,set_parent,reset};
    const uint32_t old=layout.renderer_camera_offset;
    layout.renderer_camera_offset=layout.camera_prefab_offset;
    if (cup_boot_renderer_setup_original(&layout,&svc,renderer) || step) return 3;
    layout.renderer_camera_offset=old;
    const CupBootRendererAwakeServices callbacks={&layout,base_awake,destroy,&svc};
    if (cup_boot_renderer_awake_original(&awake_state,&layout,&callbacks,renderer)!=(refuse_parent?0:1) ||
        step!=(refuse_parent?4u:6u) || awakes!=1u || destroys ||
        awake_state.instance!=renderer ||
        read_ref(renderer+layout.renderer_camera_offset)!=(refuse_parent?clone:after)) return 4;
    unsigned char *camera=asset_source;
    if (cup_boot_renderer_live_camera(&awake_state,&layout,&camera)==(refuse_parent!=0) ||
        camera!=(refuse_parent?asset_source:after)) return 20;
    if (!refuse_parent) {
        if (!cup_rt_store_ref(renderer+layout.renderer_camera_offset,clone,CUP_BOOT_RENDERER_CAMERA) ||
            cup_boot_renderer_live_camera(&awake_state,&layout,&camera) || camera!=after ||
            !cup_rt_store_ref(renderer+layout.renderer_camera_offset,after,CUP_BOOT_RENDERER_CAMERA)) return 21;
    }
    unsigned char *duplicate=0,*unused=0;
    if (!spawn(CUP_BOOT_RENDERER,layout.renderer_bytes,&duplicate,&unused) ||
        !cup_u_read_component_gameobject(duplicate,&expected_destroy) ||
        !cup_boot_renderer_awake_original(&awake_state,&layout,&callbacks,duplicate) ||
        destroys!=1u || awakes!=2u || awake_state.instance!=renderer ||
        step!=(refuse_parent?4u:6u) || !cup_u_read_component_gameobject(duplicate,&unused) ||
        read_ref(duplicate+layout.renderer_camera_offset)) return 5;
    /* A finalized Unity tombstone compares equal to null. The next real
       original Awake must publish again, not destroy the incoming owner. */
    if (!cup_u_finalize_destroy(renderer) || cup_boot_renderer_live_camera(&awake_state,&layout,&camera))
        return 6;
    renderer=duplicate;
    parent=cup_u_get_transform(duplicate,CUP_NATIVE_TRANSFORM);
    if (!parent || !cup_rt_store_ref(renderer+layout.camera_prefab_offset,asset_source,CUP_BOOT_RENDERER_CAMERA)) return 7;
    step=0;
    if (cup_boot_renderer_awake_original(&awake_state,&layout,&callbacks,renderer)!=(refuse_parent?0:1) ||
        awakes!=3u || destroys!=1u || awake_state.instance!=renderer ||
        step!=(refuse_parent?4u:6u)) return 8;
    return 0;
}

static int test_cache(void)
{
    const CupBootRendererCacheLayout cache={8u,0u,4u};
    unsigned char *main_renderer=0,*t=0,*camera=0,*ct=0,*out=0;
    uint32_t gui=1;
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        !spawn(CUP_BOOT_RENDERER,cache.prefix_bytes,&main_renderer,&t) ||
        !spawn(CUP_BOOT_RENDERER_CAMERA,cache.prefix_bytes,&camera,&ct)) return 11;
    if (cup_boot_renderer_base_awake(0,main_renderer) ||
        !cup_u_publish_monobehaviour_provenance(main_renderer) ||
        !cup_boot_renderer_base_awake(0,main_renderer) ||
        !cup_u_read_monobehaviour_use_gui_layout(main_renderer,&gui) || gui) return 12;
    if (cup_boot_renderer_transform_cached(&cache,main_renderer,1u,&out) || out ||
        !cup_boot_renderer_transform_cached(&cache,main_renderer,0u,&out) || out!=t ||
        main_renderer[cache.cached_offset]!=1u ||
        read_ref(main_renderer+cache.transform_offset)!=t ||
        !cup_boot_renderer_transform_cached(&cache,camera,1u,&out) || out!=ct) return 13;
    if (!cup_u_finalize_destroy(ct) ||
        !cup_boot_renderer_transform_cached(&cache,camera,1u,&out) || out!=ct ||
        !cup_u_equal(ct,0)) return 14;
    return 0;
}

int main(void)
{
    const int worked=test_setup(0u);
    if (worked) return worked;
    const int failure=test_setup(1u);
    return failure?failure:test_cache();
}
