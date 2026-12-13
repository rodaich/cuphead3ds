#include "cuphead_unity_sprite_state.h"
#include "cuphead_unity_objects.h"
#include "cuphead_object_arena.h"

enum {
    INITIALIZED = 1, ENABLED = 2, FLIP_X = 4, FLIP_Y = 8
};

typedef struct {
    uint32_t flags, sorting_layer, sorting_order, rgba[4];
} CupSpriteRendererPayload;

_Static_assert(sizeof(CupSpriteRendererPayload) == 28, "fixed SpriteRenderer ARM32 ABI");

uint32_t cup_u_sprite_renderer_payload_bytes(void)
{
    return sizeof(CupSpriteRendererPayload);
}

static int verified(const unsigned char *renderer)
{
    return cup_rt_matches_payload(renderer, CUP_NATIVE_SPRITE_RENDERER, sizeof(CupSpriteRendererPayload))
        && cup_u_is_registered_component(renderer, CUP_NATIVE_SPRITE_RENDERER);
}

static void put_word(unsigned char *o, uint32_t word, uint32_t v)
{
    for (unsigned i = 0; i < 4; ++i)
        o[4u * word + i] = (unsigned char)(v >> (8u * i));
}

static uint32_t read_word(const unsigned char *o, uint32_t word)
{
    uint32_t v = 0;
    for (unsigned i = 0; i < 4; ++i)
        v |= (uint32_t)o[4u * word + i] << (8u * i);
    return v;
}

int cup_u_sprite_renderer_valid_appearance(const CupSpriteRendererAppearance *appearance)
{
    if (!appearance || appearance->draw_mode != 0
        || appearance->enabled > 1 || appearance->flip_x > 1 || appearance->flip_y > 1)
        return 0;
    for (unsigned i = 0; i < 4; ++i)
        if ((appearance->rgba[i] & 0x7f800000u) == 0x7f800000u)
            return 0;
    return 1;
}

int cup_u_publish_sprite_renderer_appearance(unsigned char *renderer,
    const CupSpriteRendererAppearance *appearance)
{
    if (!verified(renderer) || !cup_u_sprite_renderer_valid_appearance(appearance)) return 0;
    const uint32_t flags = INITIALIZED | (appearance->enabled ? ENABLED : 0)
        | (appearance->flip_x ? FLIP_X : 0) | (appearance->flip_y ? FLIP_Y : 0);
    put_word(renderer, 1, appearance->sorting_layer_id);
    put_word(renderer, 2, appearance->sorting_order_bits);
    for (unsigned i = 0; i < 4; ++i)
        put_word(renderer, 3u + i, appearance->rgba[i]);
    put_word(renderer, 0, flags);
    return 1;
}

int cup_u_read_sprite_renderer_appearance(const unsigned char *renderer,
    CupSpriteRendererAppearance *appearance)
{
    if (!appearance || !verified(renderer))
        return 0;
    const uint32_t flags = read_word(renderer, 0);
    if (!(flags & INITIALIZED) || (flags & ~(INITIALIZED | ENABLED | FLIP_X | FLIP_Y)))
        return 0;
    appearance->enabled = !!(flags & ENABLED);
    appearance->flip_x = !!(flags & FLIP_X);
    appearance->flip_y = !!(flags & FLIP_Y);
    appearance->draw_mode = 0;
    appearance->sorting_layer_id = read_word(renderer, 1);
    appearance->sorting_order_bits = read_word(renderer, 2);
    for (unsigned i = 0; i < 4; ++i)
        appearance->rgba[i] = read_word(renderer, 3u + i);
    return 1;
}
