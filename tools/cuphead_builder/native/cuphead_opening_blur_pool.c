#include "cuphead_opening_blur_pool.h"
#include "cuphead_opening_target_lease.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

/* UnityEngine.RenderTextureFormat.ARGB32 = 0 in the original CoreModule.
 * This only admits an original, explicitly observed format result. It is
 * not inferred from the layout of the SDK's RGBA8 backing. */
enum { ORIGINAL_ARGB32=0, RESERVED=1, FIRST_DONE=2, FINAL_DONE=3 };
static int layout(const CupOpeningRasterSurface *r)
{
    return r && r->rgba && r->width && r->height && r->width<=4096u && r->height<=4096u &&
        r->stride==4u*r->width && r->bytes==(size_t)r->stride*r->height &&
        r->bytes<=UINTPTR_MAX-(uintptr_t)r->rgba;
}
static int shape(CupOpeningRasterSurface a,CupOpeningRasterSurface b)
{
    return a.width==b.width && a.height==b.height && a.stride==b.stride && a.bytes==b.bytes;
}
static int apart(CupOpeningRasterSurface a,const void *b,size_t n)
{
    uintptr_t x=(uintptr_t)a.rgba,y=(uintptr_t)b;
    return b && n && n<=UINTPTR_MAX-y && (x+a.bytes<=y || y+n<=x);
}
static int live(const unsigned char *r)
{
    return r && cup_rt_typeof(r)==CUP_U_OPENING_RENDER_TEXTURE &&
        cup_u_is_known_object(r,CUP_U_OPENING_RENDER_TEXTURE) && !cup_u_equal((unsigned char *)r,0);
}
static int current(CupOpeningBlurPool *s)
{
    return s && s->owner==s && s->busy && s->generation==cup_rt_generation() &&
        live(s->wrapper) && live(s->source_handle) && live(s->destination_handle) &&
        s->current(s->at)==1 && s->generation==cup_rt_generation();
}
static int acquire(void *v,uint32_t width,uint32_t height,uint32_t depth,uint32_t format,
                  unsigned char **texture,uint32_t *lease)
{
    CupOpeningBlurPool *s=v;
    if (!current(s) || !texture || !lease || s->lease || s->phase || s->serial==UINT32_MAX ||
        depth || format!=ORIGINAL_ARGB32 || width!=s->temporary.width || height!=s->temporary.height)
        return 0;
    s->phase=RESERVED;
    *texture=s->wrapper;
    *lease=s->lease=++s->serial;
    return 1;
}
static int drop(void *v,uint32_t lease,int success)
{
    CupOpeningBlurPool *s=v;
    if (!s || s->owner!=s || !s->busy || !lease || lease!=s->lease) return 0;
    const int complete=success && s->phase==FINAL_DONE && current(s);
    s->lease=0;
    s->phase=0;
    s->completed=(uint8_t)complete;
    return !success || complete;
}
static int access(CupOpeningBlurPool *s,const CupOpeningBlurTicket *t)
{
    return t && current(s) && s->lease && t->temporary_lease==s->lease &&
        t->temporary==s->wrapper && t->camera_source==s->source_handle &&
        t->final_target==s->destination_handle && t->frame==s->frame && t->epoch==s->epoch &&
        t->generation==s->generation && t->pass<4 &&
        (t->pass ? s->phase==FIRST_DONE : s->phase==RESERVED);
}

