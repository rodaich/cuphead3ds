#ifndef CUPHEAD_TITLE_AUDIO_SD_QUEUE_H
#define CUPHEAD_TITLE_AUDIO_SD_QUEUE_H
#include "cuphead_title_audio_finish.h"
#include "cuphead_title_audio_iterator.h"

typedef struct {
    void *context;
    int (*read_counter)(void *,uint32_t *);
    int (*write_counter)(void *,uint32_t);
    /* True only for the genuine Unity LoadFromFileAsync path. A DLC
     * platform-specific wait instruction is not substituted here. */
    int (*uses_file_path)(void *,uint32_t location,uint32_t *uses_file);
    int (*unload_immediately)(void *,uint32_t *);
    int (*invoke)(void *,unsigned char *handler,unsigned char *clip);
} CupTitleAudioSdEngine;

typedef struct {
    uint32_t bundle,job;
    unsigned char *clip;
    uint8_t kind,state;
} CupTitleAudioSdRoute;

typedef struct CupTitleAudioSdQueue {
    const struct CupTitleAudioSdQueue *owner;
    CupTitleAudioClipBank *bank;
    CupTitleAudioCache *cache;
    CupTitleAudioOperations *pending;
    const char *directory;
    const CupTitleMusicWorkspaces *work;
    CupTitleAudioSdEngine engine;
    CupTitleAudioSdRoute routes[CUP_TITLE_AUDIO_CLIP_LIMIT];
    uint32_t generation,frame,serial;
    uint8_t busy;
} CupTitleAudioSdQueue;

typedef struct CupTitleAudioSdJob {
    const struct CupTitleAudioSdJob *owner;
    CupTitleAudioSdQueue *queue;
    CupTitleBundleRequest request;
    unsigned char *key,*option,*coroutine;
} CupTitleAudioSdJob;

/* All owners and exclusive I/O scratch stay mounted for the arena generation.
 * Work submitted from MoveNext consumes no SD I/O until the provider pumps
 * the queue in a later scheduling phase. One pending job per frame; an
 * individual file operation is synchronous, not a bounded latency promise. */
int cup_title_audio_sd_queue_bind(CupTitleAudioSdQueue *,CupTitleAudioClipBank *,
    CupTitleAudioCache *,CupTitleAudioOperations *,const char *,const CupTitleMusicWorkspaces *,
    const CupTitleAudioSdEngine *);
/* Call after original launch has attached the real pending Coroutine.
 * Storage for both structures must survive throughout original scheduling. */
int cup_title_audio_sd_iterator_bind(CupTitleAudioSdJob *,CupTitleAudioSdQueue *,
    CupTitleAudioIterator *,unsigned char *key,unsigned char *option,unsigned char *coroutine);
/* Synchronous first MoveNext inside StartCoroutine, before the caller
 * can publish the Coroutine in the original pending operation. */
int cup_title_audio_sd_iterator_begin(CupTitleAudioSdJob *,CupTitleAudioSdQueue *,
    CupTitleAudioIterator *,unsigned char *key,unsigned char *option,unsigned char *coroutine,uint32_t frame);
int cup_title_audio_sd_queue_pump(CupTitleAudioSdQueue *,uint32_t frame);

#endif
