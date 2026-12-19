#include "cuphead_stage_pcm_file_3ds.h"
#include "cuphead_object_arena.h"
#include "cuphead_sha256.h"

#define MAX_BYTES (UINT32_C(64)<<20)
#define MAX_BLOCKS 16384u
#define MAX_CLIPS 256u

static int distinct_storage(const CupStagePcmFile *state,const void *scratch,uint32_t bytes)
{
    const uintptr_t a=(uintptr_t)state,b=(uintptr_t)scratch;
    return a && b && bytes && sizeof *state<=UINTPTR_MAX-a && bytes<=UINTPTR_MAX-b &&
        (a+sizeof *state<=b || b+bytes<=a);
}

int cup_stage_pcm_file_open(CupStagePcmFile *s,uint32_t generation,
    const char *path,const CupStagePcmDiskCatalog *catalog,uint32_t clip_index,uint32_t channel,
    void *scratch,uint32_t scratch_bytes)
{
    if (!s || s->owner || !generation || generation!=cup_rt_generation() ||
        !path || !catalog || !catalog->blocks || !catalog->clips ||
        !catalog->bank_bytes || catalog->bank_bytes>MAX_BYTES ||
        catalog->block_count>MAX_BLOCKS || catalog->clip_count>MAX_CLIPS ||
        clip_index>=catalog->clip_count || !distinct_storage(s,scratch,scratch_bytes))
        return CUP_NDSP_PCM16_INVALID;
    const CupStagePcmDiskClip *c=&catalog->clips[clip_index];
    if ((c->channels!=1u && c->channels!=2u) || c->rate<8000u || c->rate>48000u ||
        !c->block_count || c->first_block>=catalog->block_count ||
        c->block_count>catalog->block_count-c->first_block)
        return CUP_NDSP_PCM16_INVALID;
    const uint32_t end=c->first_block+c->block_count;
    uint32_t offset=catalog->blocks[c->first_block].offset,frames=0,max_frames=0;
    for (uint32_t i=c->first_block;i<end;++i) {
        const CupStagePcmDiskBlock *b=&catalog->blocks[i];
        if (offset>catalog->bank_bytes || b->offset!=offset || (offset&1u) ||
            !b->frames || b->frames>CUP_NDSP_PCM16_MAX_SLOT_FRAMES ||
            b->bytes!=b->frames*c->channels*2u || b->bytes>scratch_bytes ||
            b->bytes>catalog->bank_bytes-offset)
            return CUP_NDSP_PCM16_INVALID;
        offset+=b->bytes;
        frames+=b->frames;
        if (max_frames<b->frames) max_frames=b->frames;
    }
    if (frames!=c->frames) return CUP_NDSP_PCM16_INVALID;
    FILE *file=fopen(path,"rb");
    if (!file) return CUP_NDSP_PCM16_BACKEND_ERROR;
    if (fseek(file,0,SEEK_END) || ftell(file)!=(long)catalog->bank_bytes ||
        fseek(file,(long)catalog->blocks[c->first_block].offset,SEEK_SET)) {
        fclose(file);
        return CUP_NDSP_PCM16_BACKEND_ERROR;
    }
    uint32_t token=0;
    const int result=cup_ndsp_pcm16_open(channel,c->rate,c->channels,max_frames,&token);
    if (result!=CUP_NDSP_PCM16_OK) {
        fclose(file);
        return result;
    }
    s->owner=s;s->file=file;s->catalog=catalog;s->scratch=scratch;s->scratch_bytes=scratch_bytes;
    s->generation=generation;s->token=token;s->next=c->first_block;s->end=end;
    s->staged=0;s->failed=0;
    return CUP_NDSP_PCM16_OK;
}

int cup_stage_pcm_file_pump(CupStagePcmFile *s)
{
    if (!s || s->owner!=s || !s->generation || s->generation!=cup_rt_generation())
        return CUP_NDSP_PCM16_INVALID;
    if (s->failed) return CUP_NDSP_PCM16_BACKEND_ERROR;
    if (s->next==s->end) return CUP_STAGE_PCM_EOF;
    const CupStagePcmDiskBlock *block=&s->catalog->blocks[s->next];
    if (!s->staged) {
        /* Open checked contiguous block ranges. Read sequentially, advancing
         * the stream once per block even if the DSP queue is full. A short
         * read, bad digest or failed submission cannot be retried implicitly:
         * only drain/close is permitted after a terminal error. */
        if (fread(s->scratch,1,block->bytes,s->file)!=block->bytes ||
            !cup_sha256_matches(s->scratch,block->bytes,block->digest)) {
            s->failed=1;
            return CUP_NDSP_PCM16_BACKEND_ERROR;
        }
        s->staged=1;
    }
    const int result=cup_ndsp_pcm16_submit(s->token,s->scratch,block->bytes,block->frames);
    if (result==CUP_NDSP_PCM16_OK) {
        s->staged=0;
        ++s->next;
    } else if (result!=CUP_NDSP_PCM16_BUSY) {
        s->staged=0;
        s->failed=1;
    }
    return result;
}

int cup_stage_pcm_file_close(CupStagePcmFile *s)
{
    if (!s || s->owner!=s) return CUP_NDSP_PCM16_INVALID;
    const int result=cup_ndsp_pcm16_close(s->token);
    if (result!=CUP_NDSP_PCM16_OK) return result;
    const int file_status=fclose(s->file);
    *s=(CupStagePcmFile){0};
    return file_status?CUP_NDSP_PCM16_BACKEND_ERROR:CUP_NDSP_PCM16_OK;
}

