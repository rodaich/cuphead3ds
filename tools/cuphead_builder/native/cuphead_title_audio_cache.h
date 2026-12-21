#ifndef CUPHEAD_TITLE_AUDIO_CACHE_H
#define CUPHEAD_TITLE_AUDIO_CACHE_H

#include "cuphead_title_preload_names.h"

#define CUP_TITLE_AUDIO_CACHE_TAG UINT32_C(0x02ffffe5)
#define CUP_TITLE_AUDIO_CONTAINER_TAG UINT32_C(0x02ffffe4)
#define CUP_TITLE_AUDIO_CACHE_LIMIT 16u

typedef struct CupTitleAudioCache {
    const struct CupTitleAudioCache *owner;
    const CupTitlePreloadNames *names;
    unsigned char *loader,*dictionary;
    unsigned char *containers[CUP_TITLE_AUDIO_CACHE_LIMIT];
    uint32_t generation,count;
} CupTitleAudioCache;

/* Called at the original exact dictionary initialization site, on the
 * live MusicLoader. Do not replace a non-null dictionary or open another
 * loader's map. Only the audited title-preload key domain is supported. */
int cup_aot_title_audio_cache_initialize(CupTitleAudioCache *,unsigned char *,const CupTitlePreloadNames *);
/* Original cacheAsset binding; duplicate keys fail instead of overwriting. */
int cup_aot_title_audio_cache_add(void *,unsigned char *loader,unsigned char *key,
                                  unsigned char *clip,unsigned char *option);
/* status and the CLR result are separate. A known clean miss returns
 * status=1, found=0, clip=NULL. An unsupported key is not a cache miss. */
int cup_aot_title_audio_cache_try_get(CupTitleAudioCache *,unsigned char *loader,unsigned char *key,
                                      uint32_t *found,unsigned char **clip);

#endif
