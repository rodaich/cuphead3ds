#ifndef CUPHEAD_OPENING_PIPELINE_3DS_H
#define CUPHEAD_OPENING_PIPELINE_3DS_H
#include "cuphead_opening_startup_mount_3ds.h"
#include "cuphead_opening_rt_state_3ds.h"

typedef struct {
    uint32_t format,proof;
    uint8_t filter,wrap_u,wrap_v;
} CupOpeningPipelineTexture3ds;

typedef struct {
    /* Original source descriptors and services must come from the original
       renderer; none of these fields are populated by the pipeline. */
    CupOpeningStartupOps3ds mount;
    CupOpeningEffectRenderer3ds effects;
    const CupOpeningCameraLifecycle *lifecycle;
    CupOpeningRasterSurface intermediate;
    CupOpeningPipelineTexture3ds source_state,intermediate_state,terminal_state;
} CupOpeningPipelineOps3ds;

typedef struct CupOpeningPipeline3ds {
    const struct CupOpeningPipeline3ds *owner;
    uint8_t busy,ready,closed;
    CupOpeningStartupMount3ds mount;
    CupOpeningRtCamera3ds camera;
    CupOpeningRtBank3ds bank;
    CupOpeningRt3ds source,intermediate,terminal;
    CupOpeningEffectTargets3ds targets;
    CupOpeningEffects3ds effects;
} CupOpeningPipeline3ds;

/* One-shot provider-owned composition. No frame may run until success.
 * All partially attached resources must be retired via close, including
 * after open fails. The caller keeps its graphics services and buffers
 * alive and exclusive until close succeeds. */
int cup_opening_pipeline_3ds_open(CupOpeningPipeline3ds *,CupOriginalDeviceBoot *,
    CupOriginalDeviceBootServices *,CupOpeningDraw3ds *,CupOpeningSurfaces3ds *,
    const CupOpeningPipelineOps3ds *);
int cup_opening_pipeline_3ds_close(CupOpeningPipeline3ds *);
#endif
