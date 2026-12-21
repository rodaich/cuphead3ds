#include "cuphead_boot_time_policy.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"

#define ONE UINT32_C(0x3f800000)

static int authored_valid(const CupBootTimeAuthored *p)
{
    return p==&cup_original_boot_time_authored &&
        p->fixed_seconds>=UINT32_C(0x00800000) && p->fixed_seconds<=ONE &&
        p->maximum_seconds>=p->fixed_seconds && p->maximum_seconds<=ONE &&
        p->scale==ONE && p->particle_seconds>=UINT32_C(0x00800000) &&
        p->particle_seconds<=ONE;
}

int cup_boot_time_policy_bind(CupBootTimePolicy *p,uint32_t generation,
                              CupBootTimeReadEffective effective,void *context)
{
    if (!p || p->owner || p->source || p->generation || !effective || !generation ||
        generation!=cup_rt_generation() || !authored_valid(&cup_original_boot_time_authored)) return 0;
    *p=(CupBootTimePolicy){p,&cup_original_boot_time_authored,effective,context,generation,0};
    return 1;
}

int cup_boot_time_policy_sample(void *opaque,uint32_t generation,uint32_t epoch,
                                uint32_t frame,uint32_t raw,uint32_t *out)
{
    CupBootTimePolicy *p=opaque;
    if (!p || p->owner!=p || p->busy || !out || !frame || !epoch ||
        !generation || generation!=p->generation || generation!=cup_rt_generation() ||
        epoch!=cup_u_scene_membership_world_epoch(generation) || !authored_valid(p->source) ||
        !p->effective || raw>p->source->maximum_seconds) return 0;
    uint32_t scale=0,maximum=0;
    p->busy=1;
    const int read=p->effective(p->context,generation,epoch,frame,&scale,&maximum);
    p->busy=0;
    if (read!=1 || generation!=cup_rt_generation() ||
        epoch!=cup_u_scene_membership_world_epoch(generation) ||
        scale!=p->source->scale || maximum!=p->source->maximum_seconds) return 0;
    *out=raw; /* no multiplication, clipping, or re-rounding at unit scale */
    return 1;
}
