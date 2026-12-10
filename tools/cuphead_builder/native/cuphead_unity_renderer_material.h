#ifndef CUPHEAD_UNITY_RENDERER_MATERIAL_H
#define CUPHEAD_UNITY_RENDERER_MATERIAL_H

#include "cuphead_unity_sprite_links.h"

#define CUP_U_MATERIAL_INSTANCE UINT32_C(0x02fffff2)

/* This subset implements first-slot instancing only after the original source
 * has supplied a live SpriteRenderer with a non-null authored shared asset.
 * The backend must really clone that asset, retaining its independent mutable
 * material state. Its opaque token is nonzero and unique among live instances
 * for the generation. A failed clone must transfer no token. A successful
 * clone transfers an owned token; dispose must be infallible and must not
 * retain references into the arena. Neither callback may reenter this API. */
typedef struct {
    int (*clone)(void *, uint32_t generation, const unsigned char *renderer,
                 const unsigned char *shared, uint32_t *instance);
    void (*dispose)(void *, uint32_t generation, uint32_t instance);
} CupRendererMaterialBackend;

/* Single game/render thread. Bind after opening the arena; end when the
 * backend has stopped using these materials and its queued device work has
 * finished. The loader owns the enrolled link storage until end. */
int cup_u_begin_renderer_materials(uint32_t generation,const CupRendererMaterialBackend *,void *);
int cup_u_enroll_renderer_material(uint32_t generation,const unsigned char *renderer,
                                   const CupBoundSpriteLinks *);
int cup_u_get_renderer_material(uint32_t generation,const unsigned char *renderer,
                                unsigned char **material);
int cup_u_read_material_instance(uint32_t generation,const unsigned char *renderer,
                                  const unsigned char *material,uint32_t *backend_instance);
int cup_u_end_renderer_materials(uint32_t generation);
#endif
