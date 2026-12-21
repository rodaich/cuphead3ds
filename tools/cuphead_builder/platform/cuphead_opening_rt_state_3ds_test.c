#include <assert.h>
#include "cuphead_opening_rt_state_3ds.h"
#include "cuphead_unity_objects.h"

static CupOpeningTargets3ds registry;
static CupOpeningTargetLease lease;
static CupOpeningSurfaces3ds surfaces;
static CupOriginalDeviceBoot boot;
static unsigned char buf[3][CUP_OPENING_SCANOUT_RGBA_BYTES],wrapper[3][4],effect;
static unsigned allocs,known,alive;
static uint32_t generation=9,revision=3;
static CupOpeningSceneTargets ticket;
static CupOpeningRasterSurface rows(unsigned i)
{ return (CupOpeningRasterSurface){.rgba=buf[i],.width=400,.height=240,.stride=1600,.bytes=sizeof buf[i]}; }
uint32_t cup_rt_generation(void){return generation;}
uint32_t cup_u_scene_membership_world_revision(uint32_t g){assert(g==generation);return revision;}
unsigned char *cup_rt_new(uint32_t tag,uint32_t size)
{ assert(tag==CUP_U_OPENING_RENDER_TEXTURE && size==4 && allocs<3);return wrapper[allocs++]; }
static unsigned slot(const unsigned char *p)
{ return p==wrapper[0]?1:p==wrapper[1]?2:p==wrapper[2]?4:0; }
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

static unsigned graphics;
static int describe(void *ctx,const CupOpeningCpuTicket *t,const CupOpeningSampleRoute *r,
    const unsigned char *texture,CupOpeningCameraSourceBinding *out)
{
    assert(ctx==&graphics && t && r && texture && out);
    ++graphics;
    return 1;
}
static int attest(void *ctx,const CupOpeningSceneTargets *t,uint32_t *out)
{
    assert(ctx==&graphics && t==&ticket && out);
    *out=42;
    return 1;
}

int main(void)
{
    CupOpeningRt3ds s={0},i={0},d={0};
    CupOpeningRtBank3ds bank={0};
    CupOpeningRtCamera3ds route={0};
    CupOpeningEffectRenderer3ds renderer={.context=&boot};
    assert(!cup_opening_rt_camera_3ds_bind(&route,&bank,0,describe,attest));
    assert(cup_opening_rt_camera_3ds_bind(&route,&bank,&graphics,describe,attest));
    assert(!cup_opening_rt_camera_3ds_effect_renderer(&route,&renderer));
    CupOpeningRasterSurface src=rows(0),mid=rows(1),dst=rows(2);
    assert(!cup_opening_rt_3ds_open(&s,&src,0,0,0,1,2) && !allocs);
    assert(cup_opening_rt_3ds_open(&s,&src,0,CUP_OPENING_RT_PROOF,0,1,2));
    assert(cup_opening_rt_3ds_open(&i,&mid,0,CUP_OPENING_RT_PROOF,0,2,3));
    assert(cup_opening_rt_3ds_open(&d,&dst,0,CUP_OPENING_RT_PROOF,1,1,1));
    surfaces=(CupOpeningSurfaces3ds){.owner=&surfaces,.registry=&registry,.generation=generation,
        .rows=buf[0],.rows_bytes=sizeof buf[0],.destination=dst};
    registry=(CupOpeningTargets3ds){.owner=&registry,.generation=generation,.lease=&lease,
        .boot=&boot,.scene_revision=revision,.source_rows=buf[0],.surfaces=&surfaces};
    assert(!cup_opening_rt_bank_3ds_bind_mounted(&bank,&registry,&s,&i,&i));
    assert(cup_opening_rt_bank_3ds_bind_mounted(&bank,&registry,&s,&i,&d));
    CupOpeningRtCamera3ds copy=route;
    uint32_t proof=0;
    CupOpeningCpuTicket cpu={0};
    CupOpeningSampleRoute sample={0};
    CupOpeningCameraSourceBinding binding={0};
    assert(!cup_opening_rt_camera_3ds_describe(&copy,&cpu,&sample,s.wrapper,&binding));
    assert(cup_opening_rt_camera_3ds_describe(&route,&cpu,&sample,s.wrapper,&binding) && graphics==1);
    assert(cup_opening_rt_camera_3ds_attest(&route,&ticket,&proof) && proof==42);
    assert(cup_opening_rt_camera_3ds_effect_renderer(&route,&renderer) && renderer.context==&boot &&
        renderer.target_context==&bank && !cup_opening_rt_camera_3ds_effect_renderer(&route,&renderer));
    boot.opening_drawing=1;
    boot.session.busy=1;
    boot.session.phase=CUP_ORIGINAL_BOOT_OPENING;
    boot.session.boot_epoch=2;
    boot.session.frame=11;
    CupOpeningCameraComponents camera={&effect,&effect,&effect};
    unsigned char *source=0,*destination=0;
    const CupOpeningRasterSurface *surface=&dst;
    assert(!cup_opening_rt_bank_3ds_resolve(&bank,&camera,generation,2,11,&source,&destination,&surface));
    assert(!source && !destination && surface==&dst);
    registry.resolving=1;
    assert(!cup_opening_rt_bank_3ds_resolve(&bank,&camera,generation,2,10,&source,&destination,&surface));
    surfaces.destination=mid;
    assert(!cup_opening_rt_bank_3ds_resolve(&bank,&camera,generation,2,11,&source,&destination,&surface));
    surfaces.destination=dst;
    assert(cup_opening_rt_camera_3ds_resolve(&route,&camera,generation,2,11,&source,&destination,&surface)
        ==CUP_OPENING_TARGET_SURFACE_OWNED && source==s.wrapper && destination==d.wrapper && !surface);
    registry.resolving=0;
    boot.opening_drawing=0;
    ticket=(CupOpeningSceneTargets){generation,2,11,&effect,source,destination};
    CupOpeningChainTarget a={s.wrapper,buf[0]}, b={i.wrapper,buf[1]}, wrong={i.wrapper,buf[2]};
    CupOpeningRtState3ds prior={0},after={0},try;
    assert(!cup_opening_rt_bank_3ds_describe(&bank,&ticket,&a,&after));
    lease.held=ticket;
    assert(!cup_opening_rt_bank_3ds_unbind(&bank) && !cup_opening_rt_3ds_close(&i));
    assert(!cup_opening_rt_bank_3ds_describe(&bank,&ticket,&wrong,&after) && !after.frame);
    CupOpeningChainTarget terminal={d.wrapper,buf[2]};
    assert(!cup_opening_rt_bank_3ds_describe(&bank,&ticket,&terminal,&after));
    assert(cup_opening_rt_bank_3ds_describe(&bank,&ticket,&b,&prior) && prior.wrap_u==2 && prior.filter==0);
    CupOpeningSceneTargets copied=ticket;
    assert(!cup_opening_rt_bank_3ds_set_filter(&bank,&copied,&prior,1));
    try=prior; try.wrap_u=0;
    assert(!cup_opening_rt_bank_3ds_set_filter(&bank,&ticket,&try,1));
    assert(renderer.set_target_filter(renderer.target_context,&ticket,&prior,1));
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
    assert(!cup_opening_rt_camera_3ds_attest(&route,&ticket,&proof));
    assert(cup_opening_rt_3ds_close(&i) && cup_opening_rt_3ds_close(&s) && cup_opening_rt_3ds_close(&d) && !alive);
    return 0;
}
