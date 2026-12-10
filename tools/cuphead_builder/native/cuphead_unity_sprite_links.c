#include "cuphead_unity_sprite_links.h"
#include "cuphead_unity_sprite_state.h"
#include "cuphead_unity_objects.h"
#include "cuphead_object_arena.h"

static int null_key(CupRenderObjectKey k)
{
    return !k.file && !k.path_lo && !k.path_hi;
}

static int valid_key(CupRenderObjectKey k)
{
    return k.file && (k.path_lo || k.path_hi);
}

static int same(CupRenderObjectKey a, CupRenderObjectKey b)
{
    return a.file == b.file && a.path_lo == b.path_lo && a.path_hi == b.path_hi;
}

static uint32_t get_word(const unsigned char *src)
{
    return (uint32_t)src[0] | (uint32_t)src[1]<<8 | (uint32_t)src[2]<<16 | (uint32_t)src[3]<<24;
}

static void set_word(unsigned char *dst, uint32_t bits)
{
    for (unsigned i=0;i<4;++i) dst[i]=(unsigned char)(bits>>(8u*i));
}

static int matches(const unsigned char *ptr, uint32_t type, CupRenderObjectKey key)
{
    if (!cup_rt_matches_payload(ptr,type,sizeof(CupRenderObjectKey))) return 0;
    return get_word(ptr)==key.file && get_word(ptr+4)==key.path_lo && get_word(ptr+8)==key.path_hi;
}

static int renderer_ok(const unsigned char *renderer)
{
    return cup_rt_matches_payload(renderer,CUP_NATIVE_SPRITE_RENDERER,cup_u_sprite_renderer_payload_bytes())
        && cup_u_is_registered_component(renderer,CUP_NATIVE_SPRITE_RENDERER);
}

unsigned char *cup_u_new_render_asset_identity(uint32_t type, CupRenderObjectKey key)
{
    if ((type != CUP_U_SPRITE_ASSET && type != CUP_U_MATERIAL_ASSET) || !valid_key(key)) return 0;
    unsigned char *out = cup_rt_new(type,sizeof(CupRenderObjectKey));
    if (out) {
        set_word(out,key.file);
        set_word(out+4,key.path_lo);
        set_word(out+8,key.path_hi);
    }
    return out;
}

static int lookup(CupResolveRenderAsset resolve, void *context, uint32_t type,
    CupRenderObjectKey key, const unsigned char **out)
{
    if (null_key(key)) { *out=0; return 1; }
    if (!valid_key(key)) return 0;
    const unsigned char *ref=resolve(context,type,key);
    if (!matches(ref,type,key)) return 0;
    *out=ref;
    return 1;
}

int cup_u_bind_sprite_links(CupBoundSpriteLinks *state, const unsigned char *renderer,
    CupRenderObjectKey source, const CupSpriteAuthoredLinks *authored,
    CupResolveRenderAsset resolve, void *context)
{
    const uint32_t generation=cup_rt_generation();
    if (!state || !generation || state->generation==generation || !renderer_ok(renderer)
        || !authored || !resolve || !valid_key(source) || !same(source,authored->renderer)
        || authored->material_count>CUP_U_RENDER_MATERIAL_LIMIT
        || (authored->material_count && !authored->materials)) return 0;
    const unsigned char *sprite;
    const unsigned char *materials[CUP_U_RENDER_MATERIAL_LIMIT];
    const uint32_t count=authored->material_count;
    if (!lookup(resolve,context,CUP_U_SPRITE_ASSET,authored->sprite,&sprite)) return 0;
    for (uint32_t i=0;i<count;++i) {
        const CupRenderObjectKey key=authored->materials[i];
        if (!lookup(resolve,context,CUP_U_MATERIAL_ASSET,key,&materials[i])) return 0;
        for (uint32_t j=0;j<i;++j)
            if (same(key,authored->materials[j]) && materials[i]!=materials[j]) return 0;
    }
    if (cup_rt_generation()!=generation || state->generation==generation || !renderer_ok(renderer)) return 0;
    state->renderer=renderer;
    state->renderer_source=source;
    state->sprite=sprite;
    state->material_count=count;
    for (uint32_t i=0;i<count;++i) state->materials[i]=materials[i];
    state->generation=generation;
    return 1;
}

static int bound(const CupBoundSpriteLinks *state,const unsigned char *renderer)
{
    return state && state->generation && state->generation==cup_rt_generation()
        && state->renderer==renderer && state->material_count<=CUP_U_RENDER_MATERIAL_LIMIT
        && renderer_ok(renderer);
}

int cup_u_read_sprite_link(const CupBoundSpriteLinks *state,
    const unsigned char *renderer, const unsigned char **sprite, uint32_t *count)
{
    if (!sprite || !count || !bound(state,renderer)
        || (state->sprite && !cup_rt_matches_payload(state->sprite,CUP_U_SPRITE_ASSET,sizeof(CupRenderObjectKey)))) return 0;
    *sprite=state->sprite;
    *count=state->material_count;
    return 1;
}

int cup_u_read_material_link(const CupBoundSpriteLinks *state,
    const unsigned char *renderer, uint32_t ordinal, const unsigned char **material)
{
    if (!material || !bound(state,renderer) || ordinal>=state->material_count
        || (state->materials[ordinal] && !cup_rt_matches_payload(state->materials[ordinal],
            CUP_U_MATERIAL_ASSET,sizeof(CupRenderObjectKey)))) return 0;
    *material=state->materials[ordinal];
    return 1;
}


int cup_u_read_render_asset_key(const unsigned char *ref,uint32_t type,CupRenderObjectKey *out)
{
    if (!out || (type!=CUP_U_SPRITE_ASSET && type!=CUP_U_MATERIAL_ASSET) ||
        !cup_rt_matches_payload(ref,type,sizeof(CupRenderObjectKey)))
        return 0;
    const CupRenderObjectKey key={get_word(ref),get_word(ref+4),get_word(ref+8)};
    if (!valid_key(key)) return 0;
    *out=key;
    return 1;
}

int cup_u_read_renderer_source(const CupBoundSpriteLinks *state,const unsigned char *renderer,
                               CupRenderObjectKey *out)
{
    if (!out || !bound(state,renderer) || !valid_key(state->renderer_source)) return 0;
    *out=state->renderer_source;
    return 1;
}
