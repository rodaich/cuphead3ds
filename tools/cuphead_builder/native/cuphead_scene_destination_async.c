#include "cuphead_scene_destination_async.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"

enum { ACTIVE=1, DONE, FAILED };

int cup_scene_destination_start(CupSceneDestinationAsync *op,
    const CupSceneDestinationBackend *backend, const CupVerifiedSceneHandoff *authored,
    uint32_t site, uint32_t level, uint32_t scene, const unsigned char *runtime_name)
{
    uint32_t g=cup_rt_generation(), index, handle=0;
    if (!op || op->busy || op->state || op->publication_only || !g || !backend || !backend->load_async
        || !backend->get_done || !backend->get_bundle_counter || !backend->get_progress
        || !backend->update_progress || !backend->set_done_loading
        || !cup_u_resolve_original_scene_destination(authored,site,level,scene,runtime_name,&index))
        return 0;
    op->busy=1;
    op->backend=*backend;
    op->generation=g;
    op->source_world_revision=cup_u_scene_membership_world_revision(g);
    const int started=op->backend.load_async(op->backend.context,index,&handle);
    op->busy=0;
    if (started!=1 || !handle || g!=cup_rt_generation()) {
        op->state=FAILED;
        return 0;
    }
    op->handle=handle;
    op->build_index=index;
    op->state=ACTIVE;
    return 1;
}

int cup_scene_destination_accepts_world(const CupSceneDestinationAsync *op,
    uint32_t generation,uint32_t build_index,uint32_t loader_handle)
{
    return op && op->state==ACTIVE && !op->busy && !op->world_published && generation
        && generation==cup_rt_generation() && generation==op->generation
        && op->build_index==build_index && loader_handle && loader_handle==op->handle;
}

int cup_scene_title_open_publication(CupSceneDestinationAsync *op,uint32_t g,
                                     uint32_t source_revision,uint32_t handle)
{
    if (!op || op->state || op->busy || op->generation || !g || g!=cup_rt_generation() ||
        !source_revision || source_revision!=cup_u_scene_membership_world_revision(g) || !handle)
        return 0;
    op->generation=g;
    op->build_index=1u;
    op->handle=handle;
    op->source_world_revision=source_revision;
    op->publication_only=1;
    op->state=ACTIVE;
    return 1;
}

CupSceneAsyncStep cup_scene_destination_step(CupSceneDestinationAsync *op,uint32_t frame)
{
    if (!op || op->busy || !op->state || op->publication_only)
        return CUP_SCENE_ASYNC_REJECT;
    if (op->generation!=cup_rt_generation())
        op->state=FAILED;
    if (op->state==FAILED)
        return CUP_SCENE_ASYNC_FAIL;
    if (op->state==DONE)
        return CUP_SCENE_ASYNC_DONE;
    if (op->yielded && frame<=op->last_yield_frame)
        return frame==op->last_yield_frame ? CUP_SCENE_ASYNC_WAIT : CUP_SCENE_ASYNC_REJECT;

    CupSceneDestinationBackend *b=&op->backend;
    uint32_t done=2, bits=0;
    int32_t count=0;
    op->busy=1;
    /* Original short-circuit: do not read AssetBundleLoader.loadCounter until
     * Unity's destination op says isDone. Signed counter > 0 still waits. */
    if (b->get_done(b->context,op->handle,&done)!=1 || done>1
        || op->generation!=cup_rt_generation())
        goto fail;
    if (done) {
        if (!op->world_published)
            goto fail;
        if (b->get_bundle_counter(b->context,&count)!=1 || op->generation!=cup_rt_generation())
            goto fail;
        if (count<=0) {
            if (b->set_done_loading(b->context)!=1 || op->generation!=cup_rt_generation())
                goto fail;
            op->state=DONE;
            op->busy=0;
            return CUP_SCENE_ASYNC_DONE;
        }
    }
    /* Preserve exact binary32 progress from the genuine operation. Do not
     * infer completion from a progress scalar, even at 1.0. */
    if (b->get_progress(b->context,op->handle,&bits)!=1 || (bits>UINT32_C(0x3f800000) && bits!=UINT32_C(0x80000000))
        || op->generation!=cup_rt_generation()
        || b->update_progress(b->context,bits)!=1 || op->generation!=cup_rt_generation())
        goto fail;
    op->last_yield_frame=frame;
    op->yielded=1;
    op->busy=0;
    return CUP_SCENE_ASYNC_WAIT;
fail:
    op->state=FAILED;
    op->busy=0;
    return CUP_SCENE_ASYNC_FAIL;
}


int cup_scene_destination_loaded(const CupSceneDestinationAsync *op,uint32_t g,uint32_t index)
{
    return op && !op->busy && op->state==DONE && op->world_published && op->handle &&
        g && g==cup_rt_generation() && g==op->generation && index==op->build_index;
}
