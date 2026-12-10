#include "cuphead_ndsp_pcm16_3ds.h"
#include "cuphead_object_arena.h"
#include <3ds/types.h>
#include <3ds/allocator/linear.h>
#include <3ds/ndsp/ndsp.h>
#include <3ds/ndsp/channel.h>
#include <3ds/services/dsp.h>

/* A transport-contract test double, not a DSP implementation. Builds
 * against the real public declarations when CUPHEAD_LIBCTRU_INCLUDE is set. */
static _Alignas(8) unsigned char scene[512], next_scene[512];
static _Alignas(128) unsigned char linear[512];
static ndspWaveBuf *queued[8];
static const void *last_flush;
static u32 flush_bytes, init_count, exit_count, alloc_size, free_count;
static u32 add_count, clear_count, flush_count, failure, owns_service;
static int expected_channel, expect_init_fail, expect_alloc_fail, expect_flush_fail;
static u16 format;
static float rate;
static ndspInterpType interp;

#define CHECK(cond) do { if (!(cond)) return __LINE__; } while (0)

Result ndspInit(void)
{
    ++init_count;
    if (expect_init_fail)
        return -1;
    failure |= owns_service!=0u;
    owns_service=1u;
    return 0;
}
void ndspExit(void)
{
    failure |= owns_service!=1u;
    owns_service=0;
    ++exit_count;
}
void *linearAlloc(size_t size)
{
    alloc_size=(u32)size;
    failure |= owns_service!=1u || size>sizeof linear;
    return expect_alloc_fail ? 0 : linear;
}
void linearFree(void *mem)
{
    failure |= mem!=linear || owns_service!=0u;
    ++free_count;
}
void ndspChnReset(int id)
{
    failure |= id!=expected_channel || owns_service!=1u;
}
void ndspChnSetFormat(int id,u16 new_format)
{
    failure |= id!=expected_channel;
    format=new_format;
}
void ndspChnSetRate(int id,float new_rate)
{
    failure |= id!=expected_channel;
    rate=new_rate;
}
void ndspChnSetInterp(int id,ndspInterpType new_interp)
{
    failure |= id!=expected_channel;
    interp=new_interp;
}
Result DSP_FlushDataCache(const void *mem,u32 size)
{
    failure |= (mem!=linear && mem!=linear+128) || !size;
    last_flush=mem;
    flush_bytes=size;
    ++flush_count;
    return expect_flush_fail ? -1 : 0;
}
void ndspChnWaveBufAdd(int id,ndspWaveBuf *w)
{
    failure |= id!=expected_channel || w->data_vaddr!=last_flush || w->looping ||
        w->adpcm_data!=0 || (w->status!=NDSP_WBUF_FREE && w->status!=NDSP_WBUF_DONE) ||
        flush_bytes!=w->nsamples*(format==NDSP_FORMAT_STEREO_PCM16 ? 4u : 2u);
    if (add_count < sizeof queued/sizeof queued[0])
        queued[add_count++]=w;
    else
        failure=1;
    w->status=NDSP_WBUF_QUEUED;
}
void ndspChnWaveBufClear(int id)
{
    failure |= id!=expected_channel || owns_service!=1u;
    for (u32 n=0; n<add_count; ++n)
        failure |= queued[n]->status==NDSP_WBUF_QUEUED || queued[n]->status==NDSP_WBUF_PLAYING;
    ++clear_count;
}

