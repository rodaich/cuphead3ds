#ifndef CUPHEAD_ORIGINAL_BOOT_SESSION_H
#define CUPHEAD_ORIGINAL_BOOT_SESSION_H
#include "cuphead_boot_start_pipeline.h"
#include "cuphead_hid_3ds.h"
#include "cuphead_title_scene_request.h"

enum { CUP_ORIGINAL_BOOT_OPENING=1,CUP_ORIGINAL_BOOT_LOADING=2,CUP_ORIGINAL_BOOT_TITLE=3 };

typedef struct {
    void *context;
    /* The authenticated original first Awake, and the actual engine frame
     * handlers. Input receives raw HID only; draw submits, not just plans. */
    int (*awake)(unsigned char *);
    int (*input)(void *,const Cup3dsHidSample *);
    int (*draw)(void *,uint32_t generation,uint32_t epoch,uint32_t frame,uint32_t scene);
} CupOriginalBootFrameServices;

typedef struct CupOriginalBootSession {
    const struct CupOriginalBootSession *owner;
    CupBootStartPipeline *pipeline;
    CupTitleSceneRequest title;
    CupOriginalBootFrameServices frames;
    CupStartPreload live_preloads;
    uint32_t preload_generation;
    unsigned char *receiver;
    uint32_t generation,boot_epoch,frame,phase;
    uint8_t busy,failed,preload_busy;
} CupOriginalBootSession;

/* Compose the original scene-0 publication, generated pipeline, and original
 * asynchronous title loader. The caller privately provides trusted original
 * generated methods, full authored forest, live service bindings and order.
 * Pipeline preload must use the router below with this session as context. */
int cup_original_boot_session_open(CupOriginalBootSession *,CupBootStartPipeline *,
    const CupSceneForestContract *,const CupVerifiedSceneForestInstance *,uint32_t receiver_index,
    const CupTitleSceneBackend *,const CupOriginalBootFrameServices *);
/* Preserve the actual DLC/asset provider context while the original
 * SceneManager overload routes through this session. Bind before open;
 * the caller cannot supply a second SceneManager implementation. */
int cup_original_boot_session_bind_preloads(CupOriginalBootSession *,const CupStartPreload *,CupStartPreload *);
int cup_original_boot_session_step(CupOriginalBootSession *,const Cup3dsHidSample *);
int cup_original_boot_session_request_title(void *,uint32_t index,uint32_t mode,unsigned char **);
int cup_original_boot_session_publish_title(CupOriginalBootSession *,
    const CupSceneForestContract *,const CupVerifiedSceneForestInstance *);
int cup_original_boot_session_activate_title(CupOriginalBootSession *,uint32_t loader_handle);

#endif
