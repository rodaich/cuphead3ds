#include "cuphead_ndsp_pcm16_3ds.h"
#include "cuphead_object_arena.h"
#include <3ds/types.h>
#include <3ds/result.h>
#include <3ds/allocator/linear.h>
#include <3ds/ndsp/ndsp.h>
#include <3ds/ndsp/channel.h>
#include <3ds/services/dsp.h>

enum { SLOT_COUNT=2, LINEAR_ALIGNMENT=0x80, CHANNEL_COUNT=24 };
static struct {
    ndspWaveBuf wave[SLOT_COUNT];
    unsigned char *linear;
    uint32_t token, generation, channel, channels, max_frames, stride;
} sink;
static uint32_t last_token;

static unsigned status(const ndspWaveBuf *wave)
{
    /* ndspiReadChnState publishes DONE only after it detaches completed
     * buffers, with an ARM ordering barrier. Consume the SDK status here;
     * never infer completion from an exhausted scene or ndspChnIsPlaying. */
    return __atomic_load_n(&wave->status,__ATOMIC_ACQUIRE);
}

static int idle(unsigned state)
{
    return state==NDSP_WBUF_FREE || state==NDSP_WBUF_DONE;
}

CupNdspPcm16Result cup_ndsp_pcm16_open(uint32_t channel,uint32_t rate_hz,
    uint32_t channels,uint32_t max_frames,uint32_t *token)
{
    const uint32_t generation=cup_rt_generation();
    if (!token || sink.token || !generation || last_token==UINT32_MAX ||
        channel>=CHANNEL_COUNT || rate_hz<8000u || rate_hz>48000u ||
        (channels!=1u && channels!=2u) || !max_frames ||
        max_frames>CUP_NDSP_PCM16_MAX_SLOT_FRAMES)
        return CUP_NDSP_PCM16_INVALID;
    const uint32_t bytes=max_frames*channels*2u;
    const uint32_t stride=(bytes+LINEAR_ALIGNMENT-1u)&~(uint32_t)(LINEAR_ALIGNMENT-1u);
    if (R_FAILED(ndspInit()))
        return CUP_NDSP_PCM16_BACKEND_ERROR;
    unsigned char *linear=linearAlloc(stride*SLOT_COUNT);
    if (!linear || ((uintptr_t)linear&(LINEAR_ALIGNMENT-1u))) {
        if (linear)
            linearFree(linear);
        ndspExit();
        return CUP_NDSP_PCM16_BACKEND_ERROR;
    }
    sink.linear=linear;
    sink.generation=generation;
    sink.channel=channel;
    sink.channels=channels;
    sink.max_frames=max_frames;
    sink.stride=stride;
    ndspChnReset((int)channel); /* Exclusive, previously unowned/drained channel. */
    ndspChnSetFormat((int)channel,channels==1u ? NDSP_FORMAT_MONO_PCM16 : NDSP_FORMAT_STEREO_PCM16);
    ndspChnSetRate((int)channel,(float)rate_hz);
    ndspChnSetInterp((int)channel,NDSP_INTERP_LINEAR);
    for (uint32_t i=0; i<SLOT_COUNT; ++i) {
        sink.wave[i]=(ndspWaveBuf){0};
        sink.wave[i].data_vaddr=linear+stride*i;
    }
    *token=sink.token=++last_token;
    return CUP_NDSP_PCM16_OK;
}

CupNdspPcm16Result cup_ndsp_pcm16_submit(uint32_t token,const void *pcm,uint32_t bytes,uint32_t frames)
{
    if (!token || token!=sink.token || sink.generation!=cup_rt_generation() ||
        !pcm || !frames || frames>sink.max_frames || bytes!=frames*sink.channels*2u)
        return CUP_NDSP_PCM16_INVALID;
    uint32_t i=0;
    for (; i<SLOT_COUNT; ++i) {
        const unsigned s=status(&sink.wave[i]);
        if (idle(s))
            break;
        if (s!=NDSP_WBUF_QUEUED && s!=NDSP_WBUF_PLAYING)
            return CUP_NDSP_PCM16_BACKEND_ERROR;
    }
    if (i==SLOT_COUNT)
        return CUP_NDSP_PCM16_BUSY;
    const unsigned char *source=pcm;
    unsigned char *dest=sink.linear+sink.stride*i;
    for (uint32_t n=0; n<bytes; ++n)
        dest[n]=source[n];
    if (R_FAILED(DSP_FlushDataCache(dest,bytes)))
        return CUP_NDSP_PCM16_BACKEND_ERROR;
    /* Official libctru streaming example: nsamples is stereo PCM frames,
     * not total interleaved halfwords; cache flush covers all channel bytes.
     * next/sequence_id/status remain exclusively SDK-owned on reuse. */
    sink.wave[i].nsamples=frames;
    ndspChnWaveBufAdd((int)sink.channel,&sink.wave[i]);
    return CUP_NDSP_PCM16_OK;
}

CupNdspPcm16Result cup_ndsp_pcm16_close(uint32_t token)
{
    if (!token || token!=sink.token)
        return CUP_NDSP_PCM16_INVALID;
    for (uint32_t i=0; i<SLOT_COUNT; ++i) {
        const unsigned s=status(&sink.wave[i]);
        if (s==NDSP_WBUF_QUEUED || s==NDSP_WBUF_PLAYING)
            return CUP_NDSP_PCM16_BUSY;
        if (!idle(s))
            return CUP_NDSP_PCM16_BACKEND_ERROR;
    }
    /* Only after natural completion. WaveBufClear takes the SDK channel
     * lock: fence its worker before freeing storage or rewriting a next link
     * on the next open. Clear itself is NOT hardware completion evidence. */
    ndspChnWaveBufClear((int)sink.channel);
    ndspExit();
    linearFree(sink.linear);
    sink.linear=0;
    sink.token=0;
    return CUP_NDSP_PCM16_OK;
}
