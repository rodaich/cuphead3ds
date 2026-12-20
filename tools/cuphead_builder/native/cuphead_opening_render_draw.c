#include "cuphead_opening_render_draw.h"
#include "cuphead_object_arena.h"
#include "cuphead_boot_settings.h"

typedef struct {
    const CupStartFxRender *backend;
    CupOpeningRenderResources resources;
    CupOpeningRenderActive active;
    CupOpeningRenderBlit submit;
    CupOpeningRenderPlain submit_plain;
    CupOpeningRenderExtent extent;
    CupOpeningRenderSettings get_settings;
    void *submission;
    uint32_t generation, epoch, width, height;
    unsigned char *effect, *src, *dst, *last_settings;
    CupOpeningMaterial numeric;
    uint8_t ended, success;
} Render;

static int active(Render *r) {
    return cup_rt_generation() == r->generation &&
           r->active(r->submission,r->generation,r->epoch) == 1 &&
           cup_rt_generation() == r->generation;
}
#define OPEN(name) (!r->ended && r->backend->name && active(r))
#define FORWARD(name,...) (OPEN(name) && r->backend->name(r->backend->context,__VA_ARGS__)==1 && active(r))

static int check(void *ctx,unsigned char *effect,uint32_t *ready) {
    Render *r = ctx;
    if (effect!=r->effect) return 0;
    if (!r->resources.check) return FORWARD(check_resources,effect,ready);
    uint32_t value=0;
    if (!ready || r->ended || !active(r) ||
        r->resources.check(r->resources.context,effect,&value)!=1 || value>1u || !active(r))
        return 0;
    *ready=value;
    return 1;
}
static int plain(void *ctx,unsigned char *src,unsigned char *dst) {
    Render *r = ctx;
    if (src!=r->src || dst!=r->dst || r->numeric.epoch || r->ended ||
        (!r->submit_plain && !r->backend->blit_plain) || !active(r)) return 0;
    r->ended=1;
    const int result=r->submit_plain ? r->submit_plain(r->submission,r->generation,r->epoch,src,dst) :
        r->backend->blit_plain(r->backend->context,src,dst);
    r->success=result==1 && active(r);
    return r->success;
}
#define TEXTURE(name) \
static int name(void *ctx,const unsigned char *tex,uint32_t *out) { \
    Render *r = ctx; \
    return FORWARD(name,tex,out); \
}
TEXTURE(texture_live)
#undef TEXTURE
static int texture_extent(Render *r,const unsigned char *tex,uint32_t *out,int height) {
    if (!r->extent)
        return height ? FORWARD(texture_height,tex,out) : FORWARD(texture_width,tex,out);
    if (!out || tex!=r->src || !tex || r->ended || !active(r)) return 0;
    uint32_t width=0,rows=0;
    if (r->extent(r->submission,r->generation,r->epoch,tex,&width,&rows)!=1 ||
        !width || !rows || width>0x7fffffffu || rows>0x7fffffffu || !active(r) ||
        (r->width && (r->width!=width || r->height!=rows))) return 0;
    r->width=width;r->height=rows;
    *out=height ? rows : width;
    return 1;
}
static int texture_width(void *ctx,const unsigned char *tex,uint32_t *out)
{ return texture_extent(ctx,tex,out,0); }
static int texture_height(void *ctx,const unsigned char *tex,uint32_t *out)
{ return texture_extent(ctx,tex,out,1); }

