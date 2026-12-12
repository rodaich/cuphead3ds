#ifndef CUPHEAD_UNITY_AUDIO_SOURCE_STATE_H
#define CUPHEAD_UNITY_AUDIO_SOURCE_STATE_H
#include <stdint.h>

#define CUP_NATIVE_AUDIO_SOURCE UINT32_C(0x02ffffef)

typedef struct {
    uint32_t flags;
    uint32_t priority,rolloff;
    uint32_t volume,pitch,doppler,min_distance,max_distance,pan_2d;
} CupAudioSourceAuthoredScalars;

/* Native compatibility wrapper scalar storage. A freshly allocated
 * wrapper has no authored state; clip, mixer, curves and playback require
 * separate checked services and are never implied by enrollment. */
uint32_t cup_u_audio_source_scalar_payload_bytes(void);
int cup_u_publish_audio_source_scalars(unsigned char *,const CupAudioSourceAuthoredScalars *);
int cup_u_read_audio_source_scalars(const unsigned char *,CupAudioSourceAuthoredScalars *);
/* Runtime property of a fully bound scalar wrapper; not a playback claim. */
int cup_u_audio_source_set_ignore_listener_pause(unsigned char *,uint32_t);
int cup_u_audio_source_read_ignore_listener_pause(const unsigned char *,uint32_t *);
#endif
