#ifndef CUPHEAD_TITLE_AUDIO_OPERATIONS_H
#define CUPHEAD_TITLE_AUDIO_OPERATIONS_H
#include "cuphead_title_preload_names.h"

#define CUP_MUSIC_OPERATIONS_MAP UINT32_C(0x02ffffe3)
#define CUP_MUSIC_LOAD_OPERATION UINT32_C(0x02ffffe2)
#define CUP_MUSIC_HANDLERS_LIST UINT32_C(0x02ffffe1)
#define CUP_MUSIC_OPERATIONS_LIMIT 16u
#define CUP_MUSIC_HANDLERS_LIMIT 16u

typedef struct {
    unsigned char *operation,*list,*coroutine;
    unsigned char *handlers[CUP_MUSIC_HANDLERS_LIMIT];
    uint32_t count,version;
} CupTitleAudioOperation;

typedef struct CupTitleAudioOperations {
    const struct CupTitleAudioOperations *owner;
    const CupTitlePreloadNames *names;
    unsigned char *loader,*dictionary;
    uint32_t generation,count,coroutine_tag,handler_tag;
    CupTitleAudioOperation entries[CUP_MUSIC_OPERATIONS_LIMIT];
} CupTitleAudioOperations;

/* These are the scoped original title operation edges, not an async
 * scheduler or a replacement for a general managed dictionary. The live
 * engine supplies the registered Coroutine and Action<AudioClip> tags. */
int cup_aot_title_audio_operations_initialize(CupTitleAudioOperations *,unsigned char *,
    const CupTitlePreloadNames *,uint32_t coroutine_tag,uint32_t handler_tag);
int cup_aot_title_audio_operation_reserve(CupTitleAudioOperations *,unsigned char *key,unsigned char **);
int cup_aot_title_audio_operation_attach(CupTitleAudioOperations *,unsigned char *operation,unsigned char *coroutine);
int cup_aot_title_audio_operation_subscribe(CupTitleAudioOperations *,unsigned char *operation,unsigned char *handler);
int cup_aot_title_audio_operation_unattached(CupTitleAudioOperations *,unsigned char *operation);
int cup_aot_title_audio_operation_coroutine(CupTitleAudioOperations *,unsigned char *operation,unsigned char **);

/* Bind through the original completion service. Only these list operations
 * are emitted; actual managed delegate invocation is owned by the engine. */
int cup_aot_title_audio_operation_get(void *,unsigned char *,unsigned char *,unsigned char **);
int cup_aot_title_audio_operation_handlers(void *,unsigned char *,uint32_t cursor[4]);
int cup_aot_title_audio_operation_next(void *,uint32_t cursor[4],uint32_t *);
int cup_aot_title_audio_operation_current(void *,const uint32_t cursor[4],unsigned char **);
int cup_aot_title_audio_operation_dispose(void *,uint32_t cursor[4]);
int cup_aot_title_audio_operation_remove(void *,unsigned char *,unsigned char *);

#endif
