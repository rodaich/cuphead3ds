#include "cuphead_opening_blur_submit.h"
#include "cuphead_object_arena.h"

static _Alignas(8) unsigned char arena[1024];
static unsigned char src,tmp,dst,fixture_material;
static unsigned char *mat=&fixture_material;
#ifndef ARM_PASS_ZERO
#include "cuphead_opening_effect_chain.h"
#include "cuphead_opening_blur_pool.h"
#include "cuphead_unity_objects.h"
#include "cuphead_opening_target_lease.h"
#include "cuphead_start_fx_initialize.h"
#include "cuphead_boot_settings.h"
#include "cuphead_managed_string.h"
static uint32_t managed_vector[4];
static unsigned char *effect,*data;
static int chain_mode,drop_status,pool_mode;
static CupOpeningBlurPool pool;
static unsigned char *pool_from,*pool_to;
static uint32_t original_format;
#endif
static unsigned char camera_pixels[16],temporary_pixels[16],target_pixels[16],scratch[16];
static const CupOpeningMip mips[2]={
    {camera_pixels,16u,8u,2u,2u},{temporary_pixels,16u,8u,2u,2u}
};
static CupOpeningBlurSubmit service;
static uint32_t frame=4;
static unsigned mode,staged,ready=0,read_camera,read_temporary;

static int equal(const char *a,const char *b)
{
    while (*a && *a==*b) {++a;++b;}
    return *a==*b;
}
static int active(void *context,const CupOpeningBlurTicket *t)
{
#ifndef ARM_PASS_ZERO
    if (pool_mode) return context==&service && t->epoch==3 && t->frame==frame &&
        t->temporary_lease==pool.lease && t->camera_source==pool_from && t->temporary==pool.wrapper &&
        t->final_target==pool_to && t->material==mat;
#endif
    return context==&service && t->epoch==3 && t->frame==frame && t->temporary_lease==37u &&
        t->camera_source==&src && t->temporary==&tmp && t->final_target==&dst && t->material==mat &&
        (!t->pass || ready);
}
static int capture(void *context,const CupOpeningBlurTicket *t,CupOpeningBlurDraw *out)
{
    static const uint32_t vertices[4][5]={
        {0xbf800000u,0x3f800000u,0,0,0},{0x3f800000u,0x3f800000u,0,0x3f800000u,0},
        {0xbf800000u,0xbf800000u,0,0,0x3f800000u},{0x3f800000u,0xbf800000u,0,0x3f800000u,0x3f800000u}
    };
    if (!active(context,t) || cup_opening_blur_submit(&service,t)) return 0;
    CupOpeningCpuDraw *d=&out->draw;
    for (unsigned i=0;i<4u;++i) d->ia.vertices[i]=vertices[i];
    const uint8_t indices[]={0,1,2,1,2,3};
    for (unsigned i=0;i<6u;++i) d->ia.triangles[i]=indices[i];
    d->ia.vertex_count=4;
    d->ia.input_count=5;
    d->scratch=(CupOpeningRasterSurface){scratch,2,2,8,16};
    d->proof=CUP_OPENING_CPU_STATE;
    out->parameter[2]=0x3f800000u; /* fixture brightness exponent 1 */
#ifndef ARM_PASS_ZERO
    if (chain_mode) out->parameter[2]=0; /* managed SetVector must override untrusted capture */
    if (pool_mode) {
        CupOpeningRasterSurface src;
        if (!cup_opening_blur_pool_views(&pool,t,&src,&d->scratch)) return 0;
    }
#endif
    return mode!=2u;
}
static int builtin(void *context,const CupOpeningBlurTicket *t,uint32_t stage,const char *buffer,
                   const char *variable,uint32_t offset,uint32_t *out)
{
    if (!active(context,t) || stage || !*buffer || offset%4 || offset>=64) return 0;
    /* Controlled identity WVP inputs and zero inactive stereo terms. */
    if (equal(variable,"unity_ObjectToWorld") || equal(variable,"unity_MatrixVP"))
        *out=offset/16==(offset%16)/4 ? 0x3f800000u : 0;
    else if (equal(variable,"_MainTex_TexelSize")) *out=0x3f000000u;
    else return 0;
    return 1;
}
static int source(void *context,const CupOpeningBlurTicket *t,const CupOpeningSampleRoute *route,
                  const unsigned char *handle,CupOpeningSampler *out)
{
    if (!active(context,t) || route->role!=CUP_OPENING_SOURCE || !equal(route->resource,"_MainTex") ||
        handle!=(t->pass?t->temporary:t->camera_source)) return 0;
    if (t->pass) ++read_temporary; else ++read_camera;
    *out=(CupOpeningSampler){mips+(t->pass!=0),1,CUP_OPENING_CLAMP,CUP_OPENING_CLAMP,
                             CUP_OPENING_LINEAR,CUP_OPENING_LINEAR,CUP_OPENING_POINT};
#ifndef ARM_PASS_ZERO
    if (pool_mode && mode==4 && t->pass) out->mips=mips;
#endif
    if (mode==1u || (mode==3u && t->pass)) ++frame;
    return 1;
}
static int admit(void *context,const CupOpeningBlurTicket *t,const CupOpeningRasterSurface *in)
{ return active(context,t) && in->rgba==scratch && in->bytes==16; }
static int stage(void *context,const CupOpeningBlurTicket *t,const CupOpeningRasterSurface *in)
{
    if (!admit(context,t,in)) return 0;
    unsigned char *pixels=t->pass?target_pixels:temporary_pixels;
    for (unsigned i=0;i<16u;++i) pixels[i]=in->rgba[i];
    if (!t->pass) ready=1;
    ++staged;
    return 1;
}
static CupOpeningBlurSubmit service={.context=&service,.active=active,.capture=capture,.builtin=builtin,
    .source=source,.admit=admit,.stage=stage};

