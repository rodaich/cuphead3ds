#ifndef CUPHEAD_TITLE_SCENE_REQUEST_H
#define CUPHEAD_TITLE_SCENE_REQUEST_H
#include "cuphead_boot_start_flow.h"
#include "cuphead_scene_destination_world.h"
#include "cuphead_start_preload.h"

typedef struct {
    void *context;
    /* Thread-owned original BuildSettings loader. Return the actual nonzero
     * native request ticket, without publishing a world in this callback. */
    int (*enqueue)(void *,uint32_t,uint32_t,uint32_t,uint32_t *);
    /* Confirm that the materialized original scene finished its true
     * lifecycle transition. No assignment of completion by elapsed time. */
    int (*activated)(void *,uint32_t,uint32_t);
} CupTitleSceneBackend;

typedef struct CupTitleSceneRequest {
    const struct CupTitleSceneRequest *owner;
    const CupBootStartFlow *source;
    CupTitleSceneBackend backend;
    CupSceneDestinationAsync world;
    unsigned char *operation;
    uint32_t generation,published_epoch;
    uint8_t activated;
    uint8_t busy,failed;
} CupTitleSceneRequest;

int cup_title_scene_request_bind(CupTitleSceneRequest *,uint32_t,const CupBootStartFlow *,const CupTitleSceneBackend *);
/* Use as the authentic title preload's SceneManager callback, not a shortcut. */
int cup_title_scene_request_start(void *,uint32_t,uint32_t,unsigned char **);
int cup_title_scene_request_publish(CupTitleSceneRequest *,const CupSceneForestContract *,
                                    const CupVerifiedSceneForestInstance *);
int cup_title_scene_request_finish(CupTitleSceneRequest *,uint32_t loader_handle);
int cup_title_scene_request_is_active(const CupTitleSceneRequest *);
#endif
