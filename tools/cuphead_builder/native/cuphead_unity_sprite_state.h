#ifndef CUPHEAD_UNITY_SPRITE_STATE_H
#define CUPHEAD_UNITY_SPRITE_STATE_H

#include <stdint.h>

#define CUP_NATIVE_SPRITE_RENDERER UINT32_C(0x02fffff6)

/* Verified authored presentation state for the original simple draw mode
 * only. The four binary32 inputs are logical RGBA, not a packed GPU color. */
typedef struct {
    uint32_t enabled, flip_x, flip_y, draw_mode;
    uint32_t sorting_layer_id, sorting_order_bits;
    uint32_t rgba[4];
} CupSpriteRendererAppearance;

/* Native storage is owned by the prefab's live arena object. Allocation
 * alone does not establish appearance. These methods do not bind assets,
 * compute visibility, run animations or cause a draw. */
uint32_t cup_u_sprite_renderer_payload_bytes(void);
int cup_u_sprite_renderer_valid_appearance(const CupSpriteRendererAppearance *);
int cup_u_publish_sprite_renderer_appearance(unsigned char *renderer,
    const CupSpriteRendererAppearance *appearance);
int cup_u_read_sprite_renderer_appearance(const unsigned char *renderer,
    CupSpriteRendererAppearance *appearance);

#endif
