#include "cuphead_unity_audio_curves.h"
#include "cuphead_unity_audio_source_state.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

#define MAX_WORDS (CUP_AUDIO_CURVE_KIND_COUNT*(4u+4u*CUP_AUDIO_CURVE_MAX_KEYS))
#define HEADER_BYTES 12u

static uint32_t word(const unsigned char *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}

static void put(unsigned char *p,uint32_t w)
{
    for (unsigned i=0; i<4; ++i)
        p[i]=(unsigned char)(w>>(8u*i));
}

static int supported(const unsigned char *audio_source)
{
    return audio_source && (uintptr_t)audio_source<=UINT32_MAX &&
        cup_u_is_registered_component(audio_source,CUP_NATIVE_AUDIO_SOURCE) &&
        cup_rt_matches_payload(audio_source,CUP_NATIVE_AUDIO_SOURCE,cup_u_audio_source_scalar_payload_bytes());
}

static int shape(const uint32_t *words,uint32_t count)
{
    if (!words || count>MAX_WORDS)
        return 0;
    uint32_t idx=0;
    for (uint32_t kind=0; kind<CUP_AUDIO_CURVE_KIND_COUNT; ++kind) {
        if (count-idx<4u || words[idx]>CUP_AUDIO_CURVE_MAX_KEYS ||
            words[idx]>(count-idx-4u)/4u)
            return 0;
        uint32_t keys=words[idx];
        idx+=4u;
        for (uint32_t k=0; k<keys; ++k)
            for (uint32_t lane=0; lane<4; ++lane) {
                const uint32_t bits=words[idx++];
                if ((bits&0x7f800000u)==0x7f800000u &&
                    (lane<2u || (bits&0x007fffffu)!=0))
                    return 0;
            }
    }
    return idx==count;
}

int cup_u_materialize_audio_curve_packet(unsigned char *audio_source,
    const uint32_t *words,uint32_t word_count,unsigned char **packet)
{
    if (!packet || !supported(audio_source) || !shape(words,word_count))
        return 0;
    unsigned char *p=cup_rt_new(CUP_NATIVE_AUDIO_CURVE_PACKET,HEADER_BYTES+word_count*4u);
    if (!p || !cup_rt_store_ref(p,audio_source,CUP_NATIVE_AUDIO_SOURCE))
        return 0;
    put(p+4,cup_rt_generation());
    put(p+8,word_count);
    for (uint32_t i=0; i<word_count; ++i)
        put(p+HEADER_BYTES+4u*i,words[i]);
    *packet=p;
    return 1;
}

int cup_u_read_audio_curve_packet_word(const unsigned char *audio_source,
    const unsigned char *packet,uint32_t ordinal,uint32_t *out)
{
    uint32_t size;
    if (!out || !supported(audio_source) ||
        !cup_rt_read_payload_size(packet,CUP_NATIVE_AUDIO_CURVE_PACKET,&size) || size<HEADER_BYTES ||
        word(packet)!=(uint32_t)(uintptr_t)audio_source || word(packet+4)!=cup_rt_generation())
        return 0;
    const uint32_t count=word(packet+8);
    if (count>MAX_WORDS || size!=HEADER_BYTES+count*4u || ordinal>=count)
        return 0;
    *out=word(packet+HEADER_BYTES+4u*ordinal);
    return 1;
}
