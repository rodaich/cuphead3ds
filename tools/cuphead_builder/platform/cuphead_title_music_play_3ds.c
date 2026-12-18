#include "cuphead_title_music_play_3ds.h"
#include "cuphead_object_arena.h"

#define AUDIO_LOADER UINT32_C(0x020003af)

static int scratch_disjoint(const CupTitleMusicWorkspaces *w,const void *stream,uint32_t bytes)
{
    const uintptr_t start=(uintptr_t)stream;
    if (!w || !start || !bytes || bytes>UINTPTR_MAX-start) return 0;
    const CupTitleMusicScratch spans[]={w->index_packed,w->index,w->block_packed,w->block,w->metadata};
    for (uint32_t i=0;i<5u;++i) {
        const uintptr_t a=(uintptr_t)spans[i].data;
        const uint32_t n=spans[i].capacity;
        if (!a || !n || n>UINTPTR_MAX-a || (start<a+n && a<start+bytes)) return 0;
    }
    return 1;
}

static int prepare(CupTitleMusicPrepared *prepared,const CupTitleBundleRequest *request,
    const CupTitleBundleCatalog *bundles,const CupTitleMusicPcmCatalog *pcm,
    const char *bundle_directory,const CupTitleMusicWorkspaces *work,
    CupTitleBundleVisitObject visit,void *context)
{
    if (!prepared || prepared->owner || prepared->track || prepared->generation || prepared->preparing ||
        !request || !bundles || !pcm || !bundle_directory || !*bundle_directory || !work)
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
    *prepared=(CupTitleMusicPrepared){prepared,track,generation,0};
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
    if (!prepared || prepared->owner || prepared->track || prepared->generation ||
        prepared->preparing || !out) return CUP_NDSP_PCM16_INVALID;
    CupTitleMusicPrepared candidate={0};
    CupTitleAudioClipFields fields;
    const int status=prepare(&candidate,request,bundles,pcm,bundle_directory,work,read_fields,&fields);
    if (status!=CUP_NDSP_PCM16_OK) return status;
    const CupStagePcmDiskClip *clip=candidate.track->disk->clips;
    if (fields.channels!=clip->channels || fields.rate!=clip->rate)
        return CUP_NDSP_PCM16_INVALID;
    *out=fields;
    *prepared=(CupTitleMusicPrepared){prepared,candidate.track,candidate.generation,0};
    return CUP_NDSP_PCM16_OK;
}

int cup_title_music_open_prepared(CupStagePcmFile *stream,const CupTitleMusicPrepared *prepared,
    const char *pcm_directory,uint32_t channel,void *scratch,uint32_t scratch_bytes)
{
    if (!stream || stream->owner || !prepared || prepared->owner!=prepared ||
        !prepared->generation || prepared->generation!=cup_rt_generation() || !prepared->track ||
        !pcm_directory || !*pcm_directory || channel>=24u || !scratch || !scratch_bytes)
        return CUP_NDSP_PCM16_INVALID;
    const CupTitleMusicPcmTrack *track=prepared->track;
    char path[768];
    const int n=snprintf(path,sizeof path,"%s/%s",pcm_directory,track->basename);
    if (n<=0 || (size_t)n>=sizeof path) return CUP_NDSP_PCM16_INVALID;
    return cup_stage_pcm_file_open(stream,prepared->generation,path,track->disk,0u,channel,scratch,scratch_bytes);
}


int cup_title_music_play_open(CupStagePcmFile *stream,const CupTitleBundleRequest *request,
    const CupTitleBundleCatalog *bundles,const CupTitleMusicPcmCatalog *pcm,
    const char *bundle_directory,const char *pcm_directory,const CupTitleMusicWorkspaces *work,
    uint32_t channel,void *scratch,uint32_t scratch_bytes)
{
    if (!stream || stream->owner || !pcm_directory || !*pcm_directory || channel>=24u ||
        !scratch_disjoint(work,scratch,scratch_bytes)) return CUP_NDSP_PCM16_INVALID;
    CupTitleMusicPrepared prepared={0};
    const int status=cup_title_music_prepare(&prepared,request,bundles,pcm,bundle_directory,work);
    return status==CUP_NDSP_PCM16_OK ?
        cup_title_music_open_prepared(stream,&prepared,pcm_directory,channel,scratch,scratch_bytes) : status;
}
