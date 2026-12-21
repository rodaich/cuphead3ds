#ifndef CUPHEAD_TITLE_AUDIO_FINISH_H
#define CUPHEAD_TITLE_AUDIO_FINISH_H

#include "cuphead_title_audio_clip_bank.h"
#include "cuphead_title_audio_cache.h"
#include "cuphead_title_audio_operations.h"

/* Dispatch from the original coroutine completion edge only, after a
 * successful typed asset request. This does not poll or advance coroutines.
 * A refusal is terminal for this invocation; do not retry a partial cache /
 * delegate mutation. The caller keeps the arena and all owners mounted
 * through the entire call, including the callback. */
int cup_title_audio_finish(CupTitleAudioClipBank *,CupTitleAudioCache *,CupTitleAudioOperations *,
    unsigned char *key,unsigned char *option,unsigned char *coroutine,unsigned char *clip,
    int (*invoke)(void *,unsigned char *,unsigned char *),void *context);

#endif
