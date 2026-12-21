#include <assert.h>
#include "cuphead_opening_rt_state_3ds.h"
#include "cuphead_unity_objects.h"

static CupOpeningTargets3ds registry;
static CupOpeningTargetLease lease;
static CupOriginalDeviceBoot boot;
static unsigned char buf[3][CUP_OPENING_SCANOUT_RGBA_BYTES],wrapper[2][4],dest,effect;
static unsigned allocs,known,alive;
static uint32_t generation=9,revision=3;
static CupOpeningSceneTargets ticket;
static CupOpeningRasterSurface rows(unsigned i)
{ return (CupOpeningRasterSurface){.rgba=buf[i],.width=400,.height=240,.stride=1600,.bytes=sizeof buf[i]}; }
uint32_t cup_rt_generation(void){return generation;}
uint32_t cup_u_scene_membership_world_revision(uint32_t g){assert(g==generation);return revision;}
unsigned char *cup_rt_new(uint32_t tag,uint32_t size)
{ assert(tag==CUP_U_OPENING_RENDER_TEXTURE && size==4 && allocs<2);return wrapper[allocs++]; }
static unsigned slot(const unsigned char *p)
{ return p==wrapper[0]?1:p==wrapper[1]?2:0; }
uint32_t cup_rt_typeof(const unsigned char *p)
{ return slot(p)?CUP_U_OPENING_RENDER_TEXTURE:0; }
int cup_u_register(unsigned char *p,unsigned char *owner)
{ unsigned s=slot(p);assert(s && p==owner);known|=s;alive|=s;return 1; }
int cup_u_is_known_object(const unsigned char *p,uint32_t tag)
{ return tag==CUP_U_OPENING_RENDER_TEXTURE && (known&slot(p)); }
unsigned cup_u_equal(unsigned char *p,unsigned char *q)
{ assert(slot(p) && !q);return !(alive&slot(p)); }
int cup_u_finalize_destroy(unsigned char *p)
{ assert(alive&slot(p));alive&=~slot(p);return 1; }

int cup_opening_targets_3ds_plain_destination(void *ctx,const CupOpeningSceneTargets *t,
    CupOpeningRasterSurface *out)
{
    assert(ctx==&registry);
    if (t!=&ticket || !lease.held.frame || t->generation!=generation) return 0;
    *out=rows(2);
    return 1;
}

int main(void)
{
    CupOpeningRt3ds s={0},i={0};
    CupOpeningRtBank3ds bank={0};
    CupOpeningRasterSurface src=rows(0),mid=rows(1);
    assert(!cup_opening_rt_3ds_open(&s,&src,0,0,0,1,2) && !allocs);
    assert(cup_opening_rt_3ds_open(&s,&src,0,CUP_OPENING_RT_PROOF,0,1,2));
    assert(cup_opening_rt_3ds_open(&i,&mid,0,CUP_OPENING_RT_PROOF,0,2,3));
    registry=(CupOpeningTargets3ds){.owner=&registry,.generation=generation,.lease=&lease,
        .boot=&boot,.scene_revision=revision,.source_rows=buf[0]};
    assert(cup_opening_rt_bank_3ds_bind(&bank,&registry,&s,&i));
    ticket=(CupOpeningSceneTargets){generation,2,11,&effect,s.wrapper,&dest};
    CupOpeningChainTarget a={s.wrapper,buf[0]}, b={i.wrapper,buf[1]}, wrong={i.wrapper,buf[2]};
    CupOpeningRtState3ds prior={0},after={0},try;
    assert(!cup_opening_rt_bank_3ds_describe(&bank,&ticket,&a,&after));
    lease.held=ticket;
    assert(!cup_opening_rt_bank_3ds_unbind(&bank) && !cup_opening_rt_3ds_close(&i));
    assert(!cup_opening_rt_bank_3ds_describe(&bank,&ticket,&wrong,&after) && !after.frame);
    assert(cup_opening_rt_bank_3ds_describe(&bank,&ticket,&b,&prior) && prior.wrap_u==2 && prior.filter==0);
    CupOpeningSceneTargets copied=ticket;
    assert(!cup_opening_rt_bank_3ds_set_filter(&bank,&copied,&prior,1));
    try=prior; try.wrap_u=0;
    assert(!cup_opening_rt_bank_3ds_set_filter(&bank,&ticket,&try,1));
    assert(cup_opening_rt_bank_3ds_set_filter(&bank,&ticket,&prior,1));
    assert(!cup_opening_rt_bank_3ds_set_filter(&bank,&ticket,&prior,0));
    assert(cup_opening_rt_bank_3ds_describe(&bank,&ticket,&a,&after) && after.filter==0);
    assert(cup_opening_rt_bank_3ds_describe(&bank,&ticket,&b,&after) && after.filter==1 && after.wrap_v==3);
    ++revision;
    assert(!cup_opening_rt_bank_3ds_set_filter(&bank,&ticket,&after,0));
    registry.scene_revision=revision;
    assert(cup_opening_rt_bank_3ds_describe(&bank,&ticket,&b,&after) && after.filter==1);
    assert(cup_u_finalize_destroy(i.wrapper));
    assert(!cup_opening_rt_bank_3ds_describe(&bank,&ticket,&b,&after));
    lease.held.frame=0;
    assert(cup_opening_rt_bank_3ds_unbind(&bank));
    assert(cup_opening_rt_3ds_close(&i) && cup_opening_rt_3ds_close(&s) && !alive);
    return 0;
}
