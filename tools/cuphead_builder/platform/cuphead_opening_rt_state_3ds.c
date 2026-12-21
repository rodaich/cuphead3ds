#include "cuphead_opening_rt_state_3ds.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_objects.h"

static int layout(const CupOpeningRasterSurface *r)
{
    return r && r->rgba && r->width==CUP_OPENING_SCANOUT_W && r->height==CUP_OPENING_SCANOUT_H &&
        r->stride==4u*r->width && r->bytes==CUP_OPENING_SCANOUT_RGBA_BYTES &&
        r->bytes<=UINTPTR_MAX-(uintptr_t)r->rgba;
}
static int disjoint(const CupOpeningRasterSurface *a,const CupOpeningRasterSurface *b)
{
    return layout(a) && layout(b) &&
        ((uintptr_t)a->rgba+a->bytes<=(uintptr_t)b->rgba || (uintptr_t)b->rgba+b->bytes<=(uintptr_t)a->rgba);
}
static int wrapper_live(const CupOpeningRt3ds *r,uint32_t g)
{
    return r && r->owner==r && g && g==r->generation && g==cup_rt_generation() &&
        r->wrapper && cup_rt_typeof(r->wrapper)==CUP_U_OPENING_RENDER_TEXTURE &&
        cup_u_is_known_object(r->wrapper,CUP_U_OPENING_RENDER_TEXTURE) && !cup_u_equal(r->wrapper,0);
}
int cup_opening_rt_3ds_open(CupOpeningRt3ds *r,const CupOpeningRasterSurface *rows,
    uint32_t format,uint32_t proof,uint8_t filter,uint8_t wrap_u,uint8_t wrap_v)
{
    const uint32_t g=cup_rt_generation();
    if (!r || r->owner || r->bank || !g || !layout(rows) ||
        format!=0u || proof!=CUP_OPENING_RT_PROOF || filter>1u || wrap_u>3u || wrap_v>3u)
        return 0;
    unsigned char *wrapper=cup_rt_new(CUP_U_OPENING_RENDER_TEXTURE,4u);
    if (!wrapper || !cup_u_register(wrapper,wrapper)) return 0;
    *r=(CupOpeningRt3ds){.owner=r,.wrapper=wrapper,.rows=*rows,.generation=g,
        .format=format,.proof=proof,.filter=filter,.wrap_u=wrap_u,.wrap_v=wrap_v};
    return 1;
}
int cup_opening_rt_3ds_close(CupOpeningRt3ds *r)
{
    if (!r || r->owner!=r || r->bank ||
        (r->generation==cup_rt_generation() &&
         (!cup_u_is_known_object(r->wrapper,CUP_U_OPENING_RENDER_TEXTURE) ||
          (!cup_u_equal(r->wrapper,0) && !cup_u_finalize_destroy(r->wrapper)))))
        return 0;
    *r=(CupOpeningRt3ds){0};
    return 1;
}
static int mounted_rows(const CupOpeningTargets3ds *r)
{
    const CupOpeningSurfaces3ds *m=r->surfaces;
    return m && m->owner==m && m->registry==r && m->generation==r->generation &&
        !m->busy && m->rows==r->source_rows && m->rows_bytes==CUP_OPENING_SCANOUT_RGBA_BYTES &&
        layout(&m->destination);
}
int cup_opening_rt_bank_3ds_bind_mounted(CupOpeningRtBank3ds *b,CupOpeningTargets3ds *r,
    CupOpeningRt3ds *s,CupOpeningRt3ds *i,CupOpeningRt3ds *t)
{
    const uint32_t g=cup_rt_generation();
    if (!b || b->owner || !r || r->owner!=r || r->generation!=g || !r->lease ||
        r->lease->busy || r->lease->held.frame || r->resolving || !mounted_rows(r) ||
        !wrapper_live(s,g) || !wrapper_live(i,g) || !wrapper_live(t,g) || s->bank || i->bank || t->bank ||
        s->wrapper==i->wrapper || t->wrapper==s->wrapper || t->wrapper==i->wrapper ||
        s->rows.rgba!=r->source_rows || t->rows.rgba!=r->surfaces->destination.rgba ||
        !disjoint(&s->rows,&i->rows) || !disjoint(&t->rows,&s->rows) || !disjoint(&t->rows,&i->rows))
        return 0;
    *b=(CupOpeningRtBank3ds){b,r,s,i,t,g};
    s->bank=i->bank=t->bank=b;
    return 1;
}
int cup_opening_rt_bank_3ds_unbind(CupOpeningRtBank3ds *b)
{
    if (!b || b->owner!=b || b->source->bank!=b || b->intermediate->bank!=b || b->terminal->bank!=b)
        return 0;
    const CupOpeningTargets3ds *r=b->registry;
    if (r->owner==r && (r->resolving || !r->lease || r->lease->busy || r->lease->held.frame ||
        r->boot->opening_drawing || r->boot->opening_frame.busy))
        return 0;
    b->source->bank=b->intermediate->bank=b->terminal->bank=0;
    *b=(CupOpeningRtBank3ds){0};
    return 1;
}
int cup_opening_rt_bank_3ds_resolve(void *ctx,const CupOpeningCameraComponents *camera,
    uint32_t g,uint32_t e,uint32_t frame,unsigned char **source,unsigned char **destination,
    const CupOpeningRasterSurface **surface)
{
    CupOpeningRtBank3ds *b=ctx;
    if (!b || b->owner!=b || g!=b->generation || !camera || !camera->camera || !camera->effect ||
        !camera->renderer_camera || !source || !destination || source==destination || !surface) return 0;
    const CupOpeningTargets3ds *r=b->registry;
    if (r->owner!=r || r->generation!=g || !r->resolving || !mounted_rows(r) ||
        !r->boot->opening_drawing || !r->boot->session.busy ||
        r->boot->session.phase!=CUP_ORIGINAL_BOOT_OPENING ||
        !e || e!=r->boot->session.boot_epoch || !frame || frame!=r->boot->session.frame ||
        !wrapper_live(b->source,g) || !wrapper_live(b->intermediate,g) || !wrapper_live(b->terminal,g) ||
        b->source->bank!=b || b->intermediate->bank!=b || b->terminal->bank!=b ||
        b->source->rows.rgba!=r->source_rows || b->terminal->rows.rgba!=r->surfaces->destination.rgba)
        return 0;
    *source=b->source->wrapper;
    *destination=b->terminal->wrapper;
    *surface=0; /* Registry selects and validates the mounted terminal rows. */
    return CUP_OPENING_TARGET_SURFACE_OWNED;
}
static CupOpeningRt3ds *live_target(CupOpeningRtBank3ds *b,const CupOpeningSceneTargets *t,
    const CupOpeningChainTarget *key)
{
    if (!b || b->owner!=b || !t || !key || !t->frame || t->generation!=b->generation) return 0;
    CupOpeningTargets3ds *r=b->registry;
    const uint32_t revision=cup_u_scene_membership_world_revision(b->generation);
    CupOpeningRasterSurface dst={0};
    if (r->owner!=r || r->generation!=b->generation || !mounted_rows(r) || !revision || r->scene_revision!=revision ||
        b->source->wrapper!=t->source || b->source->rows.rgba!=r->source_rows ||
        b->terminal->wrapper!=t->destination || !wrapper_live(b->terminal,b->generation) ||
        b->terminal->bank!=b ||
        !cup_opening_targets_3ds_plain_destination(r,t,&dst) ||
        dst.rgba!=b->terminal->rows.rgba || !disjoint(&dst,&b->source->rows) || !disjoint(&dst,&b->intermediate->rows) ||
        revision!=cup_u_scene_membership_world_revision(b->generation))
        return 0;
    CupOpeningRt3ds *entry=key->texture==t->source?b->source:b->intermediate;
    if (entry->bank!=b || entry->wrapper!=key->texture || entry->rows.rgba!=key->backing ||
        !wrapper_live(entry,b->generation)) return 0;
    return entry;
}
int cup_opening_rt_bank_3ds_describe(void *ctx,const CupOpeningSceneTargets *t,
    const CupOpeningChainTarget *target,CupOpeningRtState3ds *out)
{
    CupOpeningRtBank3ds *b=ctx;
    if (!out) return 0;
    CupOpeningRt3ds *entry=live_target(b,t,target);
    if (!entry) return 0;
    *out=(CupOpeningRtState3ds){*target,t->generation,t->epoch,t->frame,b->registry->scene_revision,
        entry->rows.width,entry->rows.height,entry->format,entry->proof,
        entry->filter,entry->wrap_u,entry->wrap_v};
    return 1;
}
int cup_opening_rt_bank_3ds_set_filter(void *ctx,const CupOpeningSceneTargets *t,
    const CupOpeningRtState3ds *prior,uint32_t value)
{
    CupOpeningRtBank3ds *b=ctx;
    if (!prior || value>1u) return 0;
    CupOpeningRt3ds *entry=live_target(b,t,&prior->target);
    if (!entry || prior->generation!=t->generation || prior->epoch!=t->epoch || prior->frame!=t->frame ||
        prior->revision!=b->registry->scene_revision || prior->width!=entry->rows.width ||
        prior->height!=entry->rows.height || prior->format!=entry->format || prior->proof!=entry->proof ||
        prior->filter!=entry->filter || prior->wrap_u!=entry->wrap_u || prior->wrap_v!=entry->wrap_v)
        return 0;
    entry->filter=(uint8_t)value;
    return 1;
}

