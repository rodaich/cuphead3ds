#ifndef CUPHEAD_BOOT_START_PIPELINE_H
#define CUPHEAD_BOOT_START_PIPELINE_H
#include "cuphead_boot_start_flow.h"
#include "cuphead_start_loaded.h"
#include "cuphead_start_preload.h"
#include "cuphead_boot_full_init.h"

typedef struct {
    CupBootStartMethods entry;
    CupFirstStartMove loaded;
    CupFirstStartMove preload;
    int (*init_full)(void *);
} CupBootStartPipelineMethods;

typedef struct {
    CupBootStartServices boot; /* boot.later must be empty: chained internally. */
    void *context;
    int (*load_counter)(void *,uint32_t *);
    int (*persistent_loaded)(void *,uint32_t,uint32_t *);
    int (*refresh_dlc)(void *);
    CupBootFullInit full;
    CupStartPreload preload;
} CupBootStartPipelineServices;

typedef struct CupBootStartPipeline {
    const struct CupBootStartPipeline *owner;
    CupBootStartFlow flow;
    CupStartLoaded loaded;
    CupBootStartPipelineMethods methods;
    CupBootStartPipelineServices services;
    uint32_t generation;
} CupBootStartPipeline;

/* Engine services must be live and backed by authored scene state.
 * The caller uses flow's frame API. The pipeline supplies every verified
 * original continuation from Start up to the original scene-1 request. */
int cup_boot_start_pipeline_bind(CupBootStartPipeline *,uint32_t,
                                 const CupBootStartPipelineMethods *,const CupBootStartPipelineServices *);
/* Private generated binding, present only if every original stage verifies. */
int cup_boot_start_pipeline_bind_original(CupBootStartPipeline *,uint32_t,const CupBootStartPipelineServices *);
#endif
