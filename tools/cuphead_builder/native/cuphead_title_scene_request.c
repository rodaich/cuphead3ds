#include "cuphead_title_scene_request.h"
#include "cuphead_object_arena.h"
#include "cuphead_boot_statics.h"
#include "cuphead_managed_string.h"

static int live(const CupTitleSceneRequest *s)
{
    return s && s->owner==s && !s->failed && s->generation && s->generation==cup_rt_generation();
}
static uint32_t word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static void put(unsigned char *p,uint32_t w)
{
    for (uint32_t i=0;i<4u;++i) p[i]=(unsigned char)(w>>(8u*i));
}

static int title_key(const unsigned char *value)
{
    static const uint16_t auth[]={'s','c','e','n','e','_','t','i','t','l','e'};
    uint32_t count=0;
    if (!cup_rt_string_length(value,&count) || count!=sizeof auth/sizeof *auth) return 0;
    for (uint32_t i=0;i<count;++i) {
        uint16_t u=0;
        if (!cup_rt_string_char_at(value,i,&u) || u!=auth[i]) return 0;
    }
    return 1;
}

int cup_title_scene_request_bind(CupTitleSceneRequest *s,uint32_t g,const CupBootStartFlow *source,
                                 const CupTitleSceneBackend *b)
{
    if (!s || s->owner || s->generation || !source || source->owner!=source || source->generation!=g ||
        !g || g!=cup_rt_generation() || !b || !b->enqueue || !b->activated) return 0;
    s->source=source;
    s->backend=*b;
    s->generation=g;
    s->owner=s;
    return 1;
}

int cup_title_scene_request_start(void *context,uint32_t index,uint32_t mode,unsigned char **out)
{
    CupTitleSceneRequest *s=context;
    if (!live(s) || s->busy || s->operation || !out || index!=1u || mode ||
        !s->source->busy || !s->source->parent.busy || s->source->failed ||
        !cup_rt_matches_payload(s->source->parent.iterator,CUP_FIRST_START_ITERATOR,92u)) return 0;
    const unsigned char *it=s->source->parent.iterator;
    uint32_t full=0,handle=0;
    const unsigned char *title=(const unsigned char *)(uintptr_t)word(it+40u);
    const uint32_t g=s->generation,revision=cup_u_scene_membership_world_revision(g);
    /* Requires the live authored boot world and advanced original iterator;
     * a typed AsyncOperation alone is not permission to jump to title. */
    if (!revision || word(it+88u)!=UINT32_MAX || word(it+80u) ||
        !cup_u_boot_read_flag(0x04001709u,&full) || full!=1u ||
        !title_key(title)) return 0;
    unsigned char *object=cup_rt_new(CUP_START_ASYNC_OPERATION,4u);
    if (!object) return 0;
    s->busy=1;
    int started=s->backend.enqueue(s->backend.context,g,index,mode,&handle);
    s->busy=0;
    if (started!=1 || !live(s) || !handle || !cup_scene_title_open_publication(&s->world,g,revision,handle)) {
        s->failed=1;
        return 0;
    }
    put(object,handle);
    s->operation=object;
    *out=object;
    return 1;
}

int cup_title_scene_request_publish(CupTitleSceneRequest *s,const CupSceneForestContract *contract,
                                    const CupVerifiedSceneForestInstance *instance)
{
    if (!live(s) || s->busy || !s->operation || s->activated || !contract ||
        contract->build_index!=1u || !instance || word(s->operation)!=instance->loader_handle)
        return 0;
    const uint32_t g=s->generation, old_epoch=cup_u_scene_membership_world_epoch(g);
    if (!old_epoch) return 0;
    s->busy=1;
    const int ok=cup_scene_destination_publish_forest(&s->world,contract,instance);
    s->busy=0;
    if (!ok || !live(s)) return 0;
    const uint32_t epoch=cup_u_scene_membership_world_epoch(g);
    if (epoch!=old_epoch+1u || !epoch ||
        cup_u_scene_membership_world_revision(g)!=s->world.source_world_revision+1u) {
        s->failed=1;
        return 0;
    }
    s->published_epoch=epoch;
    return 1;
}

int cup_title_scene_request_finish(CupTitleSceneRequest *s,uint32_t loader_handle)
{
    if (!live(s) || s->busy || !s->operation || !s->world.world_published ||
        loader_handle!=s->world.handle || loader_handle!=word(s->operation) || s->activated)
        return 0;
    const uint32_t g=s->generation, epoch=cup_u_scene_membership_world_epoch(g);
    if (!epoch || epoch!=s->published_epoch) return 0;
    /* The exact loader can run legitimate Awake/Start admission and
     * DontDestroyOnLoad here. They do not publish a different scene. */
    s->busy=1;
    const int done=s->backend.activated(s->backend.context,g,loader_handle);
    s->busy=0;
    if (done!=1 || !live(s) || epoch!=cup_u_scene_membership_world_epoch(g)) return 0;
    s->activated=1;
    return 1;
}

int cup_title_scene_request_is_active(const CupTitleSceneRequest *s)
{
    return live(s) && !s->busy && s->activated && s->published_epoch &&
        s->published_epoch==cup_u_scene_membership_world_epoch(s->generation);
}
