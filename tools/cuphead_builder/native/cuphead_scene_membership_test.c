#include "cuphead_scene_membership.h"
#include "cuphead_scene_destination_world.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

#define ACTOR 0x02000a1du
#define ARRAY 0x02d00001u
static _Alignas(8) unsigned char arena[8192], next[8192], materialized[8192];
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
        indices[i]=mode==2 ? 0 : mode==3 && count==2 ?
            (rows[0].component==actor1 ? i : 1-i) : count-1-i;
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

static int test_load(void *context,uint32_t index,uint32_t *handle)
{
    if (context || index!=37)
        return 0;
    *handle=77;
    return 1;
}
/* This fixture exercises publication while a request is pending; it does
 * not poll these callbacks or substitute for a production loader. */
static int no_poll(void *context,uint32_t handle,uint32_t *out)
{ (void)context; (void)handle; (void)out; return 0; }
static int no_count(void *context,int32_t *out)
{ (void)context; (void)out; return 0; }
static int no_progress(void *context,uint32_t value)
{ (void)context; (void)value; return 0; }
static int no_done(void *context)
{ (void)context; return 0; }

/* Scale-only fixture: no authored Cuphead objects or query order. */
static int make_fixture_tree(CupSceneMembershipComponent *rows,uint32_t count,
    unsigned char **root,unsigned char **owner)
{
    unsigned char *component;
    if (count<2u || !make_owner(root,&component,0,1) ||
        !cup_u_read_component_gameobject(*root,owner))
        return 0;
    rows[0]=(CupSceneMembershipComponent){*root,*root,0};
    rows[1]=(CupSceneMembershipComponent){component,*root,0};
    for (uint32_t i=2;i<count;++i) {
        component=cup_rt_new(ACTOR,4);
        if (!component || !cup_u_register(component,*owner))
            return 0;
        rows[i]=(CupSceneMembershipComponent){component,*root,0};
    }
    return 1;
}

