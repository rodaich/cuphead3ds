#include "cuphead_opening_render_draw.h"
#include <assert.h>

static unsigned char fx,src,dst,submit_owner,unity_owner;
static unsigned mode,queries,fallbacks,submissions;
static uint32_t generation=1;
uint32_t cup_rt_generation(void) { return generation; }

static int active(void *c,uint32_t gen,uint32_t epoch)
{
    return c==&submit_owner && gen==generation && epoch==2;
}
static int fallback(void *c,const unsigned char *t,uint32_t *out)
{
    assert(c==&unity_owner && t==&src);
    ++fallbacks;
    *out=88;
    return 1;
}
static int extent(void *c,uint32_t g,uint32_t e,const unsigned char *t,uint32_t *w,uint32_t *h)
{
    assert(active(c,g,e) && t==&src);
    ++queries;
    *w=400;*h=240;
    if (mode==2 && queries==2) *h=241;
    if (mode==3) ++generation;
    return mode!=1;
}
static int submit_never(void *c,uint32_t g,uint32_t e,unsigned char *s,unsigned char *d,
    unsigned char *m,uint32_t p,const CupOpeningMaterial *n)
{ (void)c;(void)g;(void)e;(void)s;(void)d;(void)m;(void)p;(void)n;return 0; }
static int submit(void *c,uint32_t g,uint32_t e,unsigned char *s,unsigned char *d)
{
    assert(active(c,g,e) && s==&src && d==&dst);
    ++submissions;
    return 1;
}

/* Numeric material is intentionally not invoked by this extent-only fixture. */
int cup_opening_material_begin(CupOpeningMaterial *m,const unsigned char *o,uint32_t e)
{ (void)m;(void)o;(void)e;assert(0);return 0; }
int cup_opening_material_seal(CupOpeningMaterial *m,const unsigned char *o,uint32_t e)
{ (void)m;(void)o;(void)e;assert(0);return 0; }
int cup_opening_material_vector(void *m,unsigned char *o,const unsigned char *k,const uint32_t v[4])
{ (void)m;(void)o;(void)k;(void)v;assert(0);return 0; }
int cup_opening_material_float(void *m,unsigned char *o,const unsigned char *k,uint32_t v)
{ (void)m;(void)o;(void)k;(void)v;assert(0);return 0; }

int cup_start_fx_render_original(const CupStartFxRender *s,unsigned char *effect,unsigned char *source,
    unsigned char *destination)
{
    assert(effect==&fx && source==&src && destination==&dst);
    uint32_t width=0,height=0;
    if (mode!=4) assert(!s->texture_width(s->context,destination,&width) && !width);
    if (!s->texture_width(s->context,source,&width)) {
        assert(!width);
        return 0;
    }
    if (!s->texture_height(s->context,source,&height)) {
        assert(!height);
        return 0;
    }
    assert(mode==4 ? width==88 && height==88 : width==400 && height==240);
    return s->blit_plain(s->context,source,destination);
}

int main(void)
{
    const CupStartFxRender b={.context=&unity_owner,.texture_width=fallback,.texture_height=fallback};
    CupOpeningRenderDraw draw={0};
    for (mode=0;mode<=4;++mode) {
        queries=0;
        unsigned before=fallbacks;
        const int ok=mode==4 ?
            cup_opening_render_draw_with_submissions(&draw,&b,&submit_owner,active,submit_never,
                                                      submit,2,&fx,&src,&dst) :
            cup_opening_render_draw_with_extent(&draw,&b,&submit_owner,active,submit_never,
                                                 submit,extent,2,&fx,&src,&dst);
        assert(!draw.busy && ok==(mode==0 || mode==4));
        assert(fallbacks-before==(mode==4 ? 2u : 0u));
    }
    assert(submissions==2);
    return 0;
}
