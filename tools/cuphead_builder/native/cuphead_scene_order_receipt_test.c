#include "cuphead_scene_order_receipt.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

static _Alignas(8) unsigned char arena[8192], next[8192];
static CupSceneComponentRow rows[3];
static const unsigned char *original[2],*reversed[2];
static CupObservedSceneQuery observed[2];

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    for (uint32_t i=0;i<3;++i) {
        unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
        unsigned char *transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
        unsigned char *script=cup_rt_new(0x02000491u,4);
        if (!cup_u_register(owner,owner) || !cup_u_register(transform,owner) ||
            !cup_u_register(script,owner) || !cup_u_publish_transform_parent(transform,0,CUP_NATIVE_TRANSFORM) ||
            !cup_u_publish_gameobject_active_self(owner,i!=1))
            return 2;
        rows[i].component=script;rows[i].transform=transform;rows[i].loaded_scene_instance=1;
    }
    original[0]=rows[2].component;original[1]=rows[0].component;
    reversed[0]=rows[0].component;reversed[1]=rows[2].component;
    observed[0].ordered_active=original;observed[0].count=2;
    observed[1].ordered_active=reversed;observed[1].count=2;
    CupObservedSceneQueries bound={cup_rt_generation(),1,observed};
    uint32_t order[3]={13,14,15};
    if (!cup_scene_order_from_observations(rows,3,order,&bound) ||
        order[0]!=2 || order[1]!=0 || order[2]!=1) return 3;
    bound.query_count=2;order[0]=41;
    if (cup_scene_order_from_observations(rows,3,order,&bound) || order[0]!=41) return 4;
    bound.query_count=1;rows[0].excluded_by_dontsave=1;
    if (cup_scene_order_from_observations(rows,3,order,&bound) || order[0]!=41) return 5;
    observed[0].count=1;
    if (!cup_scene_order_from_observations(rows,3,order,&bound) || order[0]!=2 ||
        !cup_rt_bind_arena(next,sizeof next) || cup_scene_order_from_observations(rows,3,order,&bound))
        return 6;
    return 0;
}
