#include "cuphead_opening_targets_3ds.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"

static int apart(const void *a,size_t na,const void *b,size_t nb)
{
    const uintptr_t x=(uintptr_t)a,y=(uintptr_t)b;
    return a && b && na && nb && na<=UINTPTR_MAX-x && nb<=UINTPTR_MAX-y &&
        (x+na<=y || y+nb<=x);
}

static int mounted(const CupOpeningTargets3ds *s)
{
    const CupOpeningSurfaces3ds *m=s->surfaces;
    return m && m->owner==m && !m->busy && m->registry==s &&
        m->generation==s->generation && s->offscreen==&m->offscreen &&
        s->scanout==&m->scanout && m->rows_bytes==CUP_OPENING_SCANOUT_RGBA_BYTES &&
        m->rows && m->rows==m->scratch && m->rows==s->source_rows;
}

static int fx_storage_current(const CupOpeningTargets3ds *s)
{
    const CupOpeningFxViews *fx=s->fx_views;
    return !s->resolve || (fx && s->fx_encoded && s->fx_rgba &&
        fx->encoded==s->fx_encoded && fx->rgba==s->fx_rgba &&
        fx->encoded_capacity==s->fx_encoded_bytes && fx->rgba_capacity==s->fx_rgba_bytes);
}

static int scaled_storage(const CupOpeningTargets3ds *s,const CupOpeningRasterSurface *d)
{
    const C3D_RenderTarget *rt=s->offscreen->target;
    const size_t n=CUP_OPENING_RT_BYTES;
    if (!rt || rt->linked || !s->offscreen->linear || ((uintptr_t)s->offscreen->linear&127u) ||
        rt->frameBuf.width!=CUP_OPENING_RT_WIDTH || rt->frameBuf.height!=CUP_OPENING_RT_HEIGHT ||
        rt->frameBuf.colorFmt!=GPU_RB_RGBA8 || rt->frameBuf.depthFmt!=GPU_RB_DEPTH24_STENCIL8 ||
        !d || d->width!=CUP_OPENING_SCANOUT_W || d->height!=CUP_OPENING_SCANOUT_H ||
        d->stride!=CUP_OPENING_SCANOUT_W*4u || d->bytes!=n) return 0;
    const void *slots[]={rt->frameBuf.colorBuf,rt->frameBuf.depthBuf,s->offscreen->linear,d->rgba,s->scanout->bgr};
    for (unsigned i=0;i<sizeof slots/sizeof slots[0];++i)
        for (unsigned j=0;j<i;++j)
            if (!apart(slots[i],i==4 ? CUP_OPENING_SCANOUT_BYTES : n,slots[j],n)) return 0;
    if (s->surfaces) {
        if (!mounted(s)) return 0;
        for (unsigned i=0;i<sizeof slots/sizeof slots[0];++i)
            if (!apart(slots[i],i==4 ? CUP_OPENING_SCANOUT_BYTES : n,s->source_rows,n)) return 0;
    }
    return !s->resolve ||
        (apart(d->rgba,n,s->fx_encoded,s->fx_encoded_bytes) &&
         apart(d->rgba,n,s->fx_rgba,s->fx_rgba_bytes));
}

static int context_current(const CupOpeningTargets3ds *s,uint32_t g,uint32_t e)
{
    return s && s->owner==s && g && g==s->generation && g==cup_rt_generation() &&
        (!s->surfaces || mounted(s)) && fx_storage_current(s) && e && e==cup_u_scene_membership_world_epoch(g) &&
        s->boot->owner==s->boot && s->boot->generation==g && s->boot->session.boot_epoch==e &&
        s->offscreen->owner==s->offscreen && !s->offscreen->busy &&
        s->scanout->owner==s->scanout && s->scanout->scene==&s->boot->opening_frame &&
        s->scanout->camera==s->offscreen->camera && s->offscreen->camera &&
        s->scanout->awake==s->offscreen->awake && s->scanout->layout==s->offscreen->layout &&
        s->lease->owner==s->lease && s->lease->generation==g &&
        s->lease->read==cup_opening_targets_3ds_read && s->lease->context==s;
}

static int authored(const CupOpeningTargets3ds *s,uint32_t g,uint32_t e,CupOpeningCameraComponents *out)
{
    return s->offscreen->camera->generation==g && s->offscreen->camera->epoch==e &&
        cup_opening_camera_instance_read(s->offscreen->camera,s->offscreen->awake,s->offscreen->layout,out) &&
        out->camera && out->effect && out->renderer_camera;
}

static int same_camera(CupOpeningCameraComponents a,CupOpeningCameraComponents b)
{
    return a.camera==b.camera && a.effect==b.effect && a.renderer_camera==b.renderer_camera;
}

int cup_opening_targets_3ds_bind(CupOpeningTargets3ds *s,const CupOriginalDeviceBoot *boot,
    const CupOpeningOffscreen3ds *offscreen,const CupOpeningScanout3ds *scanout,CupOpeningTargetLease *lease)
{
    if (!s || s->owner || !boot || boot->attempted || !offscreen || !scanout ||
        scanout->owner!=scanout || scanout->scene!=&boot->opening_frame || !lease ||
        !cup_opening_target_lease_bind(lease,cup_opening_targets_3ds_read,s))
        return 0;
    *s=(CupOpeningTargets3ds){.owner=s,.boot=boot,.offscreen=offscreen,.scanout=scanout,
        .lease=lease,.generation=lease->generation};
    return 1;
}

