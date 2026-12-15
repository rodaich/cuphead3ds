#include "cuphead_boot_renderer_setup.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"

static unsigned char *read_ref(const unsigned char *p)
{
    const uint32_t word=(uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
    return (unsigned char *)(uintptr_t)word;
}

static int registered(const unsigned char *object,uint32_t tag)
{
    unsigned char *owner=0;
    return cup_rt_typeof(object)==tag && cup_u_read_component_gameobject(object,&owner);
}

static int own_transform(unsigned char *receiver,unsigned char *transform)
{
    unsigned char *a=0,*b=0;
    return cup_rt_typeof(transform)==CUP_NATIVE_TRANSFORM &&
        cup_u_read_component_gameobject(receiver,&a) &&
        cup_u_read_component_gameobject(transform,&b) && a==b;
}

static int valid_layout(const CupBootRendererSetupLayout *l)
{
    return l && l->renderer_bytes>=8u &&
        l->camera_prefab_offset<=l->renderer_bytes-4u && l->renderer_camera_offset<=l->renderer_bytes-4u &&
        l->camera_prefab_offset!=l->renderer_camera_offset &&
        !((l->camera_prefab_offset|l->renderer_camera_offset)&3u);
}

static unsigned char *bound_camera(const CupBootRendererSetupLayout *l,unsigned char *renderer)
{
    if (!valid_layout(l) || !cup_rt_matches_payload(renderer,CUP_BOOT_RENDERER,l->renderer_bytes) ||
        !registered(renderer,CUP_BOOT_RENDERER)) return 0;
    unsigned char *camera=read_ref(renderer+l->renderer_camera_offset);
    return camera!=read_ref(renderer+l->camera_prefab_offset) &&
        registered(camera,CUP_BOOT_RENDERER_CAMERA)?camera:0;
}

int cup_boot_renderer_live_camera(const CupBootRendererAwakeState *state,
    const CupBootRendererSetupLayout *layout,unsigned char **out)
{
    const uint32_t g=cup_rt_generation();
    if (!state || !out || !g || state->generation!=g || !state->camera ||
        bound_camera(layout,state->instance)!=state->camera) return 0;
    *out=state->camera;
    return 1;
}

static int setup(const CupBootRendererSetupLayout *l,
    const CupBootRendererSetupServices *s,unsigned char *receiver,unsigned char **used)
{
    const uint32_t g=cup_rt_generation();
    if (!g || !s || !s->instantiate || !s->transform || !s->set_parent_one ||
        !s->reset_local_transforms || !valid_layout(l) ||
        !cup_rt_matches_payload(receiver,CUP_BOOT_RENDERER,l->renderer_bytes) ||
        !registered(receiver,CUP_BOOT_RENDERER)) return 0;
    unsigned char *prefab=read_ref(receiver+l->camera_prefab_offset),*cloned=0;
    /* A source asset Component has an arena identity before its clone is live. */
    if (cup_rt_typeof(prefab)!=CUP_BOOT_RENDERER_CAMERA ||
        s->instantiate(s->context,prefab,&cloned)!=1 || g!=cup_rt_generation() ||
        cloned==prefab || !registered(cloned,CUP_BOOT_RENDERER_CAMERA) ||
        !registered(receiver,CUP_BOOT_RENDERER) ||
        !cup_rt_store_ref(receiver+l->renderer_camera_offset,cloned,CUP_BOOT_RENDERER_CAMERA)) return 0;
    unsigned char *child=0,*parent=0;
    if (s->transform(s->context,cloned,1u,&child)!=1 || g!=cup_rt_generation() ||
        !own_transform(cloned,child) ||
        s->transform(s->context,receiver,0u,&parent)!=1 || g!=cup_rt_generation() ||
        !own_transform(receiver,parent) ||
        s->set_parent_one(s->context,child,parent)!=1 || g!=cup_rt_generation() ||
        !registered(receiver,CUP_BOOT_RENDERER)) return 0;
    /* Unity SetParent can synchronously run callbacks. The original reloads
       the field before its last getter, rather than relying on the old local. */
    cloned=read_ref(receiver+l->renderer_camera_offset);
    child=0;
    const int ok=registered(cloned,CUP_BOOT_RENDERER_CAMERA) &&
        s->transform(s->context,cloned,1u,&child)==1 && g==cup_rt_generation() &&
        own_transform(cloned,child) &&
        s->reset_local_transforms(s->context,child)==1 && g==cup_rt_generation();
    if (ok && used) *used=cloned;
    return ok;
}

int cup_boot_renderer_setup_original(const CupBootRendererSetupLayout *l,
                                     const CupBootRendererSetupServices *s,unsigned char *receiver)
{
    return setup(l,s,receiver,0);
}

int cup_boot_renderer_awake_original(CupBootRendererAwakeState *state,
    const CupBootRendererSetupLayout *l,const CupBootRendererAwakeServices *s,
    unsigned char *receiver)
{
    const uint32_t g=cup_rt_generation();
    if (!g || !state || !s || !s->base_awake || !s->schedule_destroy || !s->setup || !l ||
        !cup_rt_matches_payload(receiver,CUP_BOOT_RENDERER,l->renderer_bytes) ||
        !registered(receiver,CUP_BOOT_RENDERER)) return 0;
    if (state->generation!=g) {
        state->generation=g;
        state->instance=state->camera=0;
    }
    if (s->base_awake(s->context,receiver)!=1 || g!=cup_rt_generation() || state->generation!=g ||
        !registered(receiver,CUP_BOOT_RENDERER)) return 0;
    unsigned char *previous=state->instance;
    if (previous && !cup_u_is_known_component(previous,CUP_BOOT_RENDERER)) return 0;
    if (!cup_u_equal(previous,0)) {
        unsigned char *owner=0;
        return cup_u_read_component_gameobject(receiver,&owner) &&
               s->schedule_destroy(s->context,owner)==1 && g==cup_rt_generation() &&
               state->generation==g;
    }
    state->instance=receiver;
    state->camera=0;
    unsigned char *used=0;
    if (!setup(l,s->setup,receiver,&used) ||
        state->generation!=g) return 0;
    if (state->instance==receiver && bound_camera(l,receiver)==used) state->camera=used;
    /* Do not turn an otherwise successful original Awake into a failure
       if callbacks retired or rewrote the camera. Rendering cannot use it. */
    return 1;
}

int cup_boot_renderer_base_awake(void *context,unsigned char *receiver)
{
    (void)context;
    return registered(receiver,CUP_BOOT_RENDERER) &&
        cup_u_set_monobehaviour_use_gui_layout(receiver,0u);
}

int cup_boot_renderer_transform_cached(const CupBootRendererCacheLayout *layout,
    unsigned char *receiver,uint32_t virtual_call,unsigned char **out)
{
    /* Verified original call sites: the direct renderer call and the camera's
       callvirt both use the same nonvirtual AbstractMonoBehaviour.get_transform. */
    if (!layout || !out || virtual_call>1u || layout->prefix_bytes<5u ||
        layout->transform_offset>layout->prefix_bytes-4u || layout->transform_offset%4u ||
        layout->cached_offset>=layout->prefix_bytes ||
        (layout->cached_offset>=layout->transform_offset &&
         layout->cached_offset-layout->transform_offset<4u)) return 0;
    const uint32_t tag=virtual_call?CUP_BOOT_RENDERER_CAMERA:CUP_BOOT_RENDERER;
    uint32_t bytes=0;
    if (!registered(receiver,tag) || !cup_rt_read_payload_size(receiver,tag,&bytes) ||
        bytes<layout->prefix_bytes) return 0;
    unsigned char *slot=receiver+layout->transform_offset;
    unsigned char *cached=receiver+layout->cached_offset;
    unsigned char *t=0;
    if (!*cached) {
        t=cup_u_get_unique_exact_component(receiver,CUP_NATIVE_TRANSFORM);
        if (!t || !own_transform(receiver,t) ||
            !cup_rt_store_ref(slot,t,CUP_NATIVE_TRANSFORM)) return 0;
        *cached=1u;
    } else {
        /* The original flag is tested as a Boolean. No refresh when true,
           including an already cached CLR reference to a Unity tombstone. */
        t=read_ref(slot);
        if (t && !cup_u_is_known_component(t,CUP_NATIVE_TRANSFORM)) return 0;
    }
    *out=t;
    return 1;
}
