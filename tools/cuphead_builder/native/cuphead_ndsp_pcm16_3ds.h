#ifndef CUPHEAD_NDSP_PCM16_3DS_H
#define CUPHEAD_NDSP_PCM16_3DS_H

#include <stdint.h>

#define CUP_NDSP_PCM16_MAX_SLOT_FRAMES 4096u

typedef enum {
    CUP_NDSP_PCM16_INVALID=0,
    CUP_NDSP_PCM16_OK=1,
    CUP_NDSP_PCM16_BUSY=2,
    CUP_NDSP_PCM16_BACKEND_ERROR=3
} CupNdspPcm16Result;

/* Single-threaded, single-stream adapter. The application must reserve this
 * channel (0..23) exclusively from open through drain/close, including from
 * existing/legacy players, NDSP callbacks and direct sdk calls. Open retains
 * its own NDSP service reference. Output policy and mixing are not owned here.
 * The token belongs to the current arena and session; zero is never valid. */
CupNdspPcm16Result cup_ndsp_pcm16_open(uint32_t channel,uint32_t rate_hz,
    uint32_t channels,uint32_t max_frames,uint32_t *token);

/* Queue one non-looping block of 16-bit little-endian interleaved PCM. The
 * caller may reuse its input after return. An exact byte count is required:
 * frames * channels * 2. Full queue returns BUSY without copying/submitting. */
CupNdspPcm16Result cup_ndsp_pcm16_submit(uint32_t token,
    const void *pcm,uint32_t bytes,uint32_t frames);

/* Nonblocking. A retired scene token may only drain/close, never submit more.
 * Returns BUSY while DSP still owns either block; does not cancel, clear,
 * reuse, or free a live block even if the scene arena has changed. */
CupNdspPcm16Result cup_ndsp_pcm16_close(uint32_t token);

#endif
