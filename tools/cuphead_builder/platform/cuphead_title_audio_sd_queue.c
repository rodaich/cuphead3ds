#include "cuphead_title_audio_sd_queue.h"
#include "cuphead_object_arena.h"

#define MUSIC UINT32_C(0x020003af)
enum { QUEUED=1, READY=2, FAILED=3 };

static int live(const CupTitleAudioSdQueue *q)
{
    return q && q->owner==q && q->generation && q->generation==cup_rt_generation() &&
        q->bank->owner==q->bank && q->bank->generation==q->generation &&
        q->cache->owner==q->cache && q->cache->generation==q->generation &&
        q->pending->owner==q->pending && q->pending->generation==q->generation;
}
static CupTitleAudioSdJob *job(void *data)
{
    CupTitleAudioSdJob *j=data;
    return j && j->owner==j && live(j->queue) && !j->queue->busy ? j:0;
}
static CupTitleAudioSdRoute *route(CupTitleAudioSdJob *j)
{
    return j->queue->routes+j->request.ordinal;
}
static uint32_t next_id(CupTitleAudioSdQueue *q)
{
    return q->serial==UINT32_MAX?0:++q->serial;
}
static int read_count(void *data,uint32_t *out)
{
    CupTitleAudioSdJob *j=job(data);
    return j && j->queue->engine.read_counter(j->queue->engine.context,out)==1;
}
static int write_count(void *data,uint32_t count)
{
    CupTitleAudioSdJob *j=job(data);
    return j && j->queue->engine.write_counter(j->queue->engine.context,count)==1;
}
static int find(void *data,const unsigned char *key,uint32_t *found,uint32_t *bundle)
{
    CupTitleAudioSdJob *j=job(data);
    if (!j || j->key!=key) return 0;
    *bundle=route(j)->bundle;
    *found=*bundle!=0;
    return 1;
}
static int submit(CupTitleAudioSdJob *j,uint32_t kind,uint32_t *out)
{
    CupTitleAudioSdRoute *r=route(j);
    if (r->state) return 0;
    const uint32_t token=next_id(j->queue);
    if (!token) return 0;
    r->job=token;
    r->kind=(uint8_t)kind;
    r->state=QUEUED;
    *out=token;
    return 1;
}
static int adjust(CupTitleAudioSdQueue *q,uint32_t delta)
{
    uint32_t count;
    return q->engine.read_counter(q->engine.context,&count)==1 && live(q) &&
        q->engine.write_counter(q->engine.context,count+delta)==1 && live(q);
}

static int start_bundle(void *data,const unsigned char *key,uint32_t *child)
{
    CupTitleAudioSdJob *j=job(data);
    if (!j || j->key!=key || route(j)->bundle || route(j)->state) return 0;
    CupTitleAudioSdQueue *q=j->queue;
    uint32_t native=0;
    q->busy=1;
    /* Unity starts the real child through its first yield here. The
     * shared counter remains incremented while file I/O is pending. */
    const int authorized=adjust(q,1) &&
        q->engine.uses_file_path(q->engine.context,j->request.row->location,&native)==1 &&
        native==1 && live(q);
    q->busy=0;
    return authorized && submit(j,CUP_TITLE_AWAIT_BUNDLE,child);
}
static int matches(CupTitleAudioSdJob *j,uint32_t kind,uint32_t handle)
{
    return j && handle && route(j)->kind==kind && route(j)->job==handle;
}
static int poll(void *data,uint32_t kind,uint32_t handle,uint32_t *ready)
{
    CupTitleAudioSdJob *j=job(data);
    if (!matches(j,kind,handle) || route(j)->state==FAILED) return 0;
    *ready=route(j)->state==READY;
    return 1;
}
static void consume(CupTitleAudioSdRoute *r)
{
    r->job=0;
    r->kind=0;
    r->state=0;
}
static int read_bundle(void *data,const unsigned char *key,uint32_t child,uint32_t *bundle)
{
    CupTitleAudioSdJob *j=job(data);
    if (!matches(j,CUP_TITLE_AWAIT_BUNDLE,child) || j->key!=key || route(j)->state!=READY ||
        !route(j)->bundle) return 0;
    *bundle=route(j)->bundle;
    consume(route(j));
    return 1;
}
static int start_clip(void *data,const unsigned char *key,uint32_t bundle,uint32_t *request)
{
    CupTitleAudioSdJob *j=job(data);
    return j && j->key==key && bundle && route(j)->bundle==bundle && submit(j,CUP_TITLE_AWAIT_CLIP,request);
}
static int read_clip(void *data,uint32_t request,unsigned char **clip)
{
    CupTitleAudioSdJob *j=job(data);
    if (!matches(j,CUP_TITLE_AWAIT_CLIP,request) || route(j)->state!=READY ||
        !cup_title_audio_clip_bank_matches(j->queue->bank,&j->request,route(j)->clip)) return 0;
    *clip=route(j)->clip;
    consume(route(j));
    return 1;
}
static int finish(void *data,unsigned char *key,unsigned char *option,unsigned char *coroutine,unsigned char *clip)
{
    CupTitleAudioSdJob *j=job(data);
    return j && j->key==key && j->option==option && j->coroutine==coroutine &&
        cup_title_audio_finish(j->queue->bank,j->queue->cache,j->queue->pending,key,option,coroutine,clip,
                               j->queue->engine.invoke,j->queue->engine.context);
}
static int unload_policy(void *data,uint32_t *out)
{
    CupTitleAudioSdJob *j=job(data);
    return j && j->queue->engine.unload_immediately(j->queue->engine.context,out)==1;
}