int cup_opening_rt_camera_3ds_bind(CupOpeningRtCamera3ds *route,CupOpeningRtBank3ds *bank,
    void *graphics,CupOpeningDescribeCameraSource describe,CupOpeningAttestPlain attest)
{
    if (!route || route->owner || !bank || bank->owner || !graphics ||
        graphics==(void *)route || graphics==(void *)bank || !describe || !attest ||
        describe==cup_opening_rt_camera_3ds_describe || attest==cup_opening_rt_camera_3ds_attest)
        return 0;
    *route=(CupOpeningRtCamera3ds){route,bank,graphics,describe,attest};
    return 1;
}

static int camera_route_ready(const CupOpeningRtCamera3ds *r)
{
    return r && r->owner==r && r->bank && r->bank->owner==r->bank &&
        r->bank->generation==cup_rt_generation() && r->bank->registry->owner==r->bank->registry;
}

int cup_opening_rt_camera_3ds_describe(void *ctx,const CupOpeningCpuTicket *ticket,
    const CupOpeningSampleRoute *sample,const unsigned char *texture,CupOpeningCameraSourceBinding *out)
{
    const CupOpeningRtCamera3ds *r=ctx;
    return camera_route_ready(r) && r->describe(r->graphics,ticket,sample,texture,out)==1;
}

