#include "cuphead_title_music_play_3ds.h"
#include "cuphead_object_arena.h"

#define AUDIO_LOADER UINT32_C(0x020003af)

static int spans_disjoint(const void *left,uint32_t left_bytes,const void *right,uint32_t right_bytes)
{
    const uintptr_t a=(uintptr_t)left,b=(uintptr_t)right;
    return a && b && left_bytes && right_bytes && left_bytes<=UINTPTR_MAX-a &&
        right_bytes<=UINTPTR_MAX-b && (a+left_bytes<=b || b+right_bytes<=a);
}

static int scratch_disjoint(const CupTitleMusicWorkspaces *w,const void *stream,uint32_t bytes)
{
    if (!w) return 0;
    const CupTitleMusicScratch spans[]={w->index_packed,w->index,w->block_packed,w->block,w->metadata};
    if (!spans_disjoint(stream,bytes,w,sizeof *w)) return 0;
    for (uint32_t i=0;i<5u;++i)
        if (!spans_disjoint(stream,bytes,spans[i].data,spans[i].capacity)) return 0;
    return 1;
}

static int prepare(CupTitleMusicPrepared *prepared,const CupTitleBundleRequest *request,
    const CupTitleBundleCatalog *bundles,const CupTitleMusicPcmCatalog *pcm,
    const char *bundle_directory,const CupTitleMusicWorkspaces *work,
    CupTitleBundleVisitObject visit,void *context)
{
    if (!prepared || prepared->owner || prepared->track || prepared->source || prepared->generation || prepared->preparing ||
        !request || !bundles || !pcm || !bundle_directory || !*bundle_directory ||
        !scratch_disjoint(work,prepared,sizeof *prepared) ||
        !spans_disjoint(prepared,sizeof *prepared,request,sizeof *request))
        return CUP_NDSP_PCM16_INVALID;
    const uint32_t generation=request->generation,ordinal=request->ordinal;
    const CupTitleBundleBank *bank=&bundles->banks[1];
    if (!generation || generation!=cup_rt_generation() || request->loader!=AUDIO_LOADER ||
        bank->loader_tag!=AUDIO_LOADER || !bank->rows || bank->count>64u ||
        ordinal>=bank->count || request->row!=bank->rows+ordinal)
        return CUP_NDSP_PCM16_INVALID;
    const CupTitleBundleRow *row=request->row;
    prepared->preparing=1;
    const CupTitleMusicPcmTrack *track=cup_title_music_pcm_visit(pcm,bundles,
        ordinal,row->key,row->key_units,row->location,bundle_directory,work,visit,context,NULL);
    prepared->preparing=0;
    if (!track) return CUP_NDSP_PCM16_BACKEND_ERROR;
    if (generation!=cup_rt_generation()) return CUP_NDSP_PCM16_INVALID;
    /* The title builder emits one complete, contiguous clip per PCM file. */
    const CupStagePcmDiskCatalog *disk=track->disk;
    if (!disk->blocks || !disk->clips || disk->clip_count!=1u ||
        disk->clips[0].first_block || disk->clips[0].block_count!=disk->block_count ||
        !disk->block_count || disk->block_count>16384u || disk->blocks[0].offset)
        return CUP_NDSP_PCM16_INVALID;
    const CupStagePcmDiskBlock *last=disk->blocks+disk->block_count-1u;
    if (last->offset>disk->bank_bytes || last->bytes!=disk->bank_bytes-last->offset)
        return CUP_NDSP_PCM16_INVALID;
    *prepared=(CupTitleMusicPrepared){prepared,track,row,generation,0};
    return CUP_NDSP_PCM16_OK;
}

int cup_title_music_prepare(CupTitleMusicPrepared *prepared,const CupTitleBundleRequest *request,
    const CupTitleBundleCatalog *bundles,const CupTitleMusicPcmCatalog *pcm,
    const char *bundle_directory,const CupTitleMusicWorkspaces *work)
{
    return prepare(prepared,request,bundles,pcm,bundle_directory,work,NULL,NULL);
}

int cup_title_music_prepare_clip(CupTitleMusicPrepared *prepared,const CupTitleBundleRequest *request,
    const CupTitleBundleCatalog *bundles,const CupTitleMusicPcmCatalog *pcm,
    const char *bundle_directory,const CupTitleMusicWorkspaces *work,
    CupTitleBundleVisitObject visit,void *context)
{
    if (!visit) return CUP_NDSP_PCM16_INVALID;
    return prepare(prepared,request,bundles,pcm,bundle_directory,work,visit,context);
}

static int read_fields(void *context,const CupTitleBundleRow *row,const CupTitleCabObject *object,
    CupTitleBundleReadObject reader,void *borrow)
{
    return row && cup_title_music_read_clip_fields(object,reader,borrow,context);
}