int cup_opening_targets_3ds_mount(CupOpeningTargets3ds *s,const CupOriginalDeviceBoot *boot,
    CupOpeningSurfaces3ds *m,CupOpeningTargetLease *lease)
{
    if (!s || !boot || !m || m->owner!=m || m->busy || m->registry ||
        !m->generation || m->generation!=cup_rt_generation() ||
        !m->rows || m->rows!=m->scratch || m->rows_bytes!=CUP_OPENING_SCANOUT_RGBA_BYTES ||
        m->offscreen.owner!=&m->offscreen || m->scanout.owner!=&m->scanout ||
        m->offscreen.camera!=m->scanout.camera || !m->offscreen.camera ||
        !apart(m->rows,m->rows_bytes,m->scanout.bgr,CUP_OPENING_SCANOUT_BYTES) ||
        !cup_opening_targets_3ds_bind(s,boot,&m->offscreen,&m->scanout,lease)) return 0;
    m->registry=s;
    s->surfaces=m;
    s->source_rows=m->rows;
    return 1;
}

int cup_opening_targets_3ds_unmount(CupOpeningTargets3ds *s)
{
    if (!s || s->owner!=s || !mounted(s) || s->resolving ||
        !s->generation || s->generation!=cup_rt_generation() ||
        s->offscreen->busy || s->scanout->busy || s->scanout->staged.frame ||
        s->boot->opening_drawing || s->boot->session.busy || s->boot->opening_frame.busy ||
        s->lease->owner!=s->lease || s->lease->context!=s ||
        s->lease->read!=cup_opening_targets_3ds_read || s->lease->generation!=s->generation ||
        s->lease->busy || s->lease->held.frame) return 0;
    s->surfaces->registry=NULL;
    *s->lease=(CupOpeningTargetLease){0};
    *s=(CupOpeningTargets3ds){0};
    return 1;
}

static int register_pair(CupOpeningTargets3ds *s,uint32_t epoch,uint32_t frame,unsigned char *source,
    unsigned char *destination,const CupOpeningRasterSurface *d)
{
    CupOpeningCameraComponents camera;
    if (!s || s->resolving || !context_current(s,s->generation,epoch) || (s->epoch && epoch!=s->epoch) ||
        !frame || frame!=s->boot->session.frame || frame<=s->registered_frame ||
        (s->offscreen->generation==s->generation && frame<=s->offscreen->last_frame) ||
        s->lease->held.frame || s->lease->busy || !s->boot->session.busy ||
        s->boot->session.phase!=CUP_ORIGINAL_BOOT_OPENING ||
        !authored(s,s->generation,epoch,&camera) || !scaled_storage(s,d) ||
        !source || !destination || source==destination ||
        cup_rt_typeof(source)!=CUP_U_OPENING_RENDER_TEXTURE ||
        cup_rt_typeof(destination)!=CUP_U_OPENING_RENDER_TEXTURE)
        return 0;
    const uint32_t revision=cup_u_scene_membership_world_revision(s->generation);
    if (!revision) return 0;
    s->camera=camera;
    s->target=s->offscreen->target;
    s->depth=s->target->frameBuf.depthBuf;
    s->linear=s->offscreen->linear;
    s->destination=d;
    s->pair=(CupOpeningTargetPair){source,destination,s->target->frameBuf.colorBuf,d->rgba,frame};
    s->epoch=epoch;
    s->registered_frame=frame;
    s->scene_revision=revision;
    return 1;
}

int cup_opening_targets_3ds_register(CupOpeningTargets3ds *s,uint32_t epoch,uint32_t frame,unsigned char *source,
    unsigned char *destination,const CupOpeningRasterSurface *d)
{
    return s && !s->resolve && register_pair(s,epoch,frame,source,destination,d);
}

static int opening_scope(const CupOpeningTargets3ds *s,uint32_t g,uint32_t e,uint32_t frame)
{
    return context_current(s,g,e) && s->boot->opening_drawing &&
        s->boot->session.busy && s->boot->session.phase==CUP_ORIGINAL_BOOT_OPENING &&
        frame && frame==s->boot->session.frame && frame>s->registered_frame &&
        (!s->epoch || e==s->epoch) && s->boot->opening_frame.owner==&s->boot->opening_frame &&
        s->boot->opening_frame.busy && !s->boot->opening_frame.failed &&
        frame==s->boot->opening_frame.last_frame && !s->lease->busy && !s->lease->held.frame;
}

