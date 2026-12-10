#ifndef CUPHEAD_UNITY_AUDIO_SOURCE_STATE_H
#define CUPHEAD_UNITY_AUDIO_SOURCE_STATE_H
#include <stdint.h>

#define CUP_NATIVE_AUDIO_SOURCE UINT32_C(0x02ffffef)

typedef struct {
    uint32_t flags;
    uint32_t priority,rolloff;
    uint32_t volume,pitch,doppler,min_distance,max_distance,pan_2d;
} CupAudioSourceAuthoredScalars;

/* Source scalar storage only; not an enrolled production AudioSource ABI.
 * Clip, mixer group, curves, playback and device audio are not provided. */
uint32_t cup_u_audio_source_scalar_payload_bytes(void);
int cup_u_publish_audio_source_scalars(unsigned char *,const CupAudioSourceAuthoredScalars *);
int cup_u_read_audio_source_scalars(const unsigned char *,CupAudioSourceAuthoredScalars *);
#endif
