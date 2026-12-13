#ifndef CUPHEAD_ORIGINAL_DEVICE_BOOT_H
#define CUPHEAD_ORIGINAL_DEVICE_BOOT_H
#include "cuphead_boot_scene_source.h"
#include "cuphead_original_title_loader.h"
#include "cuphead_title_preload_names.h"

typedef struct {
    CupBootStartPipelineServices pipeline;
    CupOriginalTitleLoaderServices title;
    /* Verify the original closed loader Awake has published the current
     * singleton and attached the matching authored database. The platform
     * owns names lookup; pipeline.preload.preload_names must remain null. */
    int (*preload_ready)(void *,uint32_t,const CupTitlePreloadCatalog *);
    /* Engine owns authentic opening held resources, exact ordering and
     * full authored state. prepare runs on the registered but unpublished
     * original forest. Input and draw are live engine services, not probes. */
    void *context;
    int (*prepare)(void *,const CupVerifiedSceneForestInstance *);
    int (*input)(void *,const Cup3dsHidSample *);
    int (*draw)(void *,uint32_t,uint32_t,uint32_t,uint32_t);
    const uint8_t *excluded_by_dontsave;
    const uint32_t *root_slots;
    uint32_t component_count,root_count;
    CupSceneMembershipOrder order;
    void *order_context;
} CupOriginalDeviceBootServices;

typedef struct CupOriginalDeviceBoot {
    const struct CupOriginalDeviceBoot *owner;
    CupOriginalBootSession session;
    CupBootStartPipeline pipeline;
    CupOriginalTitleLoader title;
    CupTitlePreloadNames preload_names;
    CupStartPreload assets;
    int (*preload_ready)(void *,uint32_t,const CupTitlePreloadCatalog *);
    unsigned char *owners[CUP_TITLE_FOREST_LIMIT],*components[CUP_TITLE_FOREST_LIMIT];
    uint32_t generation;
    uint8_t attempted;
} CupOriginalDeviceBoot;

/* Requires a fresh live arena plus already bound original resource services.
 * On a failed open, discard the arena/runtime. No fallback scene. */
int cup_original_device_boot_open(CupOriginalDeviceBoot *,const CupOriginalDeviceBootServices *);
int cup_original_device_boot_tick(CupOriginalDeviceBoot *,const Cup3dsHidSample *);
int cup_original_device_boot_load(CupOriginalDeviceBoot *);
#endif
