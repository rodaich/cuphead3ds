#include "cuphead_scene_destination_world.h"

int cup_scene_destination_publish_world(const CupSceneDestinationAsync *op,
    const CupMaterializedSceneWorld *world)
{
    return world && cup_scene_destination_accepts_world(op,world->generation,
                                                       world->build_index,world->loader_handle)
        && cup_u_scene_membership_publish_world(world->generation,world->roots,world->root_count,
                                                world->order,world->order_context);
}
