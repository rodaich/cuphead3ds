#ifndef CUPHEAD_OPENING_BLUR_POOL_H
#define CUPHEAD_OPENING_BLUR_POOL_H
#include "cuphead_opening_blur_render.h"

typedef struct {
    const void *address;
    size_t bytes;
} CupOpeningBlurProtected;

typedef struct CupOpeningBlurPool {
    const struct CupOpeningBlurPool *owner;
    unsigned char *wrapper;
    CupOpeningRasterSurface temporary,source,destination;
    const unsigned char *source_handle,*destination_handle;
    void *at;
    int (*current)(void *);
    uint32_t generation,epoch,frame,serial,lease;
    uint8_t busy,phase,completed;
} CupOpeningBlurPool;

/* Own one opaque Unity RenderTexture wrapper for the bounded startup pass.
 * The SDK supplies dedicated CPU memory retained until close. Its bytes
 * are undefined between leases (first pass must replace all channels).
 * No native GPU RenderTexture or general Unity pool is emulated here. */
int cup_opening_blur_pool_bind(CupOpeningBlurPool *,const CupOpeningRasterSurface *);
int cup_opening_blur_pool_close(CupOpeningBlurPool *);
int cup_opening_blur_pool_run(CupOpeningBlurPool *,CupOpeningBlurRender *,CupOpeningBlurSubmit *,
    uint32_t epoch,uint32_t frame,unsigned char *effect,unsigned char *source,unsigned char *destination,
    const CupOpeningRasterSurface *,const CupOpeningRasterSurface *,const CupOpeningBlurProtected *,size_t,
    int (*current)(void *),void *);
int cup_opening_blur_pool_views(CupOpeningBlurPool *,const CupOpeningBlurTicket *,
                                CupOpeningRasterSurface *,CupOpeningRasterSurface *);
#endif
