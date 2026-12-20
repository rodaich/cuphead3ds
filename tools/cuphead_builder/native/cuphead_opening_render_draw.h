#ifndef CUPHEAD_OPENING_RENDER_DRAW_H
#define CUPHEAD_OPENING_RENDER_DRAW_H
#include "cuphead_opening_material.h"
#include "cuphead_start_fx_render.h"

typedef struct {
    void *context;
    int (*check)(void *,unsigned char *,uint32_t *);
} CupOpeningRenderResources;
typedef struct { uint8_t busy; CupOpeningRenderResources resources; } CupOpeningRenderDraw;
typedef int (*CupOpeningRenderActive)(void *, uint32_t generation, uint32_t epoch);
typedef int (*CupOpeningRenderPlain)(void *,uint32_t generation,uint32_t epoch,
    unsigned char *src,unsigned char *dst);
typedef int (*CupOpeningRenderExtent)(void *,uint32_t generation,uint32_t epoch,
    const unsigned char *source,uint32_t *width,uint32_t *height);
typedef int (*CupOpeningRenderBlit)(void *, uint32_t generation, uint32_t epoch,
    unsigned char *src, unsigned char *dst, unsigned char *material, uint32_t pass,
    const CupOpeningMaterial *numeric);

/* Invoke the compiled original OnRenderImage. Use the ordinary backend for
 * original service calls; its blit_material member is REPLACED by submit.
 * submit gets a sealed view only for the duration of this synchronous call;
 * the render owner supplies texture bindings, camera built-ins and geometry.
 * A successful submission can't be undone if the owner invalidates the frame
 * from inside submit. The owner must not do so or retain numeric. */
int cup_opening_render_draw(CupOpeningRenderDraw *, const CupStartFxRender *,
    CupOpeningRenderActive, CupOpeningRenderBlit, uint32_t epoch,
    unsigned char *effect, unsigned char *src, unsigned char *dst);
/* Separate synchronous submission context from the Unity service context. */
int cup_opening_render_draw_with_submission(CupOpeningRenderDraw *,const CupStartFxRender *,void *,
    CupOpeningRenderActive,CupOpeningRenderBlit,uint32_t,unsigned char *,unsigned char *,unsigned char *);
/* The original branch, not the adapter, chooses plain vs material. A
 * refused explicit plain submission never calls the legacy Unity blit. */
int cup_opening_render_draw_with_submissions(CupOpeningRenderDraw *,const CupStartFxRender *,void *,
    CupOpeningRenderActive,CupOpeningRenderBlit,CupOpeningRenderPlain,uint32_t,
    unsigned char *,unsigned char *,unsigned char *);
/* The private camera path additionally supplies source dimensions only for
 * the admitted source. Keep the older render ABI intact. */
int cup_opening_render_draw_with_extent(CupOpeningRenderDraw *,const CupStartFxRender *,void *,
    CupOpeningRenderActive,CupOpeningRenderBlit,CupOpeningRenderPlain,CupOpeningRenderExtent,uint32_t,
    unsigned char *,unsigned char *,unsigned char *);
typedef int (*CupOpeningRenderSettings)(void *,uint32_t generation,uint32_t epoch,unsigned char **);
/* Optional scene-owned settings use the original getter each time; the
 * backend still executes the original SettingsData.get_filter. */
int cup_opening_render_draw_with_scene_services(CupOpeningRenderDraw *,const CupStartFxRender *,void *,
    CupOpeningRenderActive,CupOpeningRenderBlit,CupOpeningRenderPlain,CupOpeningRenderExtent,
    CupOpeningRenderSettings,uint32_t,unsigned char *,unsigned char *,unsigned char *);
#endif
