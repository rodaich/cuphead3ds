#ifndef CUPHEAD_UNITY_SPRITE_SITES_H
#define CUPHEAD_UNITY_SPRITE_SITES_H

#include <stdint.h>

/* Narrow original SetSprites dependencies. A trusted source/world provider
 * reports the exact first SpriteRenderer on this GameObject, or NULL only
 * with an authoritative complete per-owner component inventory. It is a
 * synchronous read-only operation, not a search through children or the
 * active scene, and must not reenter these APIs. */
typedef int (*CupSpriteRendererLookup)(void *context,uint32_t arena_generation,
    const unsigned char *owner,unsigned char **component);

int cup_u_bind_sprite_renderer_queries(uint32_t generation,CupSpriteRendererLookup,void *context);

/* Return 1 and write the verified result; on missing provider, invalid/stale
 * receiver, unproven result or semantic disagreement return 0 unchanged.
 * Verified absence is NULL only for GetComponent. Renderer.material requires
 * an enrolled first non-null shared slot and the real material clone backend. */
int cup_u_sprite_sites_get_component(unsigned char *owner,unsigned char **out);
int cup_u_sprite_sites_get_material(const unsigned char *renderer,unsigned char **out);

#endif
