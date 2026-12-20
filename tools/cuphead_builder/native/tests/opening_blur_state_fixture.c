#include <assert.h>
#include <math.h>
#include "cuphead_opening_blur_state.h"
#include "cuphead_boot_settings.h"
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char arena[4096],next[4096];
static unsigned char *settings,*player;
static uint32_t in_game=2,valid=1,player_reads;
static int read_settings(void *ctx,unsigned char **out){(void)ctx;*out=settings;return 1;}
static int flag(void *ctx,uint32_t *out){(void)ctx;*out=in_game;return 1;}
static int data(void *ctx,unsigned char **out){(void)ctx;++player_reads;*out=player;return 1;}
static int live(void *ctx){(void)ctx;return valid;}
static void put(unsigned char *p,uint32_t u){for(unsigned i=0;i<4;++i)p[i]=(unsigned char)(u>>(8*i));}
static uint32_t get(const unsigned char *p){return p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;}
int main(void)
{
    assert(cup_rt_bind_arena(arena,sizeof arena));
    settings=cup_rt_new(CUP_BOOT_SETTINGS_TYPE,56);
    player=cup_rt_new(0x0200040b,104);
    assert(settings && player);
    const CupOpeningBlurRenderBinding *b=&cup_original_opening_blur_render_binding;
    const CupOpeningBlurStateOps ops={0,read_settings,flag,data,live};
    CupOpeningBlurState s={0};
    assert(cup_opening_blur_state_bind(&s,&ops));
    uint32_t u=33;
    unsigned char *out=0;
    assert(!cup_opening_blur_state_filter(&s,settings,&u) && u==33);
    assert(cup_opening_blur_state_settings(&s,&out) && out==settings);
    assert(!cup_opening_blur_state_filter(&s,out,&u) && !player_reads);
    in_game=0;
    assert(cup_opening_blur_state_filter(&s,out,&u) && u==0 && !player_reads);
    in_game=1;
    put(player+b->player_filter_offset,0x80000001);
    assert(cup_opening_blur_state_filter(&s,out,&u) && u==0x80000001 && player_reads==1);
    unsigned char *field=settings+b->brightness_offset;
    const uint32_t values[]={0xff800000,0x7f800000,0xbf900000,0x80000000,0x7fa173c2,0xffa113c3,0x3f1ffab0};
    const uint32_t expected[]={0xbf800000,0x3f800000,0xbf800000,0x80000000,0x7fa173c2,0xffa113c3,0x3f1ffab0};
    for (unsigned i=0;i<sizeof values/sizeof *values;++i) {
        put(field,values[i]);
        assert(cup_opening_blur_state_brightness(&s,out,&u) && u==expected[i] && get(field)==expected[i]);
    }
    union {uint32_t u;float f;} x={.u=0x3fb33333},exp={.u=0xbf064f30},p;
    p.f=(float)pow((double)x.f,(double)exp.f);
    assert(cup_opening_blur_state_pow(&s,x.u,exp.u,&u) && u==p.u);
    assert(!cup_opening_blur_state_pow(&s,x.u,0x7fa173c2,&u));
    valid=0;
    assert(!cup_opening_blur_state_brightness(&s,out,&u) && !cup_opening_blur_state_settings(&s,&out));
    valid=1;
    assert(cup_rt_bind_arena(next,sizeof next));
    assert(!cup_opening_blur_state_filter(&s,settings,&u));
    return 0;
}
