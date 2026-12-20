#include "cuphead_opening_blur_render.h"
#include "cuphead_start_fx_initialize.h"
#include "cuphead_boot_settings.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"

static _Alignas(8) unsigned char arena[8192];
static unsigned char *effect,*setting,*mat;
static unsigned char source,destination,temporary;
static uint32_t frame,ready,first,second;
static unsigned fail_at,alias,position,bad;
static const char *trace;
static CupOpeningBlurRender svc;
static int step(char event)
{
    if (bad || trace[position]!=event) { bad=1; return 0; }
    return ++position!=fail_at;
}
static int current(void *s,uint32_t f) { return s==&svc && f==frame; }
static int resources(void *s,unsigned char *p,uint32_t *out)
{
    *out=ready;
    return s==&svc && p==effect &&
        !cup_opening_blur_render_original(&svc,frame,p,&source,&destination) && step('R');
}
static int plain(void *s,unsigned char *p,unsigned char *q)
{ return s==&svc && p==&source && q==&destination && step('P'); }
static int width(void *s,unsigned char *p,uint32_t *x)
{ *x=1920; return s==&svc && p==&source && step('W'); }
static int height(void *s,unsigned char *p,uint32_t *x)
{ *x=1080; return s==&svc && p==&source && step('H'); }
static int format(void *s,unsigned char *p,uint32_t *x)
{ *x=11; return s==&svc && p==&source && step('F'); }
static int set(void *s,unsigned char *p,uint32_t x)
{ return s==&svc && p==&source && x==1 && step('L'); }
static int settings(void *s,unsigned char **x)
{ *x=setting; return s==&svc && step('S'); }
static int filter(void *s,unsigned char *p,uint32_t *x)
{ *x=position<10?first:second; return s==&svc && p==setting && step('E'); }
static int brightness(void *s,unsigned char *p,uint32_t *x)
{ *x=0x3f000000u; return s==&svc && p==setting && step('B'); }
static int math(void *s,uint32_t a,uint32_t b,uint32_t *out)
{ *out=0x3f580000u; return s==&svc && a==0x3fb33333u && b==0xbf000000u && step('M'); }
static int vector(void *s,unsigned char *m,const unsigned char *key,const uint32_t v[4])
{
    uint32_t n=0;
    const CupOpeningBlurRenderBinding *b=&cup_original_opening_blur_render_binding;
    if (!cup_rt_string_length(key,&n) || n!=b->length) return 0;
    for (uint32_t j=0;j<n;++j) {
        uint16_t c=0;
        if (!cup_rt_string_char_at(key,j,&c) || c!=b->property[j]) return 0;
    }
    const uint32_t x=first==2?0x402ccccdu:0x40000000u;
    return s==&svc && m==mat && v[0]==x && v[1]==(x^0x80000000u) &&
        v[2]==0x3f580000u && !v[3] && step('V');
}
static int acquire(void *s,uint32_t w,uint32_t h,uint32_t d,uint32_t fmt,unsigned char **p,uint32_t *lease)
{
    *lease=71u; *p=alias==1?&source:&temporary;
    if (alias==2) ++frame;
    return s==&svc && w==1920 && h==1080 && !d && fmt==11 && step('A');
}
static int blit(void *s,unsigned char *p,unsigned char *q,unsigned char *m,uint32_t pass)
{
    if (s!=&svc || m!=mat) return 0;
    if (p==&source && q==&temporary) return !pass && step('0');
    return p==&temporary && q==&destination && pass==(second==1?2u:second==2?3u:1u) && step('D');
}
static int release(void *s,uint32_t l,int ok)
{ return s==&svc && l==71u && step(ok?'T':'X'); }

static int draw(const char *events,unsigned fail,unsigned a,int success)
{
    trace=events; fail_at=fail; alias=a; position=bad=0;
    int actual=cup_opening_blur_render_original(&svc,frame,effect,&source,&destination);
    return actual==success && !bad && !trace[position] && !svc.busy;
}

static CupOpeningBlurRender svc={&svc,current,resources,plain,width,height,format,set,settings,filter,
                                 brightness,math,vector,acquire,blit,release,0,0,0};

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    effect=cup_rt_new(CUP_OPENING_BLUR_GAMMA,20);
    setting=cup_rt_new(CUP_BOOT_SETTINGS_TYPE,56);
    mat=cup_rt_new(0x02006301u,4);
    if (!effect || !setting || !mat || !cup_rt_store_ref(effect+16,mat,0x02006301u)) return 2;
    effect[7]=0x40u;
    frame=4; ready=0;
    if (!draw("RP",0,0,1) || !draw("R",1,0,0)) return 3;
    ready=1; first=2; second=1;
    if (!draw("RWHSHSESBMVLWHFA0SEDT",0,0,1)) return 4;
    first=0; second=2;
    if (!draw("RWHSHSESBMVLWHFA0SEDT",0,0,1)) return 5;
    second=0xffffffffu;
    if (!draw("RWHSHSESBMVLWHFA0SEDT",0,0,1)) return 6;
    if (!draw("RWHSHSESBMVLWHFAX",16,0,0)) return 7;
    if (!draw("RWHSHSESBMVLWHFAX",0,1,0)) return 8;
    if (!draw("RWHSHSESBMVLWHFAX",0,2,0)) return 9;
    if (!draw("RWHSHSESBMVLWHFA0X",17,0,0)) return 10;
    if (!draw("RWHSHSESBMVLWHFA0SEDX",20,0,0)) return 11;
    return 0;
}
