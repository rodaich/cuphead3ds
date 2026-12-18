#include "cuphead_opening_surfaces_3ds.h"
#include "cuphead_object_arena.h"
#include <stdlib.h>

int cup_opening_surfaces_3ds_open(CupOpeningSurfaces3ds *s,CupOriginalDeviceBoot *boot,
    const CupOpeningCameraInstance *camera,const CupBootRendererAwakeState *awake,
    const CupBootRendererSetupLayout *layout,uint32_t g)
{
    if (!s || s->owner || s->busy || s->registry || s->scratch || s->offscreen.owner || s->scanout.owner ||
        !boot || boot->owner || boot->attempted || boot->opening_frame.owner ||
        !camera || !awake || !layout || !g || g!=cup_rt_generation() ||
        gfxGetScreenFormat(GFX_TOP)!=GSP_BGR8_OES || gfxIsWide() || gfxIs3D()) return 0;
    s->busy=1;
    uint8_t *memory=malloc(2u*CUP_OPENING_SCANOUT_RGBA_BYTES+CUP_OPENING_SCANOUT_BYTES);
    if (!memory) goto fail;
    if (!cup_opening_offscreen_3ds_open(&s->offscreen,camera,awake,layout)) goto release;
    if (g!=cup_rt_generation() ||
        !cup_opening_scanout_3ds_bind(&s->scanout,&boot->opening_frame,camera,awake,layout,
                 memory+CUP_OPENING_SCANOUT_RGBA_BYTES,CUP_OPENING_SCANOUT_BYTES)) {
        cup_opening_offscreen_3ds_close(&s->offscreen);
        goto release;
    }
    s->scratch=s->rows=memory;
    s->rows_bytes=CUP_OPENING_SCANOUT_RGBA_BYTES;
    s->destination=(CupOpeningRasterSurface){
        .rgba=memory+CUP_OPENING_SCANOUT_RGBA_BYTES+CUP_OPENING_SCANOUT_BYTES,
        .width=CUP_OPENING_SCANOUT_W,.height=CUP_OPENING_SCANOUT_H,
        .stride=CUP_OPENING_SCANOUT_W*4u,.bytes=CUP_OPENING_SCANOUT_RGBA_BYTES
    };
    s->generation=g;
    s->owner=s;
    s->busy=0;
    return 1;
release:
    free(memory);
fail:
    s->busy=0;
    return 0;
}

int cup_opening_surfaces_3ds_close(CupOpeningSurfaces3ds *s)
{
    if (!s || s->owner!=s || s->busy || s->registry || s->scanout.owner!=&s->scanout ||
        s->scanout.busy || s->scanout.staged.frame || s->scanout.scene->busy ||
        s->generation!=cup_rt_generation()) return 0;
    s->busy=1;
    if (!cup_opening_offscreen_3ds_close(&s->offscreen)) {
        s->busy=0;
        return 0;
    }
    free(s->scratch);
    *s=(CupOpeningSurfaces3ds){0};
    return 1;
}
