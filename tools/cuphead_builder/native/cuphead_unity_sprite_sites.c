#include "cuphead_unity_sprite_sites.h"

#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_renderer_material.h"
#include "cuphead_unity_sprite_state.h"

static uint32_t epoch;
static CupSpriteRendererLookup lookup;
static void *context;
static int busy;

static int sprite_renderer(uint32_t type)
{
    return type==CUP_NATIVE_SPRITE_RENDERER;
}

static int owner_is_live(const unsigned char *owner)
{
    return cup_u_is_registered_gameobject(owner,CUP_NATIVE_GAMEOBJECT);
}

int cup_u_bind_sprite_renderer_queries(uint32_t generation,CupSpriteRendererLookup provider,void *ctx)
{
    if (busy || !provider || !generation || generation!=cup_rt_generation() || generation<=epoch)
        return 0;
    lookup=provider;
    context=ctx;
    epoch=generation;
    return 1;
}

int cup_u_sprite_sites_get_component(unsigned char *owner,unsigned char **out)
{
    const uint32_t g=cup_rt_generation();
    if (!out || busy || !g || g!=epoch || !lookup || !owner_is_live(owner))
        return 0;
    const uint32_t before=cup_rt_allocation_checkpoint();
    unsigned char *registered=cup_u_get_component(owner,sprite_renderer);
    unsigned char *authored=0;
    busy=1;
    const int accepted=lookup(context,g,owner,&authored);
    busy=0;
    if (accepted!=1 || g!=cup_rt_generation() || before!=cup_rt_allocation_checkpoint()
        || !owner_is_live(owner) || authored!=registered
        || authored!=cup_u_get_component(owner,sprite_renderer))
        return 0;
    if (authored) {
        unsigned char *actual_owner=0;
        if (!cup_rt_matches_payload(authored,CUP_NATIVE_SPRITE_RENDERER,cup_u_sprite_renderer_payload_bytes())
            || !cup_u_read_component_gameobject(authored,&actual_owner) || actual_owner!=owner)
            return 0;
    }
    *out=authored;
    return 1;
}

int cup_u_sprite_sites_get_material(const unsigned char *renderer,unsigned char **out)
{
    const uint32_t g=cup_rt_generation();
    if (!out || busy || !g)
        return 0;
    /* Cross-bridge callbacks must not observe a partially acquired material. */
    busy=1;
    const int accepted=cup_u_get_renderer_material(g,renderer,out);
    busy=0;
    return accepted;
}
