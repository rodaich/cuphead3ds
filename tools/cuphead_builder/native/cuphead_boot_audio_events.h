#ifndef CUPHEAD_BOOT_AUDIO_EVENTS_H
#define CUPHEAD_BOOT_AUDIO_EVENTS_H
#include <stdint.h>

/* This closed adapter publishes startup registrations only; no invocation.
 * Each tag is derived from the exact original delegate definition. */
#define CUP_BOOT_AUDIO_ACTION_TAG UINT32_C(0x02f002b2)
#define CUP_BOOT_AUDIO_EVENT_SITES 27u
#define CUP_BOOT_AUDIO_EVENT_SLOTS 26u
typedef struct {
    uint32_t field,method,tag;
} CupBootAudioSite;
typedef struct {
    uint32_t generation,scene_count,registered;
    unsigned char *manager;
    const CupBootAudioSite *sites;
    unsigned char *slots[25];
    unsigned char *scene[2];
} CupBootAudioEvents;

/* Scope: first original manager; prior event state must independently have
 * been authenticated empty. Caller supplies exclusive zero-initialized
 * storage. Later managers and existing subscribers need a different path. */
int cup_boot_audio_register_first(CupBootAudioEvents *,uint32_t,unsigned char *,
    const CupBootAudioSite *,uint32_t music,uint32_t playlist);
int cup_boot_audio_read_registration(const CupBootAudioEvents *,uint32_t,uint32_t slot,
    uint32_t ordinal,uint32_t *method,unsigned char **target);
#endif
