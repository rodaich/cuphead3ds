#include "cuphead_opening_camera_pass_3ds.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"

static int disjoint(const void *a,size_t na,const void *b,size_t nb)
{
    const uintptr_t ia=(uintptr_t)a,ib=(uintptr_t)b;
    return a && b && na && nb && na<=UINTPTR_MAX-ia && nb<=UINTPTR_MAX-ib &&
        (ia+na<=ib || ib+nb<=ia);
}

static int same(const CupOpeningSceneTargets *a,const CupOpeningSceneTargets *b)
{
    return a->generation==b->generation && a->epoch==b->epoch && a->frame==b->frame &&
        a->effect==b->effect && a->source==b->source && a->destination==b->destination;
}

static int live(CupOpeningCameraPass3ds *s,const CupOpeningSceneTargets *t,CupOpeningCameraComponents *camera)
{
    const CupOpeningSceneFrame *scene=s->scanout->scene;
    return s->offscreen->owner==s->offscreen && s->scanout->owner==s->scanout &&
        t->generation && t->generation==cup_rt_generation() &&
        t->epoch && t->epoch==cup_u_scene_membership_world_epoch(t->generation) &&
        scene->owner==scene && scene->busy && !scene->failed && t->frame==scene->last_frame &&
        scene->frame_revision && scene->frame_revision==cup_u_scene_membership_world_revision(t->generation) &&
        s->offscreen->camera->generation==t->generation && s->offscreen->camera->epoch==t->epoch &&
        cup_opening_camera_instance_read(s->offscreen->camera,s->offscreen->awake,
                                         s->offscreen->layout,camera) && camera->effect==t->effect;
}

static void *targets_context(const CupOpeningCameraPass3ds *s)
{
    return s->ops.target_context ? s->ops.target_context : s->ops.context;
}

static int matches(CupOpeningCameraPass3ds *s,const CupOpeningSceneTargets *t)
{
    CupOpeningCameraComponents camera;
    return t->source && t->destination && t->source!=t->destination &&
        live(s,t,&camera) && s->ops.matches(targets_context(s),&camera,t)==1 && live(s,t,&camera);
}

static int readback_current(const CupOpeningCameraPass3ds *s,const CupOpeningSceneTargets *t)
{
    return s->offscreen->owner==s->offscreen && !s->offscreen->busy &&
        s->offscreen->generation==t->generation && s->offscreen->last_frame==t->frame;
}

int cup_opening_camera_pass_3ds_current(void *ctx,const CupOpeningSceneTargets *t)
{
    CupOpeningCameraPass3ds *s=ctx;
    if (!s || s->owner!=s || s->busy || !s->targets.frame || !t || !same(t,&s->targets) ||
        !same(t,&s->scanout->scene->targets)) return 0;
    s->busy=1;
    const int ok=readback_current(s,t) && matches(s,t) && readback_current(s,t);
    s->busy=0;
    return ok;
}

static int compose(void *ctx,uint32_t g,uint32_t epoch,uint32_t frame,unsigned char *fx,
    CupOpeningSceneTargets *out)
{
    CupOpeningCameraPass3ds *s=ctx;
    if (!s || s->owner!=s || s->busy || s->targets.frame || !out ||
        out!=&s->scanout->scene->targets || !fx || frame<=s->last_frame) return 0;
    CupOpeningCameraComponents camera;
    CupOpeningSceneTargets request={g,epoch,frame,fx,0,0};
    if (!live(s,&request,&camera)) return 0;
    s->busy=1;
    s->last_frame=frame;
    const uint8_t *raw=0;
    const int reserved=s->ops.reserve(targets_context(s),&camera,g,epoch,frame,
                                     &request.source,&request.destination)==1;
    int drained=0,rendered=0;
    if (reserved && matches(s,&request)) {
        rendered=cup_opening_offscreen_3ds_render(s->offscreen,g,epoch,frame,fx,
                                                s->ops.draw,s->ops.context,&raw);
        drained=!s->ops.settle || s->ops.settle(s->ops.context,g,frame)==1;
    }
    const int ok=rendered && drained && readback_current(s,&request) && raw==(const uint8_t *)s->offscreen->linear &&
        cup_opening_unpack_tilted_gx(raw,CUP_OPENING_RT_BYTES,&s->source) && matches(s,&request) &&
        readback_current(s,&request);
    if (ok) {
        s->targets=request;
        *out=request;
    } else if (reserved) {
        s->ops.release(targets_context(s),&request);
    }
    s->busy=0;
    return ok;
}

static int finish(void *ctx,const CupOpeningSceneTargets *t,int commit)
{
    CupOpeningCameraPass3ds *s=ctx;
    if (!s || s->owner!=s || s->busy || !s->targets.frame || !t ||
        t!=&s->scanout->scene->targets) return 0;
    s->busy=1;
    const int display=commit && same(&s->targets,t) && readback_current(s,t) &&
        matches(s,t) && readback_current(s,t);
    const int ok=cup_opening_scanout_3ds_finish(s->scanout,t,display);
    s->ops.release(targets_context(s),&s->targets);
    s->targets.frame=0;
    s->busy=0;
    return ok && (!commit || display);
}

static int cpu_current(const CupOpeningCameraPass3ds *s,const CupOpeningCpuTicket *t)
{
    return !s->ops.describe_source ||
        (s->cpu->busy && s->cpu->current==t && s->cpu->frame==t->frame && t->pass<3u);
}

static int ticket_active(CupOpeningCameraPass3ds *s,const CupOpeningCpuTicket *t)
{
    return s && s->owner==s && t && t->material && s->targets.frame &&
        t->source==s->targets.source && t->destination==s->targets.destination &&
        t->generation==s->targets.generation && t->epoch==s->targets.epoch &&
        t->frame==s->targets.frame && cpu_current(s,t) &&
        cup_opening_camera_pass_3ds_current(s,&s->targets) && cpu_current(s,t);
}

