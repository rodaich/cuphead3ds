#include "cuphead_original_title_loader.h"
#include "cuphead_object_arena.h"

enum { IDLE, QUEUED, HYDRATING, RETIRING, PUBLISHED, ACTIVE, FAILED };
static uint32_t next_ticket;

static int live(const CupOriginalTitleLoader *s)
{
    return s && s->owner==s && s->generation && s->generation==cup_rt_generation() &&
        s->boot && s->boot->owner==s->boot && s->boot->generation==s->generation && !s->boot->failed &&
        s->boot->title.backend.context==s && s->phase!=FAILED;
}

static int enqueue(void *opaque,uint32_t generation,uint32_t index,uint32_t mode,uint32_t *out)
{
    CupOriginalTitleLoader *s=opaque;
    if (!live(s) || s->busy || s->phase!=IDLE || generation!=s->generation ||
        index!=1u || mode || !out || next_ticket==UINT32_MAX ||
        !s->boot->busy || !s->boot->title.busy || !s->boot->frame ||
        cup_u_scene_membership_world_epoch(generation)!=s->boot->boot_epoch)
        return 0;
    s->epoch=s->boot->boot_epoch;
    s->queued_frame=s->boot->frame;
    s->ticket=++next_ticket;
    s->phase=QUEUED;
    *out=s->ticket;
    return 1;
}

static int activated(void *opaque,uint32_t generation,uint32_t ticket)
{
    CupOriginalTitleLoader *s=opaque;
    if (!live(s) || !s->busy || s->phase!=PUBLISHED || !s->boot->busy ||
        !s->boot->title.busy || generation!=s->generation || ticket!=s->ticket)
        return 0;
    return s->services.activate(s->services.context,&s->scene)==1 && live(s);
}

int cup_original_title_loader_bind(CupOriginalTitleLoader *s,CupOriginalBootSession *boot,
    const CupOriginalTitleLoaderServices *v,CupTitleSceneBackend *out)
{
    const uint32_t g=cup_rt_generation();
    const CupTitleSceneStructureInfo *i=&cup_title_scene_source_info;
    const CupSceneForestContract *p=&cup_title_scene_forest_contract;
    if (!s || s->owner || s->generation || s->busy || s->phase!=IDLE ||
        !g || !boot || boot->owner || boot->busy || boot->failed || boot->title.owner ||
        !v || !out || !v->hydrate || !v->retire_opening || !v->activate ||
        !v->sprite_links || !v->sprite_capacity || !v->resolve_sprite_asset ||
        !v->excluded_by_dontsave || !v->root_slots || !v->order || !p->owners || !p->components ||
        p->build_index!=1u || !i->root_count || i->root_count>i->owner_count ||
        i->owner_count>i->component_count || i->component_count>CUP_TITLE_FOREST_LIMIT ||
        i->root_count!=p->root_count || i->owner_count!=p->owner_count ||
        i->component_count!=p->component_count || i->root_count!=v->root_count ||
        i->component_count!=v->component_count) return 0;
    for (uint32_t n=0;n<v->component_count;++n)
        if (v->excluded_by_dontsave[n]>1u) return 0;
    for (uint32_t n=0;n<v->root_count;++n) {
        if (v->root_slots[n]>=v->root_count) return 0;
        for (uint32_t k=0;k<n;++k)
            if (v->root_slots[n]==v->root_slots[k]) return 0;
    }
    s->boot=boot;
    s->services=*v;
    s->generation=g;
    s->owner=s;
    *out=(CupTitleSceneBackend){s,enqueue,activated};
    return 1;
}

CupOriginalTitleLoadStep cup_original_title_loader_step(CupOriginalTitleLoader *s)
{
    if (!live(s) || s->busy || s->boot->busy || s->boot->title.busy) return CUP_TITLE_LOADER_REJECT;
    if (s->phase==IDLE) return CUP_TITLE_LOADER_WAIT;
    if (s->phase==ACTIVE)
        return cup_title_scene_request_is_active(&s->boot->title)?
            CUP_TITLE_LOADER_ACTIVE:CUP_TITLE_LOADER_REJECT;
    const uint32_t g=s->generation,frame=s->boot->frame;
    if (s->boot->phase!=CUP_ORIGINAL_BOOT_LOADING ||
        s->boot->title.world.handle!=s->ticket || !s->boot->title.operation ||
        cup_u_scene_membership_world_epoch(g)!=s->epoch) return CUP_TITLE_LOADER_REJECT;
    if (frame<=s->queued_frame || frame<=s->last_frame) return CUP_TITLE_LOADER_WAIT;
    s->last_frame=frame;
    s->busy=1;
    if (s->phase==QUEUED) {
        const CupTitleSceneStructureInfo *i=&cup_title_scene_source_info;
        s->boot->busy=s->boot->title.busy=1;
        const int made=cup_title_scene_materialize_structure(g,s->owners,i->owner_count,s->components,i->component_count);
        s->boot->busy=s->boot->title.busy=0;
        if (made!=1 || !live(s) || cup_u_scene_membership_world_epoch(g)!=s->epoch) goto fail;
        const CupOriginalTitleLoaderServices *v=&s->services;
        s->scene=(CupVerifiedSceneForestInstance){g,s->ticket,i->owner_count,i->component_count,s->owners,
            s->components,v->excluded_by_dontsave,v->order,v->order_context,v->root_slots,v->root_count};
        s->phase=HYDRATING;
    }
    if (s->phase==HYDRATING) {
        s->boot->busy=s->boot->title.busy=1;
        const int ready=s->services.hydrate(s->services.context,&s->scene);
        s->boot->busy=s->boot->title.busy=0;
        if (!live(s) || cup_u_scene_membership_world_epoch(g)!=s->epoch || (ready!=0 && ready!=1)) goto fail;
        if (!ready) {
            s->busy=0;
            return CUP_TITLE_LOADER_WAIT;
        }
        s->boot->busy=s->boot->title.busy=1;
        const int linked=cup_original_title_bind_sprites(&s->sprites,&s->scene,s->services.sprite_links,
            s->services.sprite_capacity,s->services.resolve_sprite_asset,s->services.sprite_asset_context);
        s->boot->busy=s->boot->title.busy=0;
        if (linked!=1 || !live(s) || cup_u_scene_membership_world_epoch(g)!=s->epoch) goto fail;
        s->phase=RETIRING;
    }
    if (s->phase!=RETIRING) goto fail;
    s->boot->busy=s->boot->title.busy=1;
    const int retired=s->services.retire_opening(s->services.context,g,s->epoch);
    s->boot->busy=s->boot->title.busy=0;
    if (!live(s) || cup_u_scene_membership_world_epoch(g)!=s->epoch) goto fail;
    if (retired==CUP_TITLE_RETIRE_PENDING) {
        s->busy=0;
        return CUP_TITLE_LOADER_WAIT;
    }
    if (retired!=1 ||
        !cup_original_boot_session_publish_title(s->boot,&cup_title_scene_forest_contract,&s->scene))
        goto fail;
    s->phase=PUBLISHED;
    if (!cup_original_boot_session_activate_title(s->boot,s->ticket)) goto fail;
    s->phase=ACTIVE;
    s->busy=0;
    return CUP_TITLE_LOADER_ACTIVE;
fail:
    s->phase=FAILED;
    s->busy=0;
    /* Never let the frame loop hang or draw a partially published title. */
    s->boot->failed=1;
    return CUP_TITLE_LOADER_FAIL;
}
