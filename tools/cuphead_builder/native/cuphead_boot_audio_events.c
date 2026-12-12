#include "cuphead_boot_audio_events.h"
#include "cuphead_boot_audio_predicate_list.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

#define MANAGER UINT32_C(0x020003c9)
#define PREDICATE_FIELD UINT32_C(0x04001574)
#define SCENE_FIELD UINT32_C(0x040049dd)
#define BGM UINT32_C(0x06000c54)
#define PLAYLIST UINT32_C(0x06000c5f)
#define IS_PLAYING UINT32_C(0x06000c69)
enum { TARGET=0,METHOD=4,LEAF_BYTES=8 };

static uint32_t word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static void put(unsigned char *p,uint32_t value)
{
    for (uint32_t i=0;i<4u;++i) p[i]=(unsigned char)(value>>(8u*i));
}

static int plan_ok(const CupBootAudioSite *plan)
{
    if (!plan || plan[3].field!=PREDICATE_FIELD || plan[3].tag!=CUP_BOOT_AUDIO_PREDICATE_TAG ||
        plan[3].method!=IS_PLAYING || plan[25].field!=SCENE_FIELD || plan[26].field!=SCENE_FIELD ||
        plan[25].tag!=CUP_BOOT_AUDIO_ACTION_TAG || plan[26].tag!=CUP_BOOT_AUDIO_ACTION_TAG ||
        plan[25].method!=BGM || plan[26].method!=PLAYLIST ||
        plan[0].method!=BGM || plan[1].method!=PLAYLIST) return 0;
    for (uint32_t i=0;i<25;++i) {
        const CupBootAudioSite *s=plan+i;
        if ((s->field>>24)!=4u || s->field==SCENE_FIELD ||
            s->method<0x06000c54u || s->method>0x06000c70u ||
            (i!=3u && s->tag!=CUP_BOOT_AUDIO_ACTION_TAG &&
             (s->tag<0x020003bcu || s->tag>0x020003c7u))) return 0;
        for (uint32_t j=0;j<i;++j)
            if (s->field==plan[j].field || s->method==plan[j].method) return 0;
    }
    return 1;
}

static unsigned char *bind(const CupBootAudioSite *s,unsigned char *manager)
{
    unsigned char *leaf=cup_rt_new(s->tag,LEAF_BYTES);
    if (leaf) {
        if (!cup_rt_store_ref(leaf+TARGET,manager,MANAGER)) return 0;
        put(leaf+METHOD,s->method);
    }
    return leaf;
}

int cup_boot_audio_register_first(CupBootAudioEvents *out,uint32_t g,unsigned char *manager,
                                  const CupBootAudioSite *plan,uint32_t music,uint32_t playlist)
{
    if (!out || !g || g!=cup_rt_generation() || !cup_u_is_known_component(manager,MANAGER) ||
        cup_u_equal(manager,0) || out->registered || out->generation || out->manager || out->sites ||
        out->dispatching || out->scene_count || out->scene[0] || out->scene[1] || music>1u || playlist>1u || !plan_ok(plan))
        return 0;
    for (uint32_t i=0;i<25;++i)
        if (out->slots[i]) return 0;
    /* Prepare all private leaves and the actual typed list before publication.
       There are no user callbacks or other participants in this boot slice. */
    unsigned char *list=cup_boot_audio_predicate_new(g),*slots[25],*scene[2]={0,0};
    if (!list) return 0;
    for (uint32_t i=0;i<25;++i) {
        unsigned char *leaf=bind(plan+i,manager);
        if (!leaf) return 0;
        if (i==3u) {
            if (!cup_boot_audio_predicate_add(g,list,leaf)) return 0;
            slots[i]=list;
        } else slots[i]=leaf;
    }
    uint32_t n=0;
    if (music && !(scene[n++]=bind(plan+25,manager))) return 0;
    if (playlist && !(scene[n++]=bind(plan+26,manager))) return 0;
    if (g!=cup_rt_generation()) return 0;
    for (uint32_t i=0;i<25;++i) out->slots[i]=slots[i];
    out->scene[0]=scene[0]; out->scene[1]=scene[1]; out->scene_count=n;
    out->manager=manager; out->sites=plan; out->generation=g;
    out->registered=1;
    return 1;
}