int cup_opening_camera_pass_3ds_source(CupOpeningCameraPass3ds *s,const CupOpeningCpuTicket *ticket,
    const unsigned char *texture,CupOpeningMip *out)
{
    if (!out || !texture || !ticket_active(s,ticket) || texture!=ticket->source) return 0;
    *out=s->source_mip;
    return 1;
}

static int source_wrap(uint8_t x)
{
    return x==CUP_OPENING_WRAP || x==CUP_OPENING_MIRROR || x==CUP_OPENING_CLAMP ||
        x==CUP_OPENING_MIRROR_ONCE;
}

static int source_filter(uint8_t x) { return x==CUP_OPENING_POINT || x==CUP_OPENING_LINEAR; }

int cup_opening_camera_pass_3ds_describe_rows(CupOpeningCameraPass3ds *s,const CupOpeningCpuTicket *t,
    const CupOpeningSampleRoute *route,const unsigned char *texture,const CupOpeningMip *mip,CupOpeningSampler *out)
{
    if (!t || t->pass>=3u || !route || !out || !s || s->owner!=s || s->busy ||
        !s->ops.describe_source || !mip || !mip->pixels || texture!=t->source) return 0;
    const CupOpeningSampleProgram *p=&cup_original_opening_sample_programs[t->pass];
    if (!p->sites || !p->count || p->count>CUP_OPENING_MAX_SITES) return 0;
    uint32_t i=0;
    while (i<p->count && p->sites+i!=route) ++i;
    if (i==p->count || route->role!=CUP_OPENING_SOURCE || !route->resource) return 0;
    CupOpeningCameraSourceBinding b={0};
    s->busy=1;
    void *source=s->ops.source_context ? s->ops.source_context : s->ops.context;
    const int described=s->ops.describe_source(source,t,route,texture,&b);
    s->busy=0;
    if (described!=1 || b.route!=route || b.texture!=texture ||
        b.proof!=CUP_OPENING_CAMERA_VIEW_PROOF || b.first || b.count!=1u ||
        b.width!=mip->width || b.height!=mip->height ||
        !source_wrap(b.wrap_u) || !source_wrap(b.wrap_v) ||
        !source_filter(b.min_filter) || b.min_filter!=b.mag_filter || !source_filter(b.mip_filter))
        return 0;
    *out=(CupOpeningSampler){mip,1,b.wrap_u,b.wrap_v,b.min_filter,b.mag_filter,b.mip_filter};
    return 1;
}

static int source_view(void *ctx,const CupOpeningCpuTicket *t,const CupOpeningSampleRoute *route,
    const unsigned char *texture,CupOpeningSampler *out)
{
    CupOpeningCameraPass3ds *s=ctx;
    CupOpeningSampler copy={0};
    if (!out || !ticket_active(s,t) ||
        !cup_opening_camera_pass_3ds_describe_rows(s,t,route,texture,&s->source_mip,&copy) ||
        !ticket_active(s,t)) return 0;
    *out=copy;
    return 1;
}

int cup_opening_camera_pass_3ds_publish(void *ctx,const CupOpeningCpuTicket *ticket,
    const CupOpeningRasterSurface *result)
{
    CupOpeningCameraPass3ds *s=ctx;
    return ticket_active(s,ticket) && result &&
        disjoint(result->rgba,result->bytes,s->source.rgba,s->source.bytes) &&
        cup_opening_scanout_3ds_stage(s->scanout,ticket,result);
}

int cup_opening_camera_pass_3ds_bind(CupOpeningCameraPass3ds *s,CupOpeningOffscreen3ds *offscreen,
    CupOpeningScanout3ds *scanout,const CupOpeningCameraPassOps *ops,uint8_t *buf,size_t bytes,
    const CupStartFxRender *unity,CupOpeningSubmitCpu *cpu,CupOpeningSceneFrameServices *out)
{
    if (!s || s->owner || !offscreen || offscreen->owner!=offscreen || !scanout ||
        scanout->owner!=scanout || scanout->camera!=offscreen->camera || scanout->awake!=offscreen->awake ||
        scanout->layout!=offscreen->layout || !ops || !ops->reserve || !ops->matches ||
        !ops->draw || !ops->release || !buf || bytes!=CUP_OPENING_SCANOUT_RGBA_BYTES ||
        !unity || !cpu || cpu->busy || cpu->current || !out ||
        (ops->describe_source && (cpu->source_view || cpu->source_context ||
                                  cpu->publish || cpu->publish_context))) return 0;
    if (!disjoint(buf,bytes,scanout->bgr,CUP_OPENING_SCANOUT_BYTES)) return 0;
    s->offscreen=offscreen;
    s->scanout=scanout;
    s->ops=*ops;
    s->cpu=cpu;
    s->source=(CupOpeningRasterSurface){buf,CUP_OPENING_SCANOUT_W,CUP_OPENING_SCANOUT_H,
                                        CUP_OPENING_SCANOUT_W*4u,bytes};
    s->source_mip=(CupOpeningMip){buf,bytes,s->source.stride,s->source.width,s->source.height};
    s->owner=s;
    if (ops->describe_source) {
        cpu->source_context=s;
        cpu->source_view=source_view;
        cpu->publish_context=s;
        cpu->publish=cup_opening_camera_pass_3ds_publish;
    }
    *out=(CupOpeningSceneFrameServices){.context=s,.compose=compose,.active=cup_opening_camera_pass_3ds_current,
        .finish=finish,.unity=unity,.cpu=cpu};
    return 1;
}
