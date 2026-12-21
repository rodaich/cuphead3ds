#ifndef CUPHEAD_TITLE_MUSIC_PRELOAD_H
#define CUPHEAD_TITLE_MUSIC_PRELOAD_H
#include "cuphead_title_audio_sd_queue.h"

typedef struct {
    void *context;
    /* Read the actual Awake-published App.GetExisting closed MusicLoader. */
    int (*current_loader)(void *,unsigned char **);
    int (*dlc_enabled)(void *,uint32_t *);
    /* Allocate a real native Unity Coroutine identity for this receiver.
     * This service does not advance it; the bridge's begin does that. */
    int (*create_coroutine)(void *,unsigned char *,unsigned char **);
} CupTitleMusicPreloadEngine;

typedef struct {
    CupTitleAudioSdJob job;
    CupTitleAudioIterator iterator;
    unsigned char *handle;
    uint8_t done;
} CupTitleMusicPreloadEntry;

typedef struct CupTitleMusicPreload {
    const struct CupTitleMusicPreload *owner;
    CupTitleAudioSdQueue *queue;
    CupTitleMusicPreloadEngine engine;
    CupTitleMusicPreloadEntry entries[CUP_TITLE_AUDIO_CLIP_LIMIT];
    uint32_t generation,frame;
    uint8_t busy,failed;
} CupTitleMusicPreload;

int cup_title_music_preload_bind(CupTitleMusicPreload *,CupTitleAudioSdQueue *,const CupTitleMusicPreloadEngine *);
/* Bind these at the actual parent LoadAsset and await sites. Return ready
 * separately from status; a nonowned object is not completed here. */
int cup_title_music_preload_start(CupTitleMusicPreload *,uint32_t frame,const unsigned char *key,
    unsigned char *option,unsigned char **out);
int cup_title_music_preload_await(const CupTitleMusicPreload *,uint32_t frame,const unsigned char *handle,
    uint32_t *ready);
/* Provider calls once in the original startup coroutine phase, before the
 * parent polls the yielded handle. Work enqueued by resumed children after
 * the pump remains pending until the following scheduling phase. */
int cup_title_music_preload_tick(CupTitleMusicPreload *,uint32_t frame);

#endif
