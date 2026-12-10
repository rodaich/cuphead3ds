#ifndef CUPHEAD_UNITY_SPRITE_LINKS_H
#define CUPHEAD_UNITY_SPRITE_LINKS_H
#include <stdint.h>

#define CUP_U_RENDER_MATERIAL_LIMIT 128u
#define CUP_U_SPRITE_ASSET UINT32_C(0x02fffff4)
#define CUP_U_MATERIAL_ASSET UINT32_C(0x02fffff3)

/* file identifies a single exact serialized namespace within one load.
 * The two path words preserve the authored signed 64-bit path ID bits. */
typedef struct { uint32_t file, path_lo, path_hi; } CupRenderObjectKey;
typedef struct {
    CupRenderObjectKey renderer, sprite;
    const CupRenderObjectKey *materials;
    uint32_t material_count;
} CupSpriteAuthoredLinks;

/* The native loader owns one stable identity handle per loaded asset, shared
 * across clones. Handles here carry identity only, never GPU resources. */
unsigned char *cup_u_new_render_asset_identity(uint32_t type, CupRenderObjectKey key);
typedef const unsigned char *(*CupResolveRenderAsset)(
    void *context, uint32_t type, CupRenderObjectKey key);

/* Clone owner provides exclusive zero-initialized storage. An asset identity is
 * independent of the clone; this bound reference vector is not. */
typedef struct {
    uint32_t generation, material_count;
    const unsigned char *renderer, *sprite;
    CupRenderObjectKey renderer_source;
    const unsigned char *materials[CUP_U_RENDER_MATERIAL_LIMIT];
} CupBoundSpriteLinks;

/* expected_source is the clone loader's original renderer PPtr identity.
 * authored is emitted from fully verified original PPtr rows for those same
 * namespaces. Only all-zero keys encode explicit null. Bind is atomic and
 * one-shot per generation; failure does not publish partial references. */
int cup_u_bind_sprite_links(CupBoundSpriteLinks *state, const unsigned char *renderer,
    CupRenderObjectKey expected_source, const CupSpriteAuthoredLinks *authored,
    CupResolveRenderAsset resolve, void *context);
int cup_u_read_sprite_link(const CupBoundSpriteLinks *state,
    const unsigned char *renderer, const unsigned char **sprite, uint32_t *material_count);
int cup_u_read_render_asset_key(const unsigned char *,uint32_t type,CupRenderObjectKey *out);
int cup_u_read_renderer_source(const CupBoundSpriteLinks *,const unsigned char *,CupRenderObjectKey *out);
int cup_u_read_material_link(const CupBoundSpriteLinks *state,
    const unsigned char *renderer, uint32_t ordinal, const unsigned char **material);
#endif