int cup_title_audio_sd_queue_bind(CupTitleAudioSdQueue *q,CupTitleAudioClipBank *bank,
    CupTitleAudioCache *cache,CupTitleAudioOperations *pending,const char *directory,
    const CupTitleMusicWorkspaces *work,const CupTitleAudioSdEngine *engine)
{
    const uint32_t g=cup_rt_generation();
    if (!q || q->owner || q->generation || !g || !bank || bank->owner!=bank || bank->generation!=g ||
        !cache || cache->owner!=cache || cache->generation!=g || !pending || pending->owner!=pending ||
        pending->generation!=g || cache->names!=pending->names || cache->loader!=pending->loader ||
        !directory || !*directory || !work || !engine || !engine->read_counter || !engine->write_counter ||
        !engine->uses_file_path || !engine->unload_immediately || !engine->invoke) return 0;
    *q=(CupTitleAudioSdQueue){.owner=q,.bank=bank,.cache=cache,.pending=pending,.directory=directory,
        .work=work,.engine=*engine,.generation=g};
    return 1;
}

static int bind_iterator(CupTitleAudioSdJob *j,CupTitleAudioSdQueue *q,CupTitleAudioIterator *it,
    unsigned char *key,unsigned char *option,unsigned char *coroutine,int starting)
{
    CupTitleBundleRequest request;
    if (!j || j->owner || !live(q) || q->busy || !coroutine || !it ||
        !cup_title_bundle_resolve_request(q->pending->names,q->bank->bundles,MUSIC,key,option,&request) ||
        request.ordinal>=CUP_TITLE_AUDIO_CLIP_LIMIT) return 0;
    unsigned char *entry=0,*linked=0;
    if (!cup_aot_title_audio_operation_get(q->pending,q->pending->loader,key,&entry) ||
        (starting?!cup_aot_title_audio_operation_unattached(q->pending,entry):
         (!cup_aot_title_audio_operation_coroutine(q->pending,entry,&linked) || linked!=coroutine))) return 0;
    *j=(CupTitleAudioSdJob){j,q,request,key,option,coroutine};
    const CupTitleAudioIteratorOps ops={j,read_count,write_count,find,start_bundle,poll,read_bundle,
        start_clip,read_clip,finish,unload_policy};
    if (cup_aot_title_audio_iterator_bind(it,&ops,key,option,coroutine,q->pending->coroutine_tag,
                                         request.row->location)) return 1;
    *j=(CupTitleAudioSdJob){0};
    return 0;
}

int cup_title_audio_sd_iterator_bind(CupTitleAudioSdJob *j,CupTitleAudioSdQueue *q,CupTitleAudioIterator *it,
    unsigned char *key,unsigned char *option,unsigned char *coroutine)
{
    return bind_iterator(j,q,it,key,option,coroutine,0);
}

int cup_title_audio_sd_iterator_begin(CupTitleAudioSdJob *j,CupTitleAudioSdQueue *q,CupTitleAudioIterator *it,
    unsigned char *key,unsigned char *option,unsigned char *coroutine,uint32_t frame)
{
    if (!frame || !bind_iterator(j,q,it,key,option,coroutine,1)) return 0;
    return cup_aot_title_audio_iterator_step(it,frame)==CUP_TITLE_AUDIO_WAIT;
}

static int process(CupTitleAudioSdQueue *q,uint32_t ordinal,CupTitleAudioSdRoute *r)
{
    const CupTitleBundleCatalog *catalog=q->bank->bundles;
    const CupTitleBundleRow *row=catalog->banks[1].rows+ordinal;
    if (r->kind==CUP_TITLE_AWAIT_CLIP) {
        const CupTitleBundleRequest request={row,MUSIC,ordinal,q->generation};
        /* First clip publication authenticates an actual file read even
         * after bundle admission. Published clips retain Unity identity. */
        return cup_title_audio_clip_bank_load(q->bank,&request,q->directory,q->work,&r->clip);
    }
    if (r->kind!=CUP_TITLE_AWAIT_BUNDLE || r->bundle) return 0;
    CupTitleBundleFile file={0};
    if (!cup_title_bundle_open(&file,catalog,MUSIC,ordinal,row->key,row->key_units,row->location,q->directory,
                               q->work->metadata.data,q->work->metadata.capacity)) return 0;
    if (!cup_title_bundle_close(&file)) return 0;
    const uint32_t id=next_id(q);
    if (!id || !adjust(q,UINT32_MAX)) return 0;
    r->bundle=id;
    return 1;
}

int cup_title_audio_sd_queue_pump(CupTitleAudioSdQueue *q,uint32_t frame)
{
    if (!live(q) || q->busy || !frame || frame<q->frame) return 0;
    if (frame==q->frame) return 1;
    q->frame=frame;
    const uint32_t count=q->bank->bundles->banks[1].count;
    if (!count || count>CUP_TITLE_AUDIO_CLIP_LIMIT) return 0;
    uint32_t chosen=count;
    for (uint32_t i=0;i<count;++i)
        if (q->routes[i].state==QUEUED && (chosen==count || q->routes[i].job<q->routes[chosen].job)) chosen=i;
    if (chosen==count) return 1;
    q->busy=1;
    CupTitleAudioSdRoute *r=q->routes+chosen;
    r->state=process(q,chosen,r) && live(q)?READY:FAILED;
    q->busy=0;
    return r->state==READY;
}
