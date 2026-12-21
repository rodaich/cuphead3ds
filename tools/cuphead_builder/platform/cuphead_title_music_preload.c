#include "cuphead_title_music_preload.h"
#include "cuphead_object_arena.h"

#define MUSIC UINT32_C(0x020003af)

static int live(const CupTitleMusicPreload *s)
{
    return s && s->owner==s && s->generation && s->generation==cup_rt_generation() &&
        !s->failed && s->queue->owner==s->queue && s->queue->generation==s->generation;
}
int cup_title_music_preload_bind(CupTitleMusicPreload *s,CupTitleAudioSdQueue *queue,
    const CupTitleMusicPreloadEngine *engine)
{
    if (!s || s->owner || s->generation || !queue || queue->owner!=queue || !queue->generation ||
        queue->generation!=cup_rt_generation() || !engine || !engine->current_loader ||
        !engine->dlc_enabled || !engine->create_coroutine) return 0;
    *s=(CupTitleMusicPreload){.owner=s,.queue=queue,.engine=*engine,.generation=queue->generation};
    return 1;
}
static int load(CupTitleMusicPreload *s,uint32_t frame,unsigned char *key,unsigned char *option,unsigned char **out)
{
    CupTitleAudioSdQueue *q=s->queue;
    CupTitleBundleRequest request;
    unsigned char *loader=0,*cached=0,*op=0,*co=0;
    uint32_t found=0,dlc=2;
    if (!cup_title_bundle_resolve_request(q->pending->names,q->bank->bundles,MUSIC,key,option,&request) ||
        request.ordinal>=CUP_TITLE_AUDIO_CLIP_LIMIT ||
        s->engine.current_loader(s->engine.context,&loader)!=1 || !live(s) || loader!=q->pending->loader ||
        !cup_aot_title_audio_cache_try_get(q->cache,loader,key,&found,&cached)) return 0;
    if (found) {
        *out=0; /* Static LoadAsset supplied a null completion delegate. */
        return 1;
    }
    if (s->engine.dlc_enabled(s->engine.context,&dlc)!=1 || dlc>1u || !live(s)) return 0;
    if (!dlc && request.row->location==1u) {
        *out=0;
        return 1;
    }
    if (!cup_aot_title_audio_operation_get(q->pending,loader,key,&op)) {
        CupTitleMusicPreloadEntry *entry=s->entries+request.ordinal;
        if (entry->handle || entry->job.owner ||
            !cup_aot_title_audio_operation_reserve(q->pending,key,&op) ||
            s->engine.create_coroutine(s->engine.context,loader,&co)!=1 || !live(s) || !co) return 0;
        for (uint32_t i=0;i<CUP_TITLE_AUDIO_CLIP_LIMIT;++i)
            if (s->entries[i].handle==co) return 0;
        if (!cup_title_audio_sd_iterator_begin(&entry->job,q,&entry->iterator,key,option,co,frame) ||
            !cup_aot_title_audio_operation_attach(q->pending,op,co)) return 0;
        entry->handle=co;
    }
    if (!cup_aot_title_audio_operation_coroutine(q->pending,op,&co)) return 0;
    uint32_t known=0;
    for (uint32_t i=0;i<CUP_TITLE_AUDIO_CLIP_LIMIT;++i)
        if (s->entries[i].handle==co && !s->entries[i].done) ++known;
    if (known!=1u || !cup_aot_title_audio_operation_subscribe(q->pending,op,0)) return 0;
    *out=co;
    return 1;
}
int cup_title_music_preload_start(CupTitleMusicPreload *s,uint32_t frame,const unsigned char *key,
    unsigned char *option,unsigned char **out)
{
    if (!live(s) || !frame || frame!=s->frame || !out || s->busy) return 0;
    s->busy=1u;
    const int ok=load(s,frame,(unsigned char *)key,option,out);
    s->busy=0u;
    if (!ok) s->failed=1u;
    return ok && live(s);
}
int cup_title_music_preload_await(const CupTitleMusicPreload *s,uint32_t frame,const unsigned char *handle,
    uint32_t *ready)
{
    if (!live(s) || s->busy || !frame || frame!=s->frame || !ready ||
        cup_rt_typeof(handle)!=s->queue->pending->coroutine_tag) return 0;
    for (uint32_t i=0;i<CUP_TITLE_AUDIO_CLIP_LIMIT;++i) {
        const CupTitleMusicPreloadEntry *e=s->entries+i;
        if (e->handle==handle) {
            *ready=e->done;
            return 1;
        }
    }
    return 0;
}
int cup_title_music_preload_tick(CupTitleMusicPreload *s,uint32_t frame)
{
    if (!live(s) || s->busy || !frame || frame<s->frame) return 0;
    if (frame==s->frame) return 1;
    s->busy=1;
    s->frame=frame;
    int ok=cup_title_audio_sd_queue_pump(s->queue,frame);
    for (uint32_t i=0;ok && i<CUP_TITLE_AUDIO_CLIP_LIMIT;++i) {
        CupTitleMusicPreloadEntry *e=s->entries+i;
        if (!e->handle || e->done) continue;
        const int step=cup_aot_title_audio_iterator_step(&e->iterator,frame);
        if (step==CUP_TITLE_AUDIO_DONE) e->done=1u;
        else if (step!=CUP_TITLE_AUDIO_WAIT) ok=0;
    }
    s->busy=0;
    if (!ok) s->failed=1u;
    return ok && live(s);
}
