#include "cuphead_unity_audio_source_state.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"

typedef struct { uint32_t ready_flags, words[8]; } AudioSourceScalarStorage;
_Static_assert(sizeof(AudioSourceScalarStorage)==36u,"AudioSource scalar wrapper width");

enum { FLAGS_MASK=(1u<<9)-1u, AUTHORED=1u<<9 };

uint32_t cup_u_audio_source_scalar_payload_bytes(void) { return sizeof(AudioSourceScalarStorage); }

static int verified(const unsigned char *p)
{
    return cup_rt_matches_payload(p,CUP_NATIVE_AUDIO_SOURCE,sizeof(AudioSourceScalarStorage)) &&
           cup_u_is_registered_component(p,CUP_NATIVE_AUDIO_SOURCE);
}

static uint32_t read_word(const unsigned char *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}

static void write_word(unsigned char *p,uint32_t v)
{
    for (unsigned i=0;i<4;i++) p[i]=(unsigned char)(v>>(i*8));
}

static int canonical(const CupAudioSourceAuthoredScalars *p)
{
    const uint32_t floats[]={p->volume,p->pitch,p->doppler,p->min_distance,p->max_distance,p->pan_2d};
    if (p->flags&~FLAGS_MASK) return 0;
    for (unsigned i=0;i<sizeof(floats)/sizeof(floats[0]);i++)
        if ((floats[i]&0x7f800000u)==0x7f800000u) return 0;
    return 1;
}

int cup_u_publish_audio_source_scalars(unsigned char *p,const CupAudioSourceAuthoredScalars *s)
{
    if (!s || !verified(p) || !canonical(s)) return 0;
    const uint32_t v[]={s->priority,s->rolloff,s->volume,s->pitch,s->doppler,s->min_distance,s->max_distance,s->pan_2d};
    for (unsigned i=0;i<8;i++) write_word(p+4u*(i+1u),v[i]);
    write_word(p,AUTHORED|s->flags);
    return 1;
}

int cup_u_read_audio_source_scalars(const unsigned char *p,CupAudioSourceAuthoredScalars *s)
{
    if (!s || !verified(p)) return 0;
    const uint32_t flags=read_word(p);
    if (!(flags&AUTHORED) || (flags&~(AUTHORED|FLAGS_MASK))) return 0;
    const CupAudioSourceAuthoredScalars got={flags&FLAGS_MASK,read_word(p+4),read_word(p+8),
        read_word(p+12),read_word(p+16),read_word(p+20),read_word(p+24),read_word(p+28),read_word(p+32)};
    if (!canonical(&got)) return 0;
    s->flags=got.flags; s->priority=got.priority; s->rolloff=got.rolloff; s->volume=got.volume; s->pitch=got.pitch;
    s->doppler=got.doppler; s->min_distance=got.min_distance; s->max_distance=got.max_distance; s->pan_2d=got.pan_2d;
    return 1;
}
