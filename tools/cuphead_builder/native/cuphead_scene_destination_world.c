#include "cuphead_scene_destination_world.h"
#include "cuphead_object_arena.h"
#include "cuphead_first_start.h"
#include "cuphead_unity_create.h"

int cup_scene_destination_publish_world(CupSceneDestinationAsync *op,
    const CupMaterializedSceneWorld *world)
{
    if (!world || !cup_scene_destination_accepts_world(op,world->generation,
                                                       world->build_index,world->loader_handle))
        return 0;
    const int published=op->source_world_revision ?
        cup_u_scene_membership_replace_world(world->generation,op->source_world_revision,
            world->roots,world->root_count,world->order,world->order_context) :
        cup_u_scene_membership_publish_world(world->generation,world->roots,world->root_count,
            world->order,world->order_context);
    if (!published)
        return 0;
    op->world_published=1;
    return 1;
}


static int publish_forest(CupSceneDestinationAsync *op,
    const CupSceneForestContract *p,const CupVerifiedSceneForestInstance *live,
    uint32_t receiver_index,unsigned char **receiver_out)
{
    enum { CAPACITY=256 };
    if (!p || !live || !p->owners || !p->components || !live->owners || !live->components ||
        !live->excluded_by_dontsave || !live->order || !live->observed_root_slots ||
        live->observed_root_count!=p->root_count ||
        !p->root_count || p->root_count>p->owner_count || p->owner_count>p->component_count ||
        p->component_count>CAPACITY || p->owner_count!=live->owner_count ||
        p->component_count!=live->component_count)
        return 0;
    if (op) {
        if (!cup_scene_destination_accepts_world(op,live->generation,p->build_index,live->loader_handle))
            return 0;
    } else if (p->build_index || live->loader_handle || !receiver_out ||
               receiver_index>=p->component_count || !live->generation ||
               live->generation!=cup_rt_generation() ||
               cup_u_scene_membership_world_revision(live->generation)) {
        return 0;
    }
    unsigned char *transforms[CAPACITY];
    uint16_t owner_root[CAPACITY];
    CupSceneWorldRoot roots[CAPACITY];
    CupSceneMembershipComponent rows[CAPACITY];
    uint32_t root_count=0;
    for (uint32_t i=0;i<p->owner_count;++i) {
        unsigned char *game=live->owners[i], *parent=0;
        const CupPrefabOwnerSpec *src=&p->owners[i];
        const uint32_t expected=src->parent_owner_index;
        if ((expected!=UINT32_MAX && expected>=i) ||
            !cup_rt_matches_payload(game,CUP_NATIVE_GAMEOBJECT,src->payload_bytes) ||
            !cup_u_is_registered_gameobject(game,CUP_NATIVE_GAMEOBJECT))
            return 0;
        transforms[i]=cup_u_get_transform(game,CUP_NATIVE_TRANSFORM);
        if (!cup_u_read_transform_parent(transforms[i],CUP_NATIVE_TRANSFORM,&parent) ||
            parent!=(expected==UINT32_MAX?0:transforms[expected]))
            return 0;
        if (expected==UINT32_MAX) {
            if (root_count>=p->root_count)
                return 0;
            owner_root[i]=(uint16_t)root_count;
            roots[root_count].root=transforms[i];
            roots[root_count].components=0;
            roots[root_count].count=0;
            ++root_count;
        } else {
            owner_root[i]=owner_root[expected];
            if (owner_root[i]!=root_count-1u)
                return 0; /* Verified plan must group each parent-first tree. */
        }
    }
    if (root_count!=p->root_count)
        return 0;
    uint32_t previous=0;
    unsigned char *receiver=0;
    for (uint32_t i=0;i<p->component_count;++i) {
        const CupPrefabComponentSpec *src=&p->components[i];
        uint32_t oi=src->owner_index;
        unsigned char *component=live->components[i],*owner=0;
        if (oi>=p->owner_count || (i && oi<previous) ||
            !cup_rt_matches_payload(component,src->exact_native_tag,src->payload_bytes) ||
            !cup_u_read_component_gameobject(component,&owner) || owner!=live->owners[oi] ||
            live->excluded_by_dontsave[i]>1u ||
            (src->exact_native_tag==CUP_NATIVE_TRANSFORM && component!=transforms[oi]))
            return 0;
        if (!op && (i==receiver_index || src->exact_native_tag==CUP_FIRST_START_RECEIVER)) {
            uint32_t active=0;
            if (i!=receiver_index || src->exact_native_tag!=CUP_FIRST_START_RECEIVER ||
                !cup_u_read_transform_owner_active_in_hierarchy(transforms[oi],CUP_NATIVE_TRANSFORM,&active) ||
                active!=1u)
                return 0;
            receiver=component;
        }
        previous=oi;
        rows[i].component=component;
        rows[i].transform=transforms[oi];
        rows[i].excluded_by_dontsave=live->excluded_by_dontsave[i];
        CupSceneWorldRoot *root=&roots[owner_root[oi]];
        if (!root->count)
            root->components=rows+i;
        ++root->count;
    }
    /* Preflight the Unity order separately; component query order is not
     * root order. Reject a missing, repeated or foreign source slot. */
    CupSceneWorldRoot ordered_roots[CAPACITY];
    for (uint32_t i=0;i<root_count;++i) {
        uint32_t j=live->observed_root_slots[i];
        if (j>=root_count)
            return 0;
        for (uint32_t k=0;k<i;++k)
            if (live->observed_root_slots[k]==j)
                return 0;
        ordered_roots[i]=roots[j];
    }
    const CupMaterializedSceneWorld receipt={live->generation,p->build_index,live->loader_handle,
                                             ordered_roots,root_count,live->order,live->order_context};
    if (op)
        return cup_scene_destination_publish_world(op,&receipt);
    if (!receiver || !cup_u_scene_membership_publish_world(live->generation,ordered_roots,
                                                          root_count,live->order,live->order_context))
        return 0;
    *receiver_out=receiver;
    return 1;
}

int cup_scene_destination_publish_forest(CupSceneDestinationAsync *op,
    const CupSceneForestContract *p,const CupVerifiedSceneForestInstance *live)
{
    return op && publish_forest(op,p,live,UINT32_MAX,0);
}

int cup_scene_boot_publish_forest(const CupSceneForestContract *p,
    const CupVerifiedSceneForestInstance *live,uint32_t receiver_index,unsigned char **receiver_out)
{
    return publish_forest(0,p,live,receiver_index,receiver_out);
}