static unsigned char expected(unsigned i) { return i%4u==3u?255u:(unsigned char)(40u+7u*i); }

#ifndef ARM_PASS_ZERO
static int render_current(void *ctx,uint32_t f) { return ctx==&service && frame==f; }
static int resources(void *ctx,unsigned char *p,uint32_t *ready_result)
{ *ready_result=1; return ctx==&service && p==effect; }
static int dimension(void *ctx,unsigned char *p,uint32_t *out)
{ *out=2; return ctx==&service && p==(pool_mode?pool_from:&src); }
static int format(void *ctx,unsigned char *p,uint32_t *out)
{ *out=pool_mode?original_format:11; return ctx==&service && p==(pool_mode?pool_from:&src); }
static int bilinear(void *ctx,unsigned char *p,uint32_t n)
{ return ctx==&service && p==(pool_mode?pool_from:&src) && n==1u; }
static int settings(void *ctx,unsigned char **out) { *out=data; return ctx==&service; }
static int number(void *ctx,unsigned char *p,uint32_t *out)
{ *out=0; return ctx==&service && p==data; }
static int power(void *ctx,uint32_t base,uint32_t exponent,uint32_t *out)
{ *out=0x3f800000u; return ctx==&service && base==0x3fb33333u && exponent==0x80000000u; }
static int vector(void *ctx,unsigned char *p,const unsigned char *key,const uint32_t words[4])
{
    uint32_t length=0;
    if (ctx!=&service || p!=mat || !cup_rt_string_length(key,&length) ||
        length!=cup_original_opening_blur_render_binding.length) return 0;
    for (unsigned i=0;i<4u;++i) managed_vector[i]=words[i];
    return 1;
}
static int acquire(void *ctx,uint32_t w,uint32_t h,uint32_t depth,uint32_t fmt,unsigned char **out,uint32_t *lease)
{
    if (ctx!=&service || w!=2u || h!=2u || depth || fmt!=11u || ready) return 0;
    *out=&tmp; *lease=37u;
    return 1;
}
static int drop(void *ctx,uint32_t lease,int ok)
{
    if (ctx!=&service || lease!=37u || !ready) return 0;
    drop_status=ok?1:-1;
    ready=0;
    return 1;
}
static int pool_current(void *p) { return *(const uint32_t *)p==frame; }
static int chain(void)
{
    CupOpeningBlurRender render={
        .context=&service,.current=render_current,.resources=resources,.width=dimension,.height=dimension,
        .format=format,.set_filter=bilinear,.settings=settings,.filter=number,.brightness=number,
        .pow=power,.vector=vector,.acquire=acquire,.drop=drop
    };
    mat=cup_rt_new(0x02006301u,4);
    effect=cup_rt_new(CUP_OPENING_BLUR_GAMMA,20);
    data=cup_rt_new(CUP_BOOT_SETTINGS_TYPE,56);
    if (!effect || !mat || !data || !cup_rt_store_ref(effect+16,mat,0x02006301u)) return 10;
    chain_mode=1; staged=0; ready=0;
    for (unsigned i=0;i<16u;++i) camera_pixels[i]=expected(i);
    CupOpeningSceneTargets scene={cup_rt_generation(),3,frame,0,&src,&dst};
    CupOpeningChainPlan plan={.generation=scene.generation,.epoch=3,.frame=frame,
        .count=1,.order={CUP_OPENING_EFFECT_BLUR,0}};
    const CupOpeningChainStep step={&scene,&plan,effect,{&src,camera_pixels},{&dst,target_pixels},
                                    CUP_OPENING_EFFECT_BLUR,0};
    if (!cup_opening_effect_chain_blur(&step,&render,&service) ||
        staged!=2 || drop_status!=1 || ready) return 11;
    for (unsigned i=0;i<16u;++i) if (target_pixels[i]!=expected(i)) return 12;
    staged=0; drop_status=0; mode=3;
    if (cup_opening_effect_chain_blur(&step,&render,&service) ||
        staged!=1 || drop_status!=-1 || ready || render.busy || service.busy) return 13;
    pool_mode=1;
    pool_from=cup_rt_new(CUP_U_OPENING_RENDER_TEXTURE,4);
    pool_to=cup_rt_new(CUP_U_OPENING_RENDER_TEXTURE,4);
    CupOpeningRasterSurface a={camera_pixels,2,2,8,16},buf={temporary_pixels,2,2,8,16};
    CupOpeningRasterSurface b={target_pixels,2,2,8,16};
    if (!pool_from || !pool_to || !cup_u_register(pool_from,pool_from) ||
        !cup_u_register(pool_to,pool_to) || !cup_opening_blur_pool_bind(&pool,&buf)) return 14;
    const CupOpeningBlurProtected alias={temporary_pixels+4,1};
    mode=0;
    original_format=11;
    uint32_t expected_frame=++frame;
#define RUN(range,n) cup_opening_blur_pool_run(&pool,&render,&service,3,expected_frame,effect, \
    pool_from,pool_to,&a,&b,range,n,pool_current,&expected_frame)
    if (RUN(&alias,1) || pool.lease || pool.frame) return 15;
    if (RUN(0,0) || pool.lease || pool.serial) return 16;
    original_format=0;
    const uint8_t bilinear_filter=1,unapplied_filter=0;
    service.camera_filter=&bilinear_filter;
    service.camera_wrap_u=service.camera_wrap_v=CUP_OPENING_CLAMP;
    expected_frame=++frame;
    if (!RUN(0,0) || !pool.completed || pool.lease || pool.serial!=1 ||
        service.admit!=admit || render.acquire!=acquire || RUN(0,0)) return 17;
    for (unsigned i=0;i<16;++i) if (target_pixels[i]!=expected(i)) return 18;
    mode=4;
    expected_frame=++frame;
    if (RUN(0,0) || pool.lease || pool.completed || pool.serial!=2) return 19;
    mode=3;
    expected_frame=++frame;
    if (RUN(0,0) || pool.lease || pool.completed || pool.serial!=3) return 20;
    mode=0;
    expected_frame=++frame;
    service.camera_filter=&unapplied_filter;
    if (RUN(0,0) || pool.lease || pool.serial!=4) return 21;
    expected_frame=++frame;
    service.camera_filter=&bilinear_filter;
    service.camera_wrap_v=CUP_OPENING_MIRROR;
    if (RUN(0,0) || pool.lease || pool.serial!=5) return 22;
    expected_frame=++frame;
    service.camera_wrap_v=CUP_OPENING_CLAMP;
    if (!RUN(0,0) || pool.lease || pool.serial!=6 || !cup_opening_blur_pool_close(&pool)) return 23;
