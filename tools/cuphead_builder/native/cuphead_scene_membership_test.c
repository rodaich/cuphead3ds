#include "cuphead_scene_membership.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

#define ACTOR 0x02000a1du
#define ARRAY 0x02d00001u
static _Alignas(8) unsigned char arena[8192], next[8192];
static uint32_t generation, mode, calls;
static unsigned char *root1, *root2, *child, *actor1, *actor2, *inactive;

static int accepts(uint32_t tag) { return tag==ACTOR; }
static int none(uint32_t tag) { (void)tag; return 0; }

static int order_scene(const CupSceneComponentRow *rows, uint32_t count,
    uint32_t *indices, void *context)
{
    if (context!=&calls || cup_u_scene_membership_remove(generation,root1))
        return 0;
    ++calls;
    if (mode==1)
        return 0;
    for (uint32_t i=0; i<count; ++i)
        indices[i]=mode==2 ? 0 : count-1-i;
    if (count && rows[0].component!=actor1 && rows[0].component!=actor2)
        return 0;
    return 1;
}

static int make_owner(unsigned char **t, unsigned char **component,
    unsigned char *parent, uint32_t active)
{
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    *t=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    *component=cup_rt_new(ACTOR,4);
    return go && *t && *component && cup_u_register(go,go)
        && cup_u_register(*t,go) && cup_u_register(*component,go)
        && cup_u_publish_transform_parent(*t,parent,CUP_NATIVE_TRANSFORM)
        && cup_u_publish_gameobject_active_self(go,active);
}

static int array_element(unsigned char *array, uint32_t i, const unsigned char *p)
{
    const unsigned char *slot=cup_rt_array_reference_slot(array,ARRAY,i);
    uint32_t value=0;
    if (!slot)
        return 0;
    for (unsigned j=0;j<4;++j)
        value|=(uint32_t)slot[j]<<(8u*j);
    return value==(uintptr_t)p;
}

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena))
        return 1;
    generation=cup_rt_generation();
    if (!make_owner(&root1,&actor1,0,1) || !make_owner(&child,&inactive,root1,0)
        || !make_owner(&root2,&actor2,0,1)
        || !cup_u_scene_membership_open(generation,order_scene,&calls)
        || cup_u_scene_membership_open(generation,order_scene,&calls)
        || !cup_u_bind_scene_enumerator(cup_u_scene_membership_enumerate,0))
        return 2;
    static CupSceneMembershipComponent batch[4], other[2];
    batch[0]=(CupSceneMembershipComponent){root1,root1,0};
    batch[1]=(CupSceneMembershipComponent){actor1,root1,0};
    batch[2]=(CupSceneMembershipComponent){child,child,0};
    batch[3]=(CupSceneMembershipComponent){inactive,child,0};
    other[0]=(CupSceneMembershipComponent){root2,root2,0};
    other[1]=(CupSceneMembershipComponent){actor2,root2,0};
    unsigned char *out=actor1;
    batch[2]=batch[3]; /* Child owner without its Transform in the batch. */
    if (cup_u_scene_membership_admit(generation,root1,batch,3)
        || cup_u_scene_membership_remove(generation,root1))
        return 3;
    batch[2]=(CupSceneMembershipComponent){child,child,0};
    batch[3].transform=root2;
    if (cup_u_scene_membership_admit(generation,root1,batch,4)
        || cup_u_scene_membership_remove(generation,root1))
        return 4;
    batch[3].transform=child;
    if (!cup_u_scene_membership_admit(generation,root1,batch,4)
        || !cup_u_scene_membership_admit(generation,root2,other,2)
        || cup_u_scene_membership_admit(generation,root2,other,2)
        || cup_u_find_active_components(accepts,ARRAY,&out) || out!=actor1
        || !cup_u_scene_membership_set_complete(generation,1))
        return 5;
    mode=1;
    if (cup_u_find_active_components(accepts,ARRAY,&out) || out!=actor1)
        return 6;
    mode=2;
    if (cup_u_find_active_components(accepts,ARRAY,&out) || out!=actor1)
        return 7;
    mode=0;
    uint32_t n=0;
    if (!cup_u_find_active_components(accepts,ARRAY,&out)
        || !cup_rt_read_mapped_array_count(out,ARRAY,4,0,&n) || n!=2
        || !array_element(out,0,actor2) || !array_element(out,1,actor1))
        return 8;
    if (!cup_u_finalize_destroy(actor1)
        || cup_u_find_active_components(accepts,ARRAY,&out)
        || !cup_u_scene_membership_remove(generation,root1)
        || !cup_u_find_active_components(accepts,ARRAY,&out)
        || !cup_rt_read_mapped_array_count(out,ARRAY,4,0,&n) || n!=1
        || !array_element(out,0,actor2)
        || !cup_u_find_active_components(none,ARRAY,&out)
        || !cup_rt_read_mapped_array_count(out,ARRAY,4,0,&n) || n!=0)
        return 9;
    if (!cup_rt_bind_arena(next,sizeof next)
        || cup_u_find_active_components(accepts,ARRAY,&out)
        || !cup_u_scene_membership_open(cup_rt_generation(),0,0)
        || !cup_u_scene_membership_set_complete(cup_rt_generation(),1)
        || !cup_u_bind_scene_enumerator(cup_u_scene_membership_enumerate,0)
        || cup_u_find_active_components(accepts,ARRAY,&out))
        return 10;
    return 0;
}
