#ifndef CUPHEAD_OPENING_SURFACES_3DS_H
#define CUPHEAD_OPENING_SURFACES_3DS_H
#include "cuphead_opening_offscreen_3ds.h"
#include "cuphead_opening_scanout_3ds.h"
#include "cuphead_original_device_boot.h"

struct CupOpeningTargets3ds;

typedef struct CupOpeningSurfaces3ds {
    const struct CupOpeningSurfaces3ds *owner;
    struct CupOpeningTargets3ds *registry; /* held until target leases are disconnected */
    CupOpeningOffscreen3ds offscreen;
    CupOpeningScanout3ds scanout;
    uint8_t *rows,*scratch;
    CupOpeningRasterSurface destination; /* exclusive tightly packed output rows */
    size_t rows_bytes;
    uint32_t generation;
    uint8_t busy;
} CupOpeningSurfaces3ds;

/* The provider already owns SDK startup and exclusive top-screen swapping.
 * Acquire both surfaces before opening the sole scene-0 session. The
 * camera and renderer state are borrowed, not populated or activated here.
 * Dedicated source/destination CPU rows, BGR scratch and GX readback do
 * not share storage. The live camera must still authorize the wrapper pair. */
int cup_opening_surfaces_3ds_open(CupOpeningSurfaces3ds *,CupOriginalDeviceBoot *,
    const CupOpeningCameraInstance *,const CupBootRendererAwakeState *,
    const CupBootRendererSetupLayout *,uint32_t generation);
/* After all compositor/registry consumers have stopped and before C3D_Fini.
 * Refuses a staged frame, active transfer or stale generation. */
int cup_opening_surfaces_3ds_close(CupOpeningSurfaces3ds *);
#endif
