#include "cuphead_opening_render_draw.h"
#include <assert.h>
#include "cuphead_boot_settings.h"

static unsigned char fx,src,dst,submit_owner,unity_owner,settings_data,foreign,resource_owner;
static unsigned mode,queries,fallbacks,submissions,settings_calls,filters;
static uint32_t generation=1;
static unsigned checks, legacy_checks;

static int resource_patch(void *ctx,unsigned char *fx_arg,uint32_t *out)
{
    assert(ctx==&resource_owner && fx_arg==&fx);
    ++checks;
    *out=mode==10 ? 2u : 0u;
    if (mode==9) ++generation;
    return mode!=8;
}
static int legacy_check(void *ctx,unsigned char *fx_arg,uint32_t *out)
{
    assert(ctx==&unity_owner && fx_arg==&fx);
    ++legacy_checks;
    *out=0;
    return 1;
}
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
uint32_t cup_rt_typeof(const unsigned char *p)
{ return p==&settings_data ? CUP_BOOT_SETTINGS_TYPE : 0; }
static int settings(void *c,uint32_t g,uint32_t e,unsigned char **out)
{
    assert(active(c,g,e));
    ++settings_calls;
    *out=mode==6 ? &foreign : &settings_data;
    return mode!=7;
}
static int filter(void *c,const unsigned char *data,uint32_t *out)
{
    assert(c==&unity_owner && data==&settings_data);
    ++filters;
    *out=2;
    return 1;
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
int cup_opening_material_grain(CupOpeningMaterial *m,const unsigned char *o,const unsigned char *k,
    const unsigned char *t)
{ (void)m;(void)o;(void)k;(void)t;assert(0);return 0; }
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
    if (mode>=8) {
        uint32_t ready=99;
        if (!s->check_resources(s->context,effect,&ready)) {
            assert(ready==99);
            return 0;
        }
        assert((mode==11 || mode==12) && ready==0);
        return s->blit_plain(s->context,source,destination);
    }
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
    if (mode>=5) {
        unsigned char *data=0;
        uint32_t word=0;
        assert(!s->settings_filter(s->context,&settings_data,&word) && !word);
        if (!s->settings(s->context,&data)) {
            assert(mode>=6 && !data);
            return 0;
        }
        assert(mode==5 && data==&settings_data);
        assert(s->settings(s->context,&data) && data==&settings_data);
        assert(!s->settings_filter(s->context,&foreign,&word) && !word);
        assert(s->settings_filter(s->context,data,&word) && word==2);
    }
    return s->blit_plain(s->context,source,destination);
}

int main(void)
{
    const CupStartFxRender b={.context=&unity_owner,.texture_width=fallback,.texture_height=fallback,.settings_filter=filter,.check_resources=legacy_check};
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
    for (mode=5;mode<=7;++mode) {
        queries=0;
        assert(cup_opening_render_draw_with_scene_services(&draw,&b,&submit_owner,active,submit_never,
            submit,extent,settings,2,&fx,&src,&dst)==(mode==5));
    }
    assert(submissions==3 && settings_calls==4 && filters==1 && fallbacks==2);
    draw.resources.context=&resource_owner;
    mode=8;
    assert(!cup_opening_render_draw_with_submissions(&draw,&b,&submit_owner,active,submit_never,
        submit,2,&fx,&src,&dst) && !checks && !legacy_checks);
    draw.resources.check=resource_patch;
    for (;mode<=11;++mode)
        assert(cup_opening_render_draw_with_submissions(&draw,&b,&submit_owner,active,submit_never,
            submit,2,&fx,&src,&dst)==(mode==11));
    assert(checks==4 && !legacy_checks && submissions==4);
    draw.resources=(CupOpeningRenderResources){0};
    assert(cup_opening_render_draw_with_submissions(&draw,&b,&submit_owner,active,submit_never,
        submit,2,&fx,&src,&dst) && legacy_checks==1 && submissions==5);
    return 0;
}