int cup_boot_audio_read_registration(const CupBootAudioEvents *s,uint32_t g,uint32_t slot,uint32_t ordinal,
                                     uint32_t *method,unsigned char **target)
{
    if (!s || !g || g!=cup_rt_generation() || s->generation!=g || s->registered!=1 ||
        !method || !target || slot>=CUP_BOOT_AUDIO_EVENT_SLOTS || !s->sites ||
        !cup_u_is_known_component(s->manager,MANAGER) || cup_u_equal(s->manager,0)) return 0;
    unsigned char *leaf;
    if (slot==25u) {
        if (s->scene_count>2u || ordinal>=s->scene_count) return 0;
        leaf=s->scene[ordinal];
    } else if (slot==3u) {
        if (!cup_boot_audio_predicate_get(g,s->slots[3],ordinal,&leaf)) return 0;
    } else {
        if (ordinal) return 0;
        leaf=s->slots[slot];
    }
    if (!cup_rt_matches_payload(leaf,s->sites[slot].tag,LEAF_BYTES) ||
        (unsigned char *)(uintptr_t)word(leaf+TARGET)!=s->manager) return 0;
    uint32_t callback=word(leaf+METHOD);
    if (slot==25u ? (callback!=BGM && callback!=PLAYLIST) : callback!=s->sites[slot].method) return 0;
    *method=callback;
    *target=s->manager;
    return 1;
}

int cup_boot_audio_finish_loader_event(CupBootAudioEvents *s,uint32_t g,
                                      CupBootAudioAction music,CupBootAudioAction playlist,void *context)
{
    if (!s || !g || g!=cup_rt_generation() || s->generation!=g ||
        s->registered!=1u || s->dispatching || s->scene_count>2u ||
        !s->sites || !cup_u_is_known_component(s->manager,MANAGER) ||
        cup_u_equal(s->manager,0)) return 0;
    const uint32_t n=s->scene_count;
    if ((n<2u && s->scene[1]) || (!n && s->scene[0])) return 0;
    if (!n) return 1; /* Original null branch. */
    unsigned char *const leaves[]={s->scene[0],s->scene[1]};
    unsigned char *const receiver=s->manager;
    const CupBootAudioSite *const sites=s->sites;
    CupBootAudioAction thunk[2];
    uint32_t previous=0;
    for (uint32_t i=0;i<n;++i) {
        uint32_t method=0;
        unsigned char *target=0;
        if (!cup_boot_audio_read_registration(s,g,25u,i,&method,&target) ||
            target!=receiver || method<=previous) return 0;
        previous=method;
        thunk[i]=method==BGM ? music : playlist;
        if (!thunk[i]) return 0;
    }
    s->dispatching=1u;
    for (uint32_t i=0;i<n;++i) {
        const int result=thunk[i](context,receiver);
        if (g!=cup_rt_generation()) return 0; /* State is stale, do not republish. */
        if (s->generation!=g || s->registered!=1u || s->dispatching!=1u ||
            s->manager!=receiver || s->sites!=sites || s->scene_count!=n ||
            s->scene[0]!=leaves[0] || s->scene[1]!=leaves[1] ||
            !cup_u_is_known_component(receiver,MANAGER) || cup_u_equal(receiver,0)) {
            s->dispatching=0u;
            return 0;
        }
        if (result!=1) {
            s->dispatching=0u;
            return 0;
        }
    }
    /* The original clears only the completion event and only after Invoke. */
    s->scene[0]=s->scene[1]=0;
    s->scene_count=0u;
    s->dispatching=0u;
    return 1;
}
