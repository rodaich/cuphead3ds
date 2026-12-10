#ifndef CUPHEAD_UNITY_AUDIO_CURVES_H
#define CUPHEAD_UNITY_AUDIO_CURVES_H

#include <stdint.h>

#define CUP_NATIVE_AUDIO_CURVE_PACKET UINT32_C(0x02b0000e)
#define CUP_AUDIO_CURVE_KIND_COUNT 4u
#define CUP_AUDIO_CURVE_MAX_KEYS 128u

/* The private verified loader supplies all four authored vectors in stock
 * Unity 2017 AudioSource order. One curve = key_count, pre/post infinity,
 * rotation order, then four binary32 lanes for each key. No sampling. The
 * opaque arena packet does not change the component payload ABI. */
int cup_u_materialize_audio_curve_packet(unsigned char *audio_source,
    const uint32_t *words, uint32_t word_count, unsigned char **packet);

/* Reads an exact word by ordinal. Packet must still belong to the stated
 * registered AudioSource. Invalid reads do not modify the output. */
int cup_u_read_audio_curve_packet_word(const unsigned char *audio_source,
    const unsigned char *packet, uint32_t ordinal, uint32_t *out);

#endif
