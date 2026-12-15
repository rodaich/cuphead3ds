#include "cuphead_opening_camera_forest.h"
#include "cuphead_boot_renderer_setup.h"
#include "cuphead_first_start_fx.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

static int matches(const unsigned char *object,uint32_t tag,const unsigned char *expected)
{
    unsigned char *owner=0;
    return expected && cup_rt_typeof(expected)==CUP_NATIVE_GAMEOBJECT &&
        cup_rt_typeof(object)==tag && cup_u_read_component_gameobject(object,&owner) && owner==expected;
}

int cup_opening_camera_forest_hydrate(const CupOpeningCameraForestPlan *p,uint32_t g,
    unsigned char *const *owners,uint32_t n,unsigned char *const *components,uint32_t count,
    CupOpeningCameraComponents *out)
{
    if (!p || !g || g!=cup_rt_generation() || !owners || !components || !out ||
        n!=p->owner_count || !n || n>1024u || count!=p->component_count || count>4096u ||
        p->renderer_camera>=count || p->camera>=count || p->effect>=count ||
        !p->ancestors || !p->ancestor_count || p->ancestor_count>n) return 0;
    unsigned char *parent=0,*owner=0;
    for (uint32_t i=0;i<p->ancestor_count;++i) {
        const CupOpeningCameraAncestor *row=p->ancestors+i;
        if (row->owner>=n || (i?row[-1].owner>=row->owner:row->owner!=0u) ||
            row->transform>=count) return 0;
        owner=owners[row->owner];
        unsigned char *node=components[row->transform],*actual=0;
        if (!matches(node,CUP_NATIVE_TRANSFORM,owner) ||
            !cup_u_read_transform_parent(node,CUP_NATIVE_TRANSFORM,&actual) || actual!=parent) return 0;
        parent=node;
    }
    unsigned char *wrapper=components[p->renderer_camera],*camera=components[p->camera],
                  *effect=components[p->effect];
    CupCameraAuthoredState already;
    if (!matches(wrapper,CUP_BOOT_RENDERER_CAMERA,owners[0]) ||
        !matches(camera,CUP_NATIVE_CAMERA,owner) || !matches(effect,CUP_START_FX_COMPONENT,owner) ||
        cup_u_read_camera_state(camera,&already) || !cup_u_publish_camera_state(camera,&p->state)) return 0;
    out->renderer_camera=wrapper;
    out->camera=camera;
    out->effect=effect;
    return 1;
}
