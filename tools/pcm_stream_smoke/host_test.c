#include "pcm_fixture.h"
#include "cuphead_object_arena.h"
#include "cuphead_sha256.h"
#include <assert.h>
#include <string.h>

static _Alignas(8) unsigned char arena[512], next_arena[512];
static unsigned char scratch[FIXTURE_FRAMES*4];
static uint32_t opened, next_token, queued, submitted, reject_submit;

CupNdspPcm16Result cup_ndsp_pcm16_open(uint32_t channel,uint32_t rate,uint32_t channels,
    uint32_t max_frames,uint32_t *token)
{
    assert(channel==3 && rate==FIXTURE_RATE && channels==2 && max_frames==FIXTURE_FRAMES);
    assert(!opened);
    opened=*token=++next_token;
    submitted=queued=0;
    return CUP_NDSP_PCM16_OK;
}
CupNdspPcm16Result cup_ndsp_pcm16_submit(uint32_t token,const void *pcm,uint32_t bytes,uint32_t frames)
{
    assert(token==opened && token && bytes==sizeof scratch && frames==FIXTURE_FRAMES);
    assert(submitted<FIXTURE_BLOCKS &&
           cup_sha256_matches(pcm,bytes,blocks[1+submitted].digest));
    if (reject_submit) return CUP_NDSP_PCM16_BACKEND_ERROR;
    if (queued==2) return CUP_NDSP_PCM16_BUSY;
    ++submitted;
    ++queued;
    return CUP_NDSP_PCM16_OK;
}
CupNdspPcm16Result cup_ndsp_pcm16_close(uint32_t token)
{
    assert(token==opened && opened);
    if (queued) return CUP_NDSP_PCM16_BUSY;
    opened=0;
    return CUP_NDSP_PCM16_OK;
}

static int open_bank(CupStagePcmFile *s,const char *path,const CupStagePcmDiskCatalog *c,uint32_t bytes)
{
    return cup_stage_pcm_file_open(s,cup_rt_generation(),path,c,0,3,scratch,bytes);
}
int main(int argc,char **argv)
{
    assert(argc==3);
    assert(cup_rt_bind_arena(arena,sizeof arena));
    CupStagePcmFile s={0};
    assert(open_bank(&s,argv[1],&catalog,sizeof scratch-1)==CUP_NDSP_PCM16_INVALID);
    CupStagePcmDiskBlock invalid_blocks[FIXTURE_BLOCKS+1];
    memcpy(invalid_blocks,blocks,sizeof invalid_blocks);
    invalid_blocks[2].offset++;
    CupStagePcmDiskCatalog invalid_catalog=catalog;
    invalid_catalog.blocks=invalid_blocks;
    assert(open_bank(&s,argv[1],&invalid_catalog,sizeof scratch)==CUP_NDSP_PCM16_INVALID);
    assert(open_bank(&s,argv[1],&catalog,sizeof scratch)==CUP_NDSP_PCM16_OK);
    assert(ftell(s.file)==(long)blocks[1].offset);
    assert(cup_stage_pcm_file_pump(&s)==CUP_NDSP_PCM16_OK);
    assert(cup_stage_pcm_file_pump(&s)==CUP_NDSP_PCM16_OK);
    assert(cup_stage_pcm_file_pump(&s)==CUP_NDSP_PCM16_BUSY && s.staged);
    long pos=ftell(s.file);
    assert(pos==(long)(blocks[3].offset+blocks[3].bytes));
    for (unsigned i=0;i<100;++i)
        assert(cup_stage_pcm_file_pump(&s)==CUP_NDSP_PCM16_BUSY && ftell(s.file)==pos);
    assert(cup_stage_pcm_file_close(&s)==CUP_NDSP_PCM16_BUSY);
    while (submitted<FIXTURE_BLOCKS) {
        --queued;
        assert(cup_stage_pcm_file_pump(&s)==CUP_NDSP_PCM16_OK);
    }
    assert(cup_stage_pcm_file_pump(&s)==CUP_STAGE_PCM_EOF);
    assert(ftell(s.file)==(long)catalog.bank_bytes);
    assert(cup_stage_pcm_file_close(&s)==CUP_NDSP_PCM16_BUSY);
    queued=0;
    assert(cup_stage_pcm_file_close(&s)==CUP_NDSP_PCM16_OK && !s.owner && !s.failed);
    assert(open_bank(&s,argv[2],&catalog,sizeof scratch)==CUP_NDSP_PCM16_OK);
    assert(cup_stage_pcm_file_pump(&s)==CUP_NDSP_PCM16_BACKEND_ERROR && s.failed && !submitted);
    pos=ftell(s.file);
    for (unsigned i=0;i<10;++i)
        assert(cup_stage_pcm_file_pump(&s)==CUP_NDSP_PCM16_BACKEND_ERROR && ftell(s.file)==pos);
    assert(cup_stage_pcm_file_close(&s)==CUP_NDSP_PCM16_OK);
    assert(open_bank(&s,argv[1],&catalog,sizeof scratch)==CUP_NDSP_PCM16_OK);
    reject_submit=1;
    assert(cup_stage_pcm_file_pump(&s)==CUP_NDSP_PCM16_BACKEND_ERROR && s.failed && !submitted);
    reject_submit=0;
    assert(cup_stage_pcm_file_pump(&s)==CUP_NDSP_PCM16_BACKEND_ERROR && !submitted);
    assert(cup_stage_pcm_file_close(&s)==CUP_NDSP_PCM16_OK);
    assert(open_bank(&s,argv[1],&catalog,sizeof scratch)==CUP_NDSP_PCM16_OK);
    assert(cup_stage_pcm_file_pump(&s)==CUP_NDSP_PCM16_OK);
    assert(cup_rt_bind_arena(next_arena,sizeof next_arena));
    assert(cup_stage_pcm_file_pump(&s)==CUP_NDSP_PCM16_INVALID);
    assert(cup_stage_pcm_file_close(&s)==CUP_NDSP_PCM16_BUSY);
    queued=0;
    assert(cup_stage_pcm_file_close(&s)==CUP_NDSP_PCM16_OK);
    puts("PCM_STREAM_HOST_PASS blocks=60 busy_retries=100 hash_error=terminal generation_retirement=pass");
    return 0;
}