int cup_opening_rt_camera_3ds_attest(void *ctx,const CupOpeningSceneTargets *ticket,uint32_t *out)
{
    const CupOpeningRtCamera3ds *r=ctx;
    return camera_route_ready(r) && r->attest(r->graphics,ticket,out)==1;
}

int cup_opening_rt_camera_3ds_resolve(void *ctx,const CupOpeningCameraComponents *camera,
    uint32_t g,uint32_t e,uint32_t frame,unsigned char **source,unsigned char **destination,
    const CupOpeningRasterSurface **surface)
{
    const CupOpeningRtCamera3ds *r=ctx;
    return camera_route_ready(r) ? cup_opening_rt_bank_3ds_resolve(r->bank,camera,g,e,frame,
        source,destination,surface) : 0;
}

int cup_opening_rt_camera_3ds_effect_renderer(const CupOpeningRtCamera3ds *r,
    CupOpeningEffectRenderer3ds *renderer)
{
    if (!camera_route_ready(r) || !renderer || renderer->target_context ||
        renderer->describe_target || renderer->set_target_filter ||
        r->bank->registry->boot->attempted) return 0;
    renderer->target_context=r->bank;
    renderer->describe_target=cup_opening_rt_bank_3ds_describe;
    renderer->set_target_filter=cup_opening_rt_bank_3ds_set_filter;
    return 1;
}
