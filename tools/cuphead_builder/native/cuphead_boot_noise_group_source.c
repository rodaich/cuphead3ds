#include "cuphead_boot_noise_groups.h"
#include "cuphead_arena_fresh_internal.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_audio_source_state.h"

#define MANAGER UINT32_C(0x020003c9)
#define SOURCE UINT32_C(0x020003cb)

typedef struct {
    const CupBootNoiseGroupBindings *bound;
    const CupBootNoiseSourceLayout *layout;
    CupBootNoiseSourceObjects *out;
} Restore;

static void put32(unsigned char *p,uint32_t value)
{
    for (unsigned b=0;b<4u;++b)
        p[b]=(unsigned char)(value>>(8*b));
}

static int valid(const CupBootNoiseSourceLayout *l)
{
    if (!l || !l->bytes || l->bytes>64u || l->bytes%4u)
        return 0;
    const uint32_t o[]={l->audio,l->original_volume,l->was_just_played,l->is_faded_out,l->no_loop};
    const uint32_t widths[]={4u,4u,1u,1u,1u};
    uint32_t end=0;
    for (unsigned i=0;i<5u;++i) {
        if (o[i]<end || (o[i]&(widths[i]-1u)) || o[i]>l->bytes || widths[i]>l->bytes-o[i])
            return 0;
        end=o[i]+widths[i];
    }
    return l->bytes==((end+3u)&~3u);
}

static int fill(unsigned char *const *fresh,uint32_t count,void *context)
{
    Restore *c=context;
    const CupBootNoiseSourceLayout *l=c->layout;
    const CupBootNoiseGroupBindings *b=c->bound;
    for (uint32_t i=0;i<count;++i) {
        unsigned char *p=fresh[i];
        const CupBootNoiseSourceRow *r=&b->plan->sources[i];
        if (!cup_rt_store_ref(p+l->audio,b->audio[i],CUP_NATIVE_AUDIO_SOURCE))
            return 0;
        p[l->no_loop]=(unsigned char)r->no_loop;
        if (r->authored_mask&1u) put32(p+l->original_volume,r->original_volume);
        if (r->authored_mask&2u) p[l->was_just_played]=(unsigned char)r->was_just_played;
        if (r->authored_mask&4u) p[l->is_faded_out]=(unsigned char)r->is_faded_out;
    }
    for (uint32_t i=0;i<count;++i)
        c->out->rows[i]=fresh[i];
    c->out->count=count;
    c->out->generation=b->generation;
    return 1;
}

int cup_boot_noise_materialize_source_rows(const CupBootNoiseGroupBindings *b,
    const CupBootNoiseSourceLayout *l,CupBootNoiseSourceObjects *out)
{
    if (!b || !out || out->generation || !valid(l) || !b->generation ||
        b->generation!=cup_rt_generation() || !b->plan || !b->plan->sources ||
        !cup_u_is_registered_component(b->manager,MANAGER) ||
        b->plan->source_count>CUP_BOOT_NOISE_GROUP_MAX_SOURCES)
        return 0;
    CupArenaFreshSpec specs[CUP_BOOT_NOISE_GROUP_MAX_SOURCES];
    for (uint32_t i=0;i<b->plan->source_count;++i) {
        const CupBootNoiseSourceRow *r=&b->plan->sources[i];
        if (r->no_loop>1u || r->authored_mask>7u || r->was_just_played>1u || r->is_faded_out>1u ||
            ((b->audio[i]==0) != (r->audio_slot==UINT32_MAX)) ||
            (b->audio[i] && !cup_u_is_registered_component(b->audio[i],CUP_NATIVE_AUDIO_SOURCE)))
            return 0;
        specs[i].tag=SOURCE;
        specs[i].size=l->bytes;
    }
    Restore c={b,l,out};
    return b->plan->source_count ? cup_rt_publish_fresh_batch(b->generation,specs,b->plan->source_count,fill,&c)
                                 : fill(0,0,&c);
}
