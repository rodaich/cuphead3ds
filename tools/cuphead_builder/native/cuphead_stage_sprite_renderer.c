#include "cuphead_stage_sprite_renderer.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

static int busy;

static int same_owner(const unsigned char *owner,const unsigned char *renderer)
{
    unsigned char *seen=0;
    return owner && cup_u_read_component_gameobject(renderer,&seen) && seen==owner;
}

int cup_u_stage_publish_renderer(uint32_t generation,
    const unsigned char *owner,unsigned char *renderer,CupRenderObjectKey expected,
    const CupSpriteAuthoredLinks *authored,const CupSpriteRendererAppearance *appearance,
    CupResolveRenderAsset resolve,void *context,CupBoundSpriteLinks *out)
{
    CupSpriteRendererAppearance existing;
    if (busy || !generation || generation!=cup_rt_generation() || !out ||
        out->generation==generation || !appearance || !same_owner(owner,renderer) ||
        cup_u_read_sprite_renderer_appearance(renderer,&existing))
        return 0;
    const uint32_t checkpoint=cup_rt_allocation_checkpoint();
    CupBoundSpriteLinks next;
    next.generation=0;
    busy=1;
    const int ready=cup_u_bind_sprite_links(&next,renderer,expected,authored,resolve,context);
    busy=0;
    if (!ready || generation!=cup_rt_generation() || checkpoint!=cup_rt_allocation_checkpoint() ||
        out->generation==generation || !same_owner(owner,renderer) ||
        cup_u_read_sprite_renderer_appearance(renderer,&existing) ||
        !cup_u_publish_sprite_renderer_appearance(renderer,appearance))
        return 0;
    /* Explicit assignment avoids introducing a freestanding memcpy call. */
    out->renderer=next.renderer;
    out->renderer_source=next.renderer_source;
    out->sprite=next.sprite;
    out->material_count=next.material_count;
    for (uint32_t i=0;i<next.material_count;++i)
        out->materials[i]=next.materials[i];
    out->generation=generation;
    return 1;
}
