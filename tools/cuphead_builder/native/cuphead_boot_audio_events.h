#ifndef CUPHEAD_BOOT_AUDIO_EVENTS_H
#define CUPHEAD_BOOT_AUDIO_EVENTS_H
#include <stdint.h>

/* Closed first-manager adapter. Tags are derived from original delegate
 * definitions; this is not a general multicast or audio runtime. */
#define CUP_BOOT_AUDIO_ACTION_TAG UINT32_C(0x02f002b2)
#define CUP_BOOT_AUDIO_EVENT_SITES 27u
#define CUP_BOOT_AUDIO_EVENT_SLOTS 26u
typedef struct {
    uint32_t field,method,tag;
} CupBootAudioSite;
typedef struct {
    uint32_t generation,scene_count,registered,dispatching;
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
/* Call only at original SceneLoader.out_cr's event tail, after its fader
 * and conditional volume reset. The two thunks must be genuine original
 * method implementations and return 1 only on normal managed return.
 * Callback faults retain the event, and never call subsequent subscribers.
 * Arbitrary event mutation/reentry is outside this first-manager scope. */
typedef int (*CupBootAudioAction)(void *context,unsigned char *manager);
int cup_boot_audio_finish_loader_event(CupBootAudioEvents *,uint32_t,
    CupBootAudioAction start_bgm,CupBootAudioAction start_playlist,void *context);
#endif