#undef RUN
    return 0;
}
#endif

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    CupOpeningBlurTicket t={cup_rt_generation(),3,4,0,37,&src,&tmp,&dst,mat};
    for (unsigned i=0;i<16u;++i) camera_pixels[i]=expected(i);
    CupOpeningBlurTicket bad=t;
    bad.temporary=&src;
    if (cup_opening_blur_submit(&service,&bad) || staged) return 2;
    mode=2;
    if (cup_opening_blur_submit(&service,&t) || staged) return 3;
    mode=1;
    if (cup_opening_blur_submit(&service,&t) || staged || service.busy) return 4;
    t.frame=frame;
    mode=0;
    if (!cup_opening_blur_submit(&service,&t) || !ready || staged!=1 ||
        read_camera!=2 || read_temporary) return 5;
    for (unsigned i=0;i<16u;++i) {
        if (temporary_pixels[i]!=expected(i)) return 6;
        camera_pixels[i]=0; /* Pass 1 must sample the temporary, not the original source. */
    }
#ifndef ARM_PASS_ZERO
    t.pass=1;
    bad=t;
    ++bad.temporary_lease;
    if (cup_opening_blur_submit(&service,&bad) || staged!=1 || read_temporary) return 9;
    if (!cup_opening_blur_submit(&service,&t) || staged!=2 || read_temporary!=1) return 7;
    for (unsigned i=0;i<16u;++i) if (target_pixels[i]!=temporary_pixels[i]) return 8;
    return chain();
#else
    return 0;
#endif
}
#ifdef ARM_PASS_ZERO
void *memset(void *dst,int value,size_t bytes)
{
    volatile unsigned char *p=dst;
    for (size_t i=0;i<bytes;++i) p[i]=(unsigned char)value;
    return dst;
}
void *memcpy(void *dst,const void *src,size_t bytes)
{
    volatile unsigned char *p=dst;
    const volatile unsigned char *q=src;
    for (size_t i=0;i<bytes;++i) p[i]=q[i];
    return dst;
}
uint32_t __aeabi_uidiv(uint32_t n,uint32_t d)
{
    uint32_t q=0;
    if (!d) __builtin_trap();
    for (unsigned i=32u;i--;) if ((n>>i)>=d) { n-=d<<i; q|=1u<<i; }
    return q;
}
float fabsf(float x)
{
    union {float f;uint32_t u;} w={.f=x};
    w.u&=0x7fffffffu;
    return w.f;
}
float floorf(float x) { int v=(int)x; return (float)(v-((float)v>x)); }
float log2f(float x) { (void)x; __builtin_trap(); }
float exp2f(float x) { (void)x; __builtin_trap(); }
#endif
