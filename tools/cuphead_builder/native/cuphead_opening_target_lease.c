#include "cuphead_opening_target_lease.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"

static int current(uint32_t g,uint32_t e)
{
    return g && e && cup_rt_generation()==g && cup_u_scene_membership_world_epoch(g)==e;
}
static int equals(CupOpeningCameraComponents a,CupOpeningCameraComponents b)
{
    return a.renderer_camera==b.renderer_camera && a.camera==b.camera && a.effect==b.effect;
}
static int ticket(const CupOpeningSceneTargets *a,const CupOpeningSceneTargets *b)
{
    return a->frame && a->frame==b->frame && a->generation==b->generation &&
        a->epoch==b->epoch && a->effect==b->effect && a->source==b->source &&
        a->destination==b->destination;
}
static int read_pair(CupOpeningTargetLease *s,const CupOpeningCameraComponents *camera,
    uint32_t g,uint32_t e,uint32_t frame,CupOpeningTargetPair *p)
{
    return frame && camera && camera->renderer_camera && camera->camera && camera->effect &&
        current(g,e) && s->read(s->context,camera,g,e,frame,p)==1 && current(g,e) &&
        p->revision && p->source_view && p->destination_view && p->source_view!=p->destination_view &&
        p->source && p->destination && p->source!=p->destination &&
        cup_rt_typeof(p->source)==CUP_U_OPENING_RENDER_TEXTURE &&
        cup_rt_typeof(p->destination)==CUP_U_OPENING_RENDER_TEXTURE;
}
int cup_opening_target_lease_bind(CupOpeningTargetLease *s,CupOpeningTargetRead read,void *context)
{
    if (!s || s->owner || !read || !cup_rt_generation()) return 0;
    *s=(CupOpeningTargetLease){.owner=s,.read=read,.context=context,.generation=cup_rt_generation()};
    return 1;
}
int cup_opening_target_lease_reserve(void *ctx,const CupOpeningCameraComponents *camera,
    uint32_t g,uint32_t e,uint32_t frame,unsigned char **src,unsigned char **dst)
{
    CupOpeningTargetLease *s=ctx;
    if (!s || s->owner!=s || s->busy || s->held.frame || s->generation!=g ||
        frame<=s->latest_frame || !src || !dst || src==dst || !camera || !current(g,e)) return 0;
    s->busy=1;
    s->latest_frame=frame;
    CupOpeningTargetPair p={0};
    const int ok=read_pair(s,camera,g,e,frame,&p);
    if (ok) {
        s->held=(CupOpeningSceneTargets){g,e,frame,camera->effect,p.source,p.destination};
        s->pair=p;
        s->camera=*camera;
        *src=p.source;
        *dst=p.destination;
    }
    s->busy=0;
    return ok;
}
int cup_opening_target_lease_matches(void *ctx,const CupOpeningCameraComponents *camera,
    const CupOpeningSceneTargets *t)
{
    CupOpeningTargetLease *s=ctx;
    if (!s || s->owner!=s || s->busy || !camera || !t || !ticket(&s->held,t) ||
        !equals(*camera,s->camera)) return 0;
    CupOpeningTargetPair p={0};
    s->busy=1;
    const int ok=read_pair(s,camera,t->generation,t->epoch,t->frame,&p) &&
        p.source==s->pair.source && p.destination==s->pair.destination &&
        p.source_view==s->pair.source_view && p.destination_view==s->pair.destination_view &&
        p.revision==s->pair.revision;
    s->busy=0;
    return ok;
}
void cup_opening_target_lease_release(void *ctx,const CupOpeningSceneTargets *t)
{
    CupOpeningTargetLease *s=ctx;
    if (!s || s->owner!=s || s->busy || !t || !ticket(&s->held,t)) return;
    /* Cleanup succeeds even after the backing provider invalidates the frame. */
    s->held=(CupOpeningSceneTargets){0};
    s->pair=(CupOpeningTargetPair){0};
    s->camera=(CupOpeningCameraComponents){0};
}