int main(void)
{
    uint32_t token=0x1357u, next=0x2468u;
    unsigned char sample[]={0x12,0x80,0x34,0x7f,0xbc,0x9a,0xfe,0xdc};
    CHECK(cup_ndsp_pcm16_open(5,22050,2,8,&token)==CUP_NDSP_PCM16_INVALID && token==0x1357u);
    CHECK(cup_rt_bind_arena(scene,sizeof scene));
    CHECK(cup_ndsp_pcm16_open(24,22050,2,8,&token)==CUP_NDSP_PCM16_INVALID);
    CHECK(cup_ndsp_pcm16_open(5,7999,2,8,&token)==CUP_NDSP_PCM16_INVALID);
    CHECK(cup_ndsp_pcm16_open(5,22050,3,8,&token)==CUP_NDSP_PCM16_INVALID);
    CHECK(cup_ndsp_pcm16_open(5,22050,2,4097,&token)==CUP_NDSP_PCM16_INVALID && init_count==0);
    expected_channel=5;
    expect_init_fail=1;
    CHECK(cup_ndsp_pcm16_open(5,22050,2,8,&token)==CUP_NDSP_PCM16_BACKEND_ERROR &&
          token==0x1357u && init_count==1 && exit_count==0);
    expect_init_fail=0;
    expect_alloc_fail=1;
    CHECK(cup_ndsp_pcm16_open(5,22050,2,8,&token)==CUP_NDSP_PCM16_BACKEND_ERROR &&
          token==0x1357u && init_count==2 && exit_count==1 && free_count==0);
    expect_alloc_fail=0;
    CHECK(cup_ndsp_pcm16_open(5,22050,2,8,&token)==CUP_NDSP_PCM16_OK &&
          token!=0x1357u && token && alloc_size==256 &&
          format==NDSP_FORMAT_STEREO_PCM16 && rate==22050.0f && interp==NDSP_INTERP_LINEAR);
    CHECK(cup_ndsp_pcm16_open(5,48000,1,8,&next)==CUP_NDSP_PCM16_INVALID && next==0x2468u);
    CHECK(cup_ndsp_pcm16_submit(token,sample,4,2)==CUP_NDSP_PCM16_INVALID && !flush_count);
    CHECK(cup_ndsp_pcm16_submit(token,sample,0,0)==CUP_NDSP_PCM16_INVALID && !flush_count);
    expect_flush_fail=1;
    CHECK(cup_ndsp_pcm16_submit(token,sample,8,2)==CUP_NDSP_PCM16_BACKEND_ERROR && !add_count);
    expect_flush_fail=0;
    CHECK(cup_ndsp_pcm16_submit(token,sample,8,2)==CUP_NDSP_PCM16_OK &&
          add_count==1 && queued[0]->nsamples==2u && flush_bytes==8);
    sample[0]=0x55;
    CHECK(linear[0]==0x12 && linear[1]==0x80 && linear[7]==0xdc);
    CHECK(cup_ndsp_pcm16_submit(token,sample,4,1)==CUP_NDSP_PCM16_OK &&
          add_count==2 && queued[0]!=queued[1] && linear[128]==0x55);
    CHECK(cup_ndsp_pcm16_submit(token,sample+4,4,1)==CUP_NDSP_PCM16_BUSY &&
          add_count==2 && flush_count==3 && linear[0]==0x12);
    CHECK(cup_ndsp_pcm16_close(token)==CUP_NDSP_PCM16_BUSY && !clear_count && !free_count);
    queued[0]->status=NDSP_WBUF_PLAYING;
    CHECK(cup_ndsp_pcm16_submit(token,sample+4,4,1)==CUP_NDSP_PCM16_BUSY);
    queued[0]->status=NDSP_WBUF_DONE;
    CHECK(cup_ndsp_pcm16_submit(token,sample+4,4,1)==CUP_NDSP_PCM16_OK &&
          add_count==3 && queued[2]==queued[0] && linear[0]==0xbc);
    CHECK(cup_rt_bind_arena(next_scene,sizeof next_scene));
    CHECK(cup_ndsp_pcm16_submit(token,sample,4,1)==CUP_NDSP_PCM16_INVALID && add_count==3);
    CHECK(cup_ndsp_pcm16_close(token)==CUP_NDSP_PCM16_BUSY && !clear_count && !free_count);
    queued[0]->status=NDSP_WBUF_DONE;
    queued[1]->status=NDSP_WBUF_DONE;
    CHECK(cup_ndsp_pcm16_close(token)==CUP_NDSP_PCM16_OK && clear_count==1 && free_count==1 && exit_count==2);
    CHECK(cup_ndsp_pcm16_close(token)==CUP_NDSP_PCM16_INVALID);
    add_count=0;
    expected_channel=3;
    CHECK(cup_ndsp_pcm16_open(3,48000,1,8,&next)==CUP_NDSP_PCM16_OK &&
          next!=token && format==NDSP_FORMAT_MONO_PCM16 && rate==48000.0f);
    CHECK(cup_ndsp_pcm16_submit(token,sample,8,4)==CUP_NDSP_PCM16_INVALID);
    CHECK(cup_ndsp_pcm16_submit(next,sample,8,4)==CUP_NDSP_PCM16_OK &&
          add_count==1 && queued[0]->nsamples==4 && flush_bytes==8);
    queued[0]->status=NDSP_WBUF_DONE;
    CHECK(cup_ndsp_pcm16_close(next)==CUP_NDSP_PCM16_OK && clear_count==2 && free_count==2 && exit_count==3);
    CHECK(!failure);
    return 0;
}
