#include "cuphead_title_audio_finish.h"
#include "cuphead_title_audio_completion.h"
#include "cuphead_object_arena.h"

typedef struct {
    CupTitleAudioClipBank *bank;
    CupTitleAudioCache *cache;
    CupTitleAudioOperations *pending;
    unsigned char *coroutine;
    int (*invoke)(void *,unsigned char *,unsigned char *);
    void *context;
} Finish;

static int admit(void *data,unsigned char *loader,unsigned char *key,unsigned char *clip,unsigned char *option)
{
    Finish *s=data;
    CupTitleBundleRequest request;
    unsigned char *operation=0,*coroutine=0;
    return cup_title_bundle_resolve_request(s->cache->names,s->bank->bundles,
        UINT32_C(0x020003af),key,option,&request) &&
        cup_title_audio_clip_bank_matches(s->bank,&request,clip) &&
        cup_aot_title_audio_operation_get(s->pending,loader,key,&operation)==1 &&
        cup_aot_title_audio_operation_coroutine(s->pending,operation,&coroutine)==1 &&
        coroutine==s->coroutine;
}

static int cache_clip(void *data,unsigned char *loader,unsigned char *key,unsigned char *clip,unsigned char *option)
{
    return cup_aot_title_audio_cache_add(((Finish *)data)->cache,loader,key,clip,option);
}
static int get(void *data,unsigned char *loader,unsigned char *key,unsigned char **op)
{
    return cup_aot_title_audio_operation_get(((Finish *)data)->pending,loader,key,op);
}
static int start(void *data,unsigned char *operation,uint32_t cursor[4])
{
    return cup_aot_title_audio_operation_handlers(((Finish *)data)->pending,operation,cursor);
}
static int next(void *data,uint32_t cursor[4],uint32_t *more)
{
    return cup_aot_title_audio_operation_next(((Finish *)data)->pending,cursor,more);
}
static int current(void *data,const uint32_t cursor[4],unsigned char **handler)
{
    return cup_aot_title_audio_operation_current(((Finish *)data)->pending,cursor,handler);
}
static int invoke_handler(void *data,unsigned char *handler,unsigned char *clip)
{
    Finish *s=data;
    return s->invoke(s->context,handler,clip);
}
static int dispose(void *data,uint32_t cursor[4])
{
    return cup_aot_title_audio_operation_dispose(((Finish *)data)->pending,cursor);
}
static int remove_operation(void *data,unsigned char *loader,unsigned char *key)
{
    return cup_aot_title_audio_operation_remove(((Finish *)data)->pending,loader,key);
}

int cup_title_audio_finish(CupTitleAudioClipBank *bank,CupTitleAudioCache *cache,CupTitleAudioOperations *pending,
    unsigned char *key,unsigned char *option,unsigned char *coroutine,unsigned char *clip,
    int (*invoke)(void *,unsigned char *,unsigned char *),void *context)
{
    const uint32_t generation=cup_rt_generation();
    if (!generation || !bank || !cache || !pending || !invoke || !coroutine ||
        bank->owner!=bank || cache->owner!=cache || pending->owner!=pending ||
        bank->generation!=generation || cache->generation!=generation || pending->generation!=generation ||
        !cache->names || cache->names!=pending->names || !cache->loader || cache->loader!=pending->loader ||
        bank->completing) return 0;
    Finish s={bank,cache,pending,coroutine,invoke,context};
    const CupTitleAudioCompletion edges={
        &s,admit,cache_clip,get,start,next,current,invoke_handler,dispose,remove_operation
    };
    bank->completing=1u;
    const int ok=cup_aot_title_audio_complete(&edges,cache->loader,key,option,clip);
    bank->completing=0u;
    return ok==1 && cup_rt_generation()==generation;
}
