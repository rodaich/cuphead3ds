#ifndef CUPHEAD_SCENE_DESTINATION_ASYNC_H
#define CUPHEAD_SCENE_DESTINATION_ASYNC_H
#include "cuphead_scene_handoff.h"

typedef struct {
    void *context;
    int (*load_async)(void *, uint32_t build_index, uint32_t *handle);
    int (*get_done)(void *, uint32_t handle, uint32_t *done);
    int (*get_bundle_counter)(void *, int32_t *count);
    int (*get_progress)(void *, uint32_t handle, uint32_t *binary32);
    int (*update_progress)(void *, uint32_t binary32);
    int (*set_done_loading)(void *);
} CupSceneDestinationBackend;

typedef enum {
    CUP_SCENE_ASYNC_FAIL=-1, CUP_SCENE_ASYNC_WAIT=0, CUP_SCENE_ASYNC_DONE=1,
    CUP_SCENE_ASYNC_REJECT=-2
} CupSceneAsyncStep;

typedef struct {
    CupSceneDestinationBackend backend;
    uint32_t generation, handle, build_index, last_yield_frame, source_world_revision;
    uint8_t state, yielded, busy, world_published, publication_only;
} CupSceneDestinationAsync;

/* Zero initialize operation storage. One instance implements only the final
 * destination async loop of original <load_cr>::MoveNext at 0x240222. The
 * caller must already have executed the original preloads and final pre-load
 * yield. Backend owns handles, loader lifecycle and cleanup; callback failure
 * is terminal and never implies activation. This does not replace SceneLoader
 * or authorize skipping its intermediate scene. */
int cup_scene_destination_start(CupSceneDestinationAsync *,
    const CupSceneDestinationBackend *, const CupVerifiedSceneHandoff *,
    uint32_t site, uint32_t level, uint32_t scene, const unsigned char *runtime_name);

/* Trust a materializer receipt only for the same live, incomplete native
 * request. Poll callbacks themselves cannot re-enter this publication path. */
int cup_scene_destination_accepts_world(const CupSceneDestinationAsync *op,
    uint32_t generation, uint32_t build_index, uint32_t loader_handle);

/* Title's integer request has no original destination progress loop. Only
 * the verified world publication path is shared. This is a loader-internal
 * gate and never enqueues work or activates a scene by itself. */
int cup_scene_title_open_publication(CupSceneDestinationAsync *,uint32_t generation,
                                     uint32_t source_revision,uint32_t loader_handle);

/* The native backend may not claim isDone before the same destination
 * has published its verified world. A premature claim fails closed before
 * the bundle counter or doneLoading can be touched.
 * First evaluation may run on the frame in which start occurred. A WAIT is
 * original yield null; reevaluating the same frame cannot call the backend.
 * Frame tokens increase monotonically within this operation. */
CupSceneAsyncStep cup_scene_destination_step(CupSceneDestinationAsync *, uint32_t frame);

/* Read-only proof that this exact native destination finished its original
 * final load loop after same-world publication. */
int cup_scene_destination_loaded(const CupSceneDestinationAsync *,uint32_t generation,uint32_t build_index);

#endif
