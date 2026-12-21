#ifndef CUPHEAD_TITLE_AUDIO_COMPLETION_H
#define CUPHEAD_TITLE_AUDIO_COMPLETION_H

#include <stdint.h>

/* Exact service edges of the closed original AssetLoader<AudioClip>
 * completion. The engine owns Dictionary/Delegate/List storage and
 * execution. Enumeration cursors are never reused across calls. */
typedef struct {
    void *context;
    /* Confirm exact live request/handle from the authenticated clip bank. */
    int (*admit)(void *,unsigned char *,unsigned char *,unsigned char *,unsigned char *);
    int (*cache)(void *,unsigned char *,unsigned char *,unsigned char *,unsigned char *);
    int (*operation)(void *,unsigned char *,unsigned char *,unsigned char **);
    int (*start_handlers)(void *,unsigned char *,uint32_t cursor[4]);
    int (*next)(void *,uint32_t cursor[4],uint32_t *);
    int (*current)(void *,const uint32_t cursor[4],unsigned char **);
    int (*invoke)(void *,unsigned char *,unsigned char *);
    int (*dispose)(void *,uint32_t cursor[4]);
    /* Return normal completion of the call, not its discarded CLR bool. */
    int (*remove)(void *,unsigned char *,unsigned char *);
} CupTitleAudioCompletion;

/* Closed success-only AudioClip completion. Enter only when the actual
 * asynchronous request has yielded its final verified Unity AudioClip.
 * Failure inside the protected foreach always runs the disposal edge;
 * failures are terminal at the caller, never reported as normal return. */
int cup_aot_title_audio_complete(const CupTitleAudioCompletion *,unsigned char *loader,
    unsigned char *key,unsigned char *option,unsigned char *clip);

#endif
