#ifndef CUPHEAD_TITLE_AUDIO_ITERATOR_H
#define CUPHEAD_TITLE_AUDIO_ITERATOR_H
#include <stdint.h>

/* Engine edges for the original closed loadAsset<AudioClip> coroutine.
 * Scheduler handles identify distinct, real requests in the mounted world;
 * ready only means the exact yielded child coroutine or request completed. */
typedef struct {
    void *context;
    int (*read_counter)(void *,uint32_t *);
    int (*write_counter)(void *,uint32_t);
    int (*find_bundle)(void *,const unsigned char *key,uint32_t *found,uint32_t *bundle);
    int (*start_bundle)(void *,const unsigned char *key,uint32_t *child);
    int (*poll)(void *,uint32_t kind,uint32_t handle,uint32_t *ready);
    int (*read_bundle)(void *,const unsigned char *key,uint32_t child,uint32_t *bundle);
    int (*start_clip)(void *,const unsigned char *key,uint32_t bundle,uint32_t *request);
    int (*read_clip)(void *,uint32_t request,unsigned char **clip);
    /* Use the original completion closure (cup_title_audio_finish) through
     * the provider; this callback cannot synthesize successful null clips. */
    int (*finish)(void *,unsigned char *key,unsigned char *option,unsigned char *coroutine,unsigned char *clip);
    int (*unload_immediately)(void *,uint32_t *enabled);
} CupTitleAudioIteratorOps;

enum { CUP_TITLE_AWAIT_BUNDLE=1, CUP_TITLE_AWAIT_CLIP=2 };
enum { CUP_TITLE_AUDIO_FAILED=-1, CUP_TITLE_AUDIO_WAIT=0, CUP_TITLE_AUDIO_DONE=1,
       CUP_TITLE_AUDIO_REJECT=-2 };

typedef struct CupTitleAudioIterator {
    const struct CupTitleAudioIterator *owner;
    CupTitleAudioIteratorOps ops;
    unsigned char *key,*option,*coroutine;
    uint32_t generation,frame,yielded,coroutine_type;
    uint8_t state,busy,location;
} CupTitleAudioIterator;

/* Admit one originally scheduled closed iterator in fresh storage.
 * Its provider owns request cleanup even after terminal failure. The
 * original successful decrement is not a finally or rollback. */
int cup_aot_title_audio_iterator_bind(CupTitleAudioIterator *,const CupTitleAudioIteratorOps *,
    unsigned char *key,unsigned char *option,unsigned char *coroutine,uint32_t coroutine_type,uint32_t verified_location);
int cup_aot_title_audio_iterator_step(CupTitleAudioIterator *,uint32_t frame);

#endif