static int material_vector(void *ctx,unsigned char *m,const unsigned char *key,const uint32_t words[4]) {
    Render *r = ctx;
    if (!OPEN(material_vector) ||
        (!r->numeric.epoch && !cup_opening_material_begin(&r->numeric,m,r->epoch)) ||
        !cup_opening_material_vector(&r->numeric,m,key,words)) return 0;
    return FORWARD(material_vector,m,key,words);
}
static int material_float(void *ctx,unsigned char *m,const unsigned char *key,uint32_t word) {
    Render *r = ctx;
    return OPEN(material_float) && cup_opening_material_float(&r->numeric,m,key,word) &&
           FORWARD(material_float,m,key,word);
}
static int material_texture(void *ctx,unsigned char *m,const unsigned char *key,unsigned char *tex) {
    Render *r = ctx;
    return OPEN(material_texture) && cup_opening_material_grain(&r->numeric,m,key,tex) &&
        FORWARD(material_texture,m,key,tex);
}
static int settings(void *ctx,unsigned char **out) {
    Render *r = ctx;
    if (!r->get_settings) return FORWARD(settings,out);
    unsigned char *data=0;
    if (!out || r->ended || !active(r) ||
        r->get_settings(r->submission,r->generation,r->epoch,&data)!=1 || !active(r) ||
        cup_rt_typeof(data)!=CUP_BOOT_SETTINGS_TYPE) return 0;
    r->last_settings=data;
    *out=data;
    return 1;
}
static int filter(void *ctx,const unsigned char *s,uint32_t *out) {
    Render *r = ctx;
    return (!r->get_settings || (r->last_settings && r->last_settings==s)) &&
        FORWARD(settings_filter,s,out);
}
static int blit(void *ctx,unsigned char *src,unsigned char *dst,unsigned char *m,uint32_t pass) {
    Render *r = ctx;
    if (r->ended || src!=r->src || dst!=r->dst || pass>=3 || !active(r) ||
        !cup_opening_material_seal(&r->numeric,m,r->epoch)) return 0;
    r->ended=1;
    r->success=r->submit(r->submission,r->generation,r->epoch,src,dst,m,pass,&r->numeric)==1 &&
               active(r);
    return r->success;
}

int cup_opening_render_draw_with_scene_services(CupOpeningRenderDraw *draw,const CupStartFxRender *backend,
    void *submission,CupOpeningRenderActive bound,CupOpeningRenderBlit submit,CupOpeningRenderPlain submit_plain,
    CupOpeningRenderExtent extent,CupOpeningRenderSettings get_settings,uint32_t epoch,
    unsigned char *effect,unsigned char *src,unsigned char *dst) {
    if (!draw || draw->busy || !backend || !bound || !submit || !epoch || !effect ||
        (!!draw->resources.check!=!!draw->resources.context))
        return 0;
    draw->busy=1;
    Render s={.backend=backend,.resources=draw->resources,.active=bound,.submit=submit,.generation=cup_rt_generation(),
              .submission=submission,.submit_plain=submit_plain,.extent=extent,.get_settings=get_settings,.epoch=epoch,.effect=effect,.src=src,.dst=dst};
    const CupStartFxRender owned={.context=&s,.check_resources=check,.blit_plain=plain,
        .texture_live=texture_live,.texture_width=texture_width,.texture_height=texture_height,
        .material_vector=material_vector,.material_float=material_float,.material_texture=material_texture,
        .settings=settings,.settings_filter=filter,.blit_material=blit};
    int ok=s.generation && active(&s) &&
           cup_start_fx_render_original(&owned,effect,src,dst)==1 && s.ended && s.success && active(&s);
    draw->busy=0;
    return ok;
}


int cup_opening_render_draw_with_extent(CupOpeningRenderDraw *draw,const CupStartFxRender *backend,
    void *submission,CupOpeningRenderActive bound,CupOpeningRenderBlit submit,CupOpeningRenderPlain submit_plain,
    CupOpeningRenderExtent extent,uint32_t epoch,unsigned char *effect,unsigned char *src,unsigned char *dst) {
    return cup_opening_render_draw_with_scene_services(draw,backend,submission,bound,submit,submit_plain,
                                                        extent,0,epoch,effect,src,dst);
}

int cup_opening_render_draw_with_submissions(CupOpeningRenderDraw *draw,const CupStartFxRender *backend,
    void *submission,CupOpeningRenderActive bound,CupOpeningRenderBlit submit,CupOpeningRenderPlain submit_plain,
    uint32_t epoch,unsigned char *effect,unsigned char *src,unsigned char *dst) {
    return cup_opening_render_draw_with_extent(draw,backend,submission,bound,submit,submit_plain,0,
                                                epoch,effect,src,dst);
}

int cup_opening_render_draw_with_submission(CupOpeningRenderDraw *draw,const CupStartFxRender *backend,
    void *submission,CupOpeningRenderActive bound,CupOpeningRenderBlit submit,uint32_t epoch,
    unsigned char *effect,unsigned char *src,unsigned char *dst) {
    return cup_opening_render_draw_with_submissions(draw,backend,submission,bound,submit,0,epoch,effect,src,dst);
}

int cup_opening_render_draw(CupOpeningRenderDraw *draw,const CupStartFxRender *backend,
    CupOpeningRenderActive bound,CupOpeningRenderBlit submit,uint32_t epoch,
    unsigned char *effect,unsigned char *src,unsigned char *dst) {
    return backend && cup_opening_render_draw_with_submission(draw,backend,backend->context,
                                                               bound,submit,epoch,effect,src,dst);
}
