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

int cup_boot_renderer_setup_original(const CupBootRendererSetupLayout *l,
                                     const CupBootRendererSetupServices *s,unsigned char *receiver)
{
    const uint32_t g=cup_rt_generation();
    if (!g || !s || !s->instantiate || !s->transform || !s->set_parent_one ||
        !s->reset_local_transforms || !l || l->renderer_bytes<8u ||
        l->camera_prefab_offset>l->renderer_bytes-4u || l->renderer_camera_offset>l->renderer_bytes-4u ||
        l->camera_prefab_offset==l->renderer_camera_offset ||
        ((l->camera_prefab_offset|l->renderer_camera_offset)&3u) ||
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
    return registered(cloned,CUP_BOOT_RENDERER_CAMERA) &&
        s->transform(s->context,cloned,1u,&child)==1 && g==cup_rt_generation() &&
        own_transform(cloned,child) &&
        s->reset_local_transforms(s->context,child)==1 && g==cup_rt_generation();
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
        state->instance=0;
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
    return cup_boot_renderer_setup_original(l,s->setup,receiver) && state->generation==g;
}