int cup_opening_targets_3ds_reserve(void *ctx,const CupOpeningCameraComponents *camera,
    uint32_t g,uint32_t e,uint32_t frame,unsigned char **source,unsigned char **destination)
{
    CupOpeningTargetLease *lease=ctx;
    CupOpeningCameraComponents actual;
    if (!lease || lease->owner!=lease || lease->read!=cup_opening_targets_3ds_read ||
        !camera || !source || !destination || source==destination) return 0;
    CupOpeningTargets3ds *s=lease->context;
    if (!s || s->lease!=lease || !s->resolve || !s->resolve_context || s->resolving ||
        !opening_scope(s,g,e,frame) || !authored(s,g,e,&actual) || !same_camera(actual,*camera)) return 0;
    const CupOpeningCameraComponents expected=actual;
    const CupOpeningResolveTargets resolve=s->resolve;
    void *context=s->resolve_context;
    const uint32_t revision=cup_u_scene_membership_world_revision(g);
    const CupOpeningRasterSurface *d=0;
    unsigned char *src=0,*dst=0;
    if (!revision) return 0;
    s->resolving=1;
    const int found=resolve(context,&actual,g,e,frame,&src,&dst,&d);
    s->resolving=0;
    if ((found!=CUP_OPENING_TARGET_EXTERNAL && found!=CUP_OPENING_TARGET_SURFACE_OWNED) ||
        s->resolve!=resolve || s->resolve_context!=context ||
        !opening_scope(s,g,e,frame) || revision!=cup_u_scene_membership_world_revision(g) ||
        !authored(s,g,e,&actual) || !same_camera(actual,expected)) return 0;
    if (found==CUP_OPENING_TARGET_SURFACE_OWNED) {
        if (d || !mounted(s)) return 0;
        d=&s->surfaces->destination;
    }
    const CupOpeningTargets3ds prior=*s;
    if (!register_pair(s,e,frame,src,dst,d)) return 0;
    if (cup_opening_target_lease_reserve(lease,&expected,g,e,frame,source,destination)) return 1;
    *s=prior;
    return 0;
}

int cup_opening_targets_3ds_read(void *ctx,const CupOpeningCameraComponents *camera,uint32_t g,
    uint32_t e,uint32_t frame,CupOpeningTargetPair *out)
{
    const CupOpeningTargets3ds *s=ctx;
    CupOpeningCameraComponents observed;
    if (!out || !camera || !context_current(s,g,e) || e!=s->epoch || !s->pair.revision || frame!=s->registered_frame ||
        !s->scene_revision || s->scene_revision!=cup_u_scene_membership_world_revision(g) ||
        !s->boot->opening_drawing || !s->boot->session.busy ||
        s->boot->session.phase!=CUP_ORIGINAL_BOOT_OPENING || !frame || frame!=s->boot->session.frame ||
        !s->boot->opening_frame.busy || s->boot->opening_frame.failed ||
        frame!=s->boot->opening_frame.last_frame ||
        !same_camera(*camera,s->camera) || !authored(s,g,e,&observed) || !same_camera(observed,s->camera) ||
        s->offscreen->target!=s->target || s->offscreen->linear!=s->linear ||
        !scaled_storage(s,s->destination) || s->target->frameBuf.colorBuf!=s->pair.source_view ||
        s->target->frameBuf.depthBuf!=s->depth || s->destination->rgba!=s->pair.destination_view ||
        cup_rt_typeof(s->pair.source)!=CUP_U_OPENING_RENDER_TEXTURE ||
        cup_rt_typeof(s->pair.destination)!=CUP_U_OPENING_RENDER_TEXTURE ||
        s->scene_revision!=cup_u_scene_membership_world_revision(g))
        return 0;
    *out=s->pair;
    return 1;
}

int cup_opening_targets_3ds_output(void *ctx,const CupOpeningCpuTicket *ticket,const CupOpeningRasterSurface *r)
{
    const CupOpeningTargets3ds *s=ctx;
    CupOpeningTargetPair pair;
    if (!s || s->owner!=s || !ticket || !r || !s->destination || s->lease->busy) return 0;
    const CupOpeningSceneTargets *t=&s->lease->held;
    return t->frame && t->frame==ticket->frame && t->generation==ticket->generation &&
        t->epoch==ticket->epoch && t->source==ticket->source && t->destination==ticket->destination &&
        cup_opening_targets_3ds_read(ctx,&s->camera,t->generation,t->epoch,t->frame,&pair) &&
        r->rgba==pair.destination_view && r->width==s->destination->width &&
        r->height==s->destination->height && r->stride==s->destination->stride &&
        r->bytes==s->destination->bytes;
}

int cup_opening_targets_3ds_plain_destination(void *ctx,const CupOpeningSceneTargets *t,
    CupOpeningRasterSurface *out)
{
    const CupOpeningTargets3ds *s=ctx;
    CupOpeningTargetPair pair;
    if (!s || s->owner!=s || !t || !out || !s->destination || s->lease->busy ||
        t!=&s->boot->opening_frame.targets || !t->frame) return 0;
    const CupOpeningSceneTargets *h=&s->lease->held;
    if (t->frame!=h->frame || t->generation!=h->generation || t->epoch!=h->epoch ||
        t->effect!=h->effect || t->source!=h->source || t->destination!=h->destination ||
        !cup_opening_targets_3ds_read(ctx,&s->camera,t->generation,t->epoch,t->frame,&pair))
        return 0;
    *out=*s->destination;
    return 1;
}
