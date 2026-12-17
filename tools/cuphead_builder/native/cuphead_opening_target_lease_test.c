#include "cuphead_opening_target_lease.h"
#include "cuphead_object_arena.h"
#include <assert.h>

static _Alignas(16) unsigned char arena[4096];
static uint32_t epoch=7;
static int change_epoch,nested;
static CupOpeningTargetLease lease;
static CupOpeningCameraComponents camera;
static CupOpeningTargetPair provider;
static unsigned char views[3];
uint32_t cup_u_scene_membership_world_epoch(uint32_t g)
{
    return g==cup_rt_generation()?epoch:0;
}
static int read_target(void *ctx,const CupOpeningCameraComponents *c,uint32_t g,uint32_t e,
    uint32_t f,CupOpeningTargetPair *out)
{
    assert(ctx==&lease && c->camera==camera.camera && e==epoch && f);
    if (nested) {
        unsigned char *a=0,*b=0;
        assert(!cup_opening_target_lease_reserve(ctx,c,g,e,f+1,&a,&b));
        assert(!a && !b);
    }
    if (change_epoch) ++epoch;
    *out=provider;
    return 1;
}
int main(void)
{
    assert(cup_rt_bind_arena(arena,sizeof arena));
    uint32_t g=cup_rt_generation();
    unsigned char *a=cup_rt_new(CUP_U_OPENING_RENDER_TEXTURE,4);
    unsigned char *b=cup_rt_new(CUP_U_OPENING_RENDER_TEXTURE,4);
    unsigned char *wrong=cup_rt_new(0x02000001,4);
    assert(a && b && wrong);
    camera=(CupOpeningCameraComponents){&views[0],&views[1],&views[2]};
    assert(cup_opening_target_lease_bind(&lease,read_target,&lease));
    assert(!cup_opening_target_lease_bind(&lease,read_target,&lease));
    unsigned char *src=0,*dst=0;
    provider=(CupOpeningTargetPair){a,b,&views[0],&views[0],3};
    assert(!cup_opening_target_lease_reserve(&lease,&camera,g,epoch,1,&src,&dst));
    provider.destination_view=&views[1];
    provider.destination=wrong;
    assert(!cup_opening_target_lease_reserve(&lease,&camera,g,epoch,2,&src,&dst));
    provider.destination=b;
    assert(!src && !dst && !lease.held.frame);
    assert(!cup_opening_target_lease_reserve(&lease,&camera,g,epoch+1,100,&src,&dst));
    nested=1;
    assert(cup_opening_target_lease_reserve(&lease,&camera,g,epoch,3,&src,&dst));
    assert(src==a && dst==b);
    CupOpeningSceneTargets exact={g,epoch,3,camera.effect,a,b},other=exact;
    assert(cup_opening_target_lease_matches(&lease,&camera,&exact));
    other.destination=a;
    cup_opening_target_lease_release(&lease,&other);
    assert(cup_opening_target_lease_matches(&lease,&camera,&exact));
    ++provider.revision;
    assert(!cup_opening_target_lease_matches(&lease,&camera,&exact));
    --provider.revision;
    provider.destination_view=&views[2];
    assert(!cup_opening_target_lease_matches(&lease,&camera,&exact));
    provider.destination_view=&views[1];
    other=exact;
    other.frame=4;
    assert(!cup_opening_target_lease_matches(&lease,&camera,&other));
    change_epoch=1;
    assert(!cup_opening_target_lease_matches(&lease,&camera,&exact));
    cup_opening_target_lease_release(&lease,&exact);
    assert(!lease.held.frame);
    change_epoch=0;
    assert(!cup_opening_target_lease_reserve(&lease,&camera,g,epoch,3,&src,&dst));
    assert(cup_opening_target_lease_reserve(&lease,&camera,g,epoch,4,&src,&dst));
    /* Reuse the same two arena objects across changing frames. A late release
     * must never clear the next frame, even when both pointers are recycled. */
    CupOpeningSceneTargets previous=lease.held;
    cup_opening_target_lease_release(&lease,&previous);
    unsigned rejected=0,completed=0;
    for (uint32_t f=5; f<10005; ++f) {
        provider.source=(f&1)?a:b;
        provider.destination=(f&1)?b:a;
        provider.source_view=&views[f&1];
        provider.destination_view=&views[1-(f&1)];
        ++provider.revision;
        src=dst=0;
        if (f%100==0) {
            /* A transient alias is invalid. Consume this frame and recover
             * on the next one, without publishing partial output. */
            provider.destination_view=provider.source_view;
            assert(!cup_opening_target_lease_reserve(&lease,&camera,g,epoch,f,&src,&dst));
            assert(!src && !dst && !lease.held.frame && !lease.busy);
            provider.destination_view=&views[1-(f&1)];
            assert(!cup_opening_target_lease_reserve(&lease,&camera,g,epoch,f,&src,&dst));
            ++rejected;
            continue;
        }
        assert(cup_opening_target_lease_reserve(&lease,&camera,g,epoch,f,&src,&dst));
        assert(src==provider.source && dst==provider.destination);
        CupOpeningSceneTargets live={g,epoch,f,camera.effect,src,dst};
        cup_opening_target_lease_release(&lease,&previous);
        assert(!cup_opening_target_lease_matches(&lease,&camera,&previous));
        assert(cup_opening_target_lease_matches(&lease,&camera,&live));
        if (f%37==0) {
            ++provider.revision;
            assert(!cup_opening_target_lease_matches(&lease,&camera,&live));
        }
        cup_opening_target_lease_release(&lease,&live);
        assert(!lease.held.frame && !lease.pair.source && !lease.pair.destination &&
               !lease.camera.camera && !lease.busy);
        previous=live;
        ++completed;
    }
    assert(completed==9900 && rejected==100);
    assert(cup_opening_target_lease_reserve(&lease,&camera,g,epoch,10005,&src,&dst));
    assert(cup_rt_bind_arena(arena,sizeof arena));
    other=lease.held;
    assert(!cup_opening_target_lease_matches(&lease,&camera,&other));
    cup_opening_target_lease_release(&lease,&other);
    assert(!lease.held.frame);
    return 0;
}