int cup_title_music_prepare_fields(CupTitleMusicPrepared *prepared,const CupTitleBundleRequest *request,
    const CupTitleBundleCatalog *bundles,const CupTitleMusicPcmCatalog *pcm,
    const char *bundle_directory,const CupTitleMusicWorkspaces *work,CupTitleAudioClipFields *out)
{
    if (!prepared || prepared->owner || prepared->track || prepared->source || prepared->generation ||
        prepared->preparing || !out ||
        !scratch_disjoint(work,prepared,sizeof *prepared) ||
        !scratch_disjoint(work,out,sizeof *out) ||
        !spans_disjoint(prepared,sizeof *prepared,out,sizeof *out) ||
        !spans_disjoint(prepared,sizeof *prepared,request,sizeof *request) ||
        !spans_disjoint(out,sizeof *out,request,sizeof *request))
        return CUP_NDSP_PCM16_INVALID;
    CupTitleMusicPrepared candidate={0};
    CupTitleAudioClipFields fields;
    const int status=prepare(&candidate,request,bundles,pcm,bundle_directory,work,read_fields,&fields);
    if (status!=CUP_NDSP_PCM16_OK) return status;
    const CupStagePcmDiskClip *clip=candidate.track->disk->clips;
    if (fields.channels!=clip->channels || fields.rate!=clip->rate)
        return CUP_NDSP_PCM16_INVALID;
    *out=fields;
    *prepared=(CupTitleMusicPrepared){prepared,candidate.track,candidate.source,candidate.generation,0};
    return CUP_NDSP_PCM16_OK;
}

int cup_title_music_open_prepared(CupStagePcmFile *stream,const CupTitleMusicPrepared *prepared,
    const char *pcm_directory,uint32_t channel,void *scratch,uint32_t scratch_bytes)
{
    if (!stream || stream->owner || !prepared || prepared->owner!=prepared ||
        !prepared->generation || prepared->generation!=cup_rt_generation() || !prepared->track ||
        !pcm_directory || !*pcm_directory || channel>=24u ||
        !spans_disjoint(prepared,sizeof *prepared,scratch,scratch_bytes) ||
        !spans_disjoint(prepared,sizeof *prepared,stream,sizeof *stream))
        return CUP_NDSP_PCM16_INVALID;
    const CupTitleMusicPcmTrack *track=prepared->track;
    char path[768];
    const int n=snprintf(path,sizeof path,"%s/%s",pcm_directory,track->basename);
    if (n<=0 || (size_t)n>=sizeof path) return CUP_NDSP_PCM16_INVALID;
    return cup_stage_pcm_file_open(stream,prepared->generation,path,track->disk,0u,channel,scratch,scratch_bytes);
}


static int valid_prepared(const CupTitleMusicPrepared *p,uint32_t generation)
{
    return p && p->owner==p && generation && p->generation==generation &&
        generation==cup_rt_generation() && p->source && p->track && !p->preparing;
}

static int authorize_clip(CupTitleMusicClipBinding *b,const CupTitleMusicPrepared *p,
    const unsigned char *clip,uint32_t type,uint32_t generation,CupTitleMusicClipAuthority check,void *ctx)
{
    if (!b || b->checking || !valid_prepared(p,generation) || !type || !check ||
        cup_rt_typeof(clip)!=type) return 0;
    const CupTitleBundleRow *source=p->source;
    const CupTitleMusicPcmTrack *track=p->track;
    const uint32_t watermark=cup_rt_allocation_checkpoint();
    b->checking=1;
    const int accepted=check(ctx,clip,generation,type,source);
    b->checking=0;
    return accepted==1 && valid_prepared(p,generation) && p->source==source &&
        p->track==track && watermark==cup_rt_allocation_checkpoint() && cup_rt_typeof(clip)==type;
}

int cup_title_music_bind_clip(CupTitleMusicClipBinding *b,const CupTitleMusicPrepared *p,
    const unsigned char *clip,CupTitleMusicClipAuthority check,void *ctx)
{
    if (!b || b->owner || !p || !clip) return 0;
    const uint32_t gen=p->generation,type=cup_rt_typeof(clip);
    if (!authorize_clip(b,p,clip,type,gen,check,ctx) || b->owner) return 0;
    *b=(CupTitleMusicClipBinding){b,p,p->track,p->source,clip,check,ctx,gen,type,0};
    return 1;
}

int cup_title_music_open_bound_clip(CupStagePcmFile *stream,CupTitleMusicClipBinding *b,
    const unsigned char *clip,const char *directory,uint32_t channel,void *scratch,uint32_t bytes)
{
    if (!stream || stream->owner || !b || b->owner!=b || b->clip!=clip ||
        !spans_disjoint(b,sizeof *b,scratch,bytes) ||
        !spans_disjoint(b,sizeof *b,stream,sizeof *stream) ||
        !valid_prepared(b->prepared,b->generation) || b->source!=b->prepared->source ||
        b->track!=b->prepared->track || !authorize_clip(b,b->prepared,clip,b->type,b->generation,b->authority,b->context))
        return CUP_NDSP_PCM16_INVALID;
    return cup_title_music_open_prepared(stream,b->prepared,directory,channel,scratch,bytes);
}