static int verify_persistent_boot_size(void)
{
    static _Alignas(8) unsigned char storage[16384];
    static CupSceneMembershipComponent startup[207],stage[153];
    unsigned char *start_root,*start_owner,*stage_root,*stage_owner;
    if (!cup_rt_bind_arena(storage,sizeof storage) ||
        !make_fixture_tree(startup,207,&start_root,&start_owner) ||
        !make_fixture_tree(stage,153,&stage_root,&stage_owner))
        return 0;
    generation=cup_rt_generation();
    CupSceneWorldRoot first={start_root,startup,207},next_world={stage_root,stage,153};
    if (!cup_u_scene_membership_publish_world(generation,&first,1,order_scene,&calls) ||
        !cup_u_scene_membership_mark_persistent(generation,start_owner) ||
        !cup_u_scene_membership_replace_world(generation,cup_u_scene_membership_world_revision(generation),
                                               &next_world,1,order_scene,&calls))
        return 0;
    unsigned char *output=0;
    uint32_t count=0;
    return cup_u_scene_membership_copy_roots(generation,&output,1,&count) && count==1 &&
           output==stage_owner && cup_u_scene_membership_is_persistent(generation,start_owner) &&
           cup_u_scene_contains_live(generation,startup[206].component,ACTOR,start_root) &&
           cup_u_scene_contains_live(generation,stage[152].component,ACTOR,stage_root);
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
        || !array_element(out,0,actor2) || !array_element(out,1,actor1)
        || !cup_u_find_first_active_component(accepts,ARRAY,&out) || out!=actor2
        || !cup_u_find_first_active_component(none,ARRAY,&out) || out)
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
    if (!cup_rt_bind_arena(materialized,sizeof materialized))
        return 11;
    generation=cup_rt_generation();
    if (!make_owner(&root1,&actor1,0,1) || !make_owner(&root2,&actor2,0,1)
        || !cup_u_bind_scene_enumerator(cup_u_scene_membership_enumerate,0))
        return 12;
    batch[0]=(CupSceneMembershipComponent){root1,root1,0};
    batch[1]=(CupSceneMembershipComponent){actor1,root1,0};
    other[0]=(CupSceneMembershipComponent){root2,root2,0};
    other[1]=(CupSceneMembershipComponent){actor2,root1,0};
    CupSceneWorldRoot roots[]={{root1,batch,2},{root2,other,2}};
    CupMaterializedSceneWorld world={generation,37,77,roots,2,order_scene,&calls};
    static const uint16_t digits[]={97,98};
    CupVerifiedSceneHandoff authored={4,9,37,digits,2};
    unsigned char *scene_name=cup_rt_intern_string(digits,2);
    static CupSceneDestinationAsync op;
    const CupSceneDestinationBackend backend={0,test_load,no_poll,no_count,no_poll,no_progress,no_done};
    if (!scene_name || cup_scene_destination_publish_world(&op,&world)
        || cup_scene_destination_start(&op,&backend,&authored,0x240094,4,9,scene_name)
        || !cup_scene_destination_start(&op,&backend,&authored,0x240222,4,9,scene_name)
        || cup_scene_destination_publish_world(&op,&world)
        || cup_u_scene_membership_remove(generation,root1)
        || cup_u_find_active_components(accepts,ARRAY,&out))
        return 13;
    other[1].transform=root2;
    roots[1]=roots[0];
    if (cup_scene_destination_publish_world(&op,&world))
        return 14;
    roots[1]=(CupSceneWorldRoot){root2,other,2};
    world.build_index=38;
    if (cup_scene_destination_publish_world(&op,&world))
        return 15;
    world.build_index=37;
    world.loader_handle=78;
    if (cup_scene_destination_publish_world(&op,&world))
        return 16;
    world.loader_handle=77;
    unsigned char *games[2];
    if (!cup_u_read_component_gameobject(root1,&games[0]) ||
        !cup_u_read_component_gameobject(root2,&games[1]))
        return 17;
    static const CupPrefabOwnerSpec owner_plan[2]={
        {4,UINT32_MAX,1,CUP_U_TRANSFORM_PLAIN,0,{{0,0,0},{0,0,0,0x3f800000},{0x3f800000,0x3f800000,0x3f800000}}},
        {4,UINT32_MAX,1,CUP_U_TRANSFORM_PLAIN,0,{{0,0,0},{0,0,0,0x3f800000},{0x3f800000,0x3f800000,0x3f800000}}}
    };
    static const CupPrefabComponentSpec components_plan[]={
        {0,CUP_NATIVE_TRANSFORM,4},{0,ACTOR,4},{1,CUP_NATIVE_TRANSFORM,4},{1,ACTOR,4}
    };
    const CupSceneForestContract contract={37,2,2,4,owner_plan,components_plan};
    unsigned char *components[]={root1,actor2,root2,actor1};
    const uint8_t exclusion[]={0,0,0,0};
    uint32_t slots[]={0,0};
    CupVerifiedSceneForestInstance instance={generation,77,2,4,games,components,0,order_scene,&calls,slots,2};
    if (cup_scene_destination_publish_forest(&op,&contract,&instance) || op.world_published)
        return 18;
    instance.excluded_by_dontsave=exclusion;
    if (cup_scene_destination_publish_forest(&op,&contract,&instance) || op.world_published)
        return 19;
    components[1]=actor1;components[3]=actor2;
    if (cup_scene_destination_publish_forest(&op,&contract,&instance) || op.world_published)
        return 20;
    slots[0]=2;
    if (cup_scene_destination_publish_forest(&op,&contract,&instance) || op.world_published)
        return 21;
    slots[0]=1;
    mode=3; /* Explicit observed query order differs from the root order. */
    if (!cup_scene_destination_publish_forest(&op,&contract,&instance)
        || cup_scene_destination_publish_world(&op,&world)
        || !cup_u_find_active_components(accepts,ARRAY,&out)
        || !cup_rt_read_mapped_array_count(out,ARRAY,4,0,&n) || n!=2
        || !array_element(out,0,actor1) || !array_element(out,1,actor2))
        return 16;
    unsigned char *output_roots[2]={0,0};
    uint32_t output_count=99;
    if (cup_u_scene_membership_copy_roots(generation+1,output_roots,2,&output_count)
        || cup_u_scene_membership_copy_roots(generation,output_roots,1,&output_count)
        || output_count!=99 || output_roots[0] || output_roots[1]
        || !cup_u_scene_membership_copy_roots(generation,output_roots,2,&output_count)
        || output_count!=2 || output_roots[0]!=games[1] || output_roots[1]!=games[0])
        return 22;
    const uint32_t original_revision=cup_u_scene_membership_world_revision(generation);
    unsigned char *destination,*destination_actor,*destination_go;
    if (!original_revision || !cup_u_scene_membership_mark_persistent(generation,games[0]) ||
        !cup_u_scene_membership_mark_persistent(generation,games[0]) ||
        cup_u_scene_membership_remove(generation,root1) ||
        !cup_u_scene_membership_copy_roots(generation,output_roots,2,&output_count) ||
        output_count!=1 || output_roots[0]!=games[1] ||
        !make_owner(&destination,&destination_actor,0,1) ||
        !cup_u_read_component_gameobject(destination,&destination_go))
        return 23;
    const uint32_t revision=cup_u_scene_membership_world_revision(generation);
    CupSceneMembershipComponent new_members[]={{destination,destination,0},{destination_actor,destination,0}};
    CupSceneWorldRoot new_root={destination,new_members,2};
    CupMaterializedSceneWorld handoff={generation,37,77,&new_root,1,order_scene,&calls};
    static CupSceneDestinationAsync transition;
    if (revision!=original_revision+1 ||
        !cup_scene_destination_start(&transition,&backend,&authored,0x240222,4,9,scene_name) ||
        transition.source_world_revision!=revision ||
        cup_scene_destination_publish_world(&transition,&handoff) || transition.world_published)
        return 24;
    if (!cup_u_finalize_destroy(root2) || !cup_u_finalize_destroy(actor2) ||
        cup_scene_destination_publish_world(&transition,&handoff) ||
        !cup_u_finalize_destroy(games[1]) ||
        cup_u_scene_membership_replace_world(generation,original_revision,&new_root,1,order_scene,&calls))
        return 25;
    new_members[1].transform=root1;
    if (cup_scene_destination_publish_world(&transition,&handoff) || transition.world_published ||
        cup_u_scene_membership_world_revision(generation)!=revision)
        return 26;
    new_members[1].transform=destination;
    if (!cup_scene_destination_publish_world(&transition,&handoff) ||
        cup_scene_destination_publish_world(&transition,&handoff) ||
        cup_u_scene_membership_world_revision(generation)!=revision+1 ||
        !cup_u_scene_membership_copy_roots(generation,output_roots,2,&output_count) ||
        output_count!=1 || output_roots[0]!=destination_go ||
        !cup_u_scene_contains_live(generation,actor1,ACTOR,root1) ||
        cup_u_scene_contains_live(generation,actor2,ACTOR,root2) ||
        !cup_u_find_active_components(accepts,ARRAY,&out) ||
        !cup_rt_read_mapped_array_count(out,ARRAY,4,0,&n) || n!=2 ||
        !array_element(out,0,actor1) || !array_element(out,1,destination_actor))
        return 27;
    /* Unity Instantiate adds a root whose order we have not observed.
       DontDestroyOnLoad removes it from this scene again; the preexisting
       scene's authoritative root order must become readable unchanged. */
    unsigned char *clone_root,*clone_component,*clone_owner;
    if (!make_owner(&clone_root,&clone_component,0,1) ||
        !cup_u_read_component_gameobject(clone_root,&clone_owner))
        return 28;
    CupSceneMembershipComponent clone[]={{clone_root,clone_root,0},{clone_component,clone_root,0}};
    output_count=99;
    if (!cup_u_scene_membership_admit(generation,clone_root,clone,2) ||
        !cup_u_scene_contains_live(generation,clone_component,ACTOR,clone_root) ||
        cup_u_scene_membership_copy_roots(generation,output_roots,2,&output_count) ||
        output_count!=99 || output_roots[0]!=destination_go ||
        !cup_u_scene_membership_mark_persistent(generation,clone_owner) ||
        !cup_u_scene_membership_copy_roots(generation,output_roots,2,&output_count) ||
        output_count!=1 || output_roots[0]!=destination_go ||
        !cup_u_scene_membership_is_persistent(generation,clone_owner))
        return 29;
    /* Removing a different unobserved root also restores readability
       without assigning it an invented position in the receipt. */
    unsigned char *leaf,*leaf_actor;
    if (!make_owner(&leaf,&leaf_actor,0,1)) return 30;
    CupSceneMembershipComponent transient[]={{leaf,leaf,0},{leaf_actor,leaf,0}};
    if (!cup_u_scene_membership_admit(generation,leaf,transient,2) ||
        cup_u_scene_membership_copy_roots(generation,output_roots,2,&output_count) ||
        !cup_u_scene_membership_remove(generation,leaf) ||
        !cup_u_scene_membership_copy_roots(generation,output_roots,2,&output_count) ||
        output_count!=1 || output_roots[0]!=destination_go)
        return 31;
    if (!verify_persistent_boot_size())
        return 32;
    return 0;
}