int cup_opening_blur_pool_views(CupOpeningBlurPool *s,const CupOpeningBlurTicket *t,
                                CupOpeningRasterSurface *src,CupOpeningRasterSurface *dst)
{
    if (!src || !dst || src==dst || !access(s,t)) return 0;
    *src=t->pass?s->temporary:s->source;
    *dst=t->pass?s->destination:s->temporary;
    return 1;
}
static int sample(void *v,const CupOpeningBlurTicket *t,const CupOpeningSampler *b)
{
    CupOpeningRasterSurface src={0},dst={0};
    if (!b || !b->mips || b->count!=1 || !cup_opening_blur_pool_views(v,t,&src,&dst)) return 0;
    const CupOpeningMip *m=b->mips;
    return m->pixels==src.rgba && m->width==src.width && m->height==src.height &&
           m->stride==src.stride && m->bytes==src.bytes;
}
static int admit(void *v,const CupOpeningBlurTicket *t,const CupOpeningRasterSurface *d)
{
    CupOpeningRasterSurface src={0},dst={0};
    return d && cup_opening_blur_pool_views(v,t,&src,&dst) &&
        d->rgba==dst.rgba && shape(*d,dst);
}
static int stage(void *v,const CupOpeningBlurTicket *t,const CupOpeningRasterSurface *d)
{
    CupOpeningBlurPool *s=v;
    if (!admit(v,t,d)) return 0;
    s->phase=t->pass?FINAL_DONE:FIRST_DONE;
    return 1;
}
int cup_opening_blur_pool_bind(CupOpeningBlurPool *s,const CupOpeningRasterSurface *r)
{
    const uint32_t g=cup_rt_generation();
    if (!s || s->owner || !g || !layout(r)) return 0;
    /* The payload is opaque, not a reconstructed Unity RT layout. */
    unsigned char *wrapper=cup_rt_new(CUP_U_OPENING_RENDER_TEXTURE,4);
    if (!wrapper || !cup_u_register(wrapper,wrapper)) return 0;
    *s=(CupOpeningBlurPool){.owner=s,.wrapper=wrapper,.temporary=*r,.generation=g};
    return 1;
}
int cup_opening_blur_pool_close(CupOpeningBlurPool *s)
{
    if (!s || s->owner!=s || s->busy || s->lease) return 0;
    if (s->generation==cup_rt_generation() && !cup_u_finalize_destroy(s->wrapper)) return 0;
    *s=(CupOpeningBlurPool){0};
    return 1;
}

int cup_opening_blur_pool_run(CupOpeningBlurPool *s,CupOpeningBlurRender *r,CupOpeningBlurSubmit *b,
    uint32_t epoch,uint32_t frame,unsigned char *effect,unsigned char *from,unsigned char *to,
    const CupOpeningRasterSurface *src,const CupOpeningRasterSurface *dst,
    const CupOpeningBlurProtected *ranges,size_t count,int (*bound)(void *),void *context)
{
    if (!s || s->owner!=s || s->busy || s->lease || !r || r->busy || !b || b->busy || !bound ||
        !epoch || !frame || frame<=s->frame || s->generation!=cup_rt_generation() || !effect ||
        !layout(&s->temporary) || !layout(src) || !layout(dst) || !shape(*src,s->temporary) ||
        !shape(*dst,s->temporary) || !apart(*src,dst->rgba,dst->bytes) ||
        !apart(s->temporary,src->rgba,src->bytes) || !apart(s->temporary,dst->rgba,dst->bytes) ||
        !from || !to || from==to || from==s->wrapper || to==s->wrapper ||
        count>16u || (count && !ranges)) return 0;
    for (size_t i=0;i<count;++i)
        if (!apart(s->temporary,ranges[i].address,ranges[i].bytes)) return 0;
    s->busy=1;
    s->frame=frame;
    s->epoch=epoch;
    s->source=*src;
    s->destination=*dst;
    s->source_handle=from;
    s->destination_handle=to;
    s->current=bound;
    s->at=context;
    s->completed=0;
    const uint32_t pre_serial=s->serial;

    const CupOpeningBlurRender prior_render=*r;
    const CupOpeningBlurSubmit prior_submit=*b;
    r->target_context=b->target_context=s;
    r->acquire=acquire;
    r->drop=drop;
    b->admit=admit;
    b->stage=stage;
    b->admit_source=sample;
    b->complete_first_pass=1;
    const int ok=current(s) &&
        cup_opening_blur_render_submit_original(r,frame,epoch,effect,from,to,b) &&
        !s->lease && (!s->phase) && (s->completed || s->serial==pre_serial) && current(s);
    const int leak=s->lease!=0;
    if (leak) (void)drop(s,s->lease,0);
    *r=prior_render;
    *b=prior_submit;
    s->source_handle=s->destination_handle=0;
    s->source=s->destination=(CupOpeningRasterSurface){0};
    s->at=0;
    s->current=0;
    s->busy=0;
    return ok && !leak;
}