int cup_title_music_play_open(CupStagePcmFile *stream,const CupTitleBundleRequest *request,
    const CupTitleBundleCatalog *bundles,const CupTitleMusicPcmCatalog *pcm,
    const char *bundle_directory,const char *pcm_directory,const CupTitleMusicWorkspaces *work,
    uint32_t channel,void *scratch,uint32_t scratch_bytes)
{
    if (!stream || stream->owner || !pcm_directory || !*pcm_directory || channel>=24u ||
        !scratch_disjoint(work,scratch,scratch_bytes) ||
        !scratch_disjoint(work,stream,sizeof *stream) ||
        !spans_disjoint(stream,sizeof *stream,scratch,scratch_bytes)) return CUP_NDSP_PCM16_INVALID;
    CupTitleMusicPrepared prepared={0};
    const int status=cup_title_music_prepare(&prepared,request,bundles,pcm,bundle_directory,work);
    return status==CUP_NDSP_PCM16_OK ?
        cup_title_music_open_prepared(stream,&prepared,pcm_directory,channel,scratch,scratch_bytes) : status;
}

int cup_title_music_frame_start(CupTitleMusicFrameStream *s,CupTitleMusicClipBinding *clip_binding,
    const unsigned char *clip,const char *directory,uint32_t channel,void *scratch,uint32_t bytes)
{
    if (!s || s->owner || s->file.owner || s->busy || s->draining || s->terminal || s->last_frame ||
        !spans_disjoint(s,sizeof *s,scratch,bytes) ||
        !spans_disjoint(s,sizeof *s,clip_binding,sizeof *clip_binding) ||
        !spans_disjoint(s,sizeof *s,clip_binding->prepared,sizeof *clip_binding->prepared))
        return CUP_NDSP_PCM16_INVALID;
    s->owner=s;
    s->busy=1;
    const int status=cup_title_music_open_bound_clip(&s->file,clip_binding,clip,directory,channel,scratch,bytes);
    s->busy=0;
    if (status!=CUP_NDSP_PCM16_OK) *s=(CupTitleMusicFrameStream){0};
    return status;
}

static int close_frame_stream(CupTitleMusicFrameStream *s,int final_status)
{
    const int status=cup_stage_pcm_file_close(&s->file);
    if (!s->file.owner) {
        *s=(CupTitleMusicFrameStream){0};
        return status==CUP_NDSP_PCM16_OK?final_status:status;
    }
    s->busy=0;
    return status;
}

int cup_title_music_frame_tick(CupTitleMusicFrameStream *s,uint32_t generation,uint32_t frame)
{
    if (!s || s->owner!=s || s->file.owner!=&s->file || s->busy ||
        !generation || generation!=s->file.generation || frame<=s->last_frame)
        return CUP_NDSP_PCM16_INVALID;
    s->busy=1;
    s->last_frame=frame;
    if (!s->draining && generation!=cup_rt_generation()) {
        s->draining=1;
        s->terminal=CUP_NDSP_PCM16_INVALID;
    }
    if (!s->draining) {
        /* The backend has two slots. Prime/refill both and allow one extra
         * probe for EOF or backpressure; do not spin inside the frame. */
        for (unsigned i=0;i<3u;++i) {
            const int status=cup_stage_pcm_file_pump(&s->file);
            if (status==CUP_NDSP_PCM16_OK) continue;
            if (status==CUP_NDSP_PCM16_BUSY) {
                s->busy=0;
                return status;
            }
            s->draining=1;
            s->terminal=(uint8_t)status;
            break;
        }
    }
    if (s->draining) return close_frame_stream(s,s->terminal);
    s->busy=0;
    return CUP_NDSP_PCM16_OK;
}

int cup_title_music_frame_retire(CupTitleMusicFrameStream *s)
{
    if (!s || s->busy || (s->owner && s->owner!=s)) return CUP_NDSP_PCM16_INVALID;
    if (!s->owner) return !s->file.owner?CUP_NDSP_PCM16_OK:CUP_NDSP_PCM16_INVALID;
    if (s->file.owner!=&s->file) return CUP_NDSP_PCM16_INVALID;
    s->busy=1;
    s->draining=1;
    s->terminal=CUP_NDSP_PCM16_OK;
    return close_frame_stream(s,CUP_NDSP_PCM16_OK);
}

int cup_title_music_frame_service(void *context,uint32_t generation,uint32_t epoch,uint32_t frame)
{
    CupTitleMusicFrameStream *s=context;
    if (!s || !generation || generation!=cup_rt_generation() || !epoch || !frame || s->busy)
        return 0;
    if (!s->owner) return !s->file.owner;
    const int result=cup_title_music_frame_tick(s,generation,frame);
    return result==CUP_NDSP_PCM16_OK || result==CUP_NDSP_PCM16_BUSY || result==CUP_STAGE_PCM_EOF;
}

int cup_title_music_frame_release(void *context)
{
    return cup_title_music_frame_retire(context)==CUP_NDSP_PCM16_OK;
}
