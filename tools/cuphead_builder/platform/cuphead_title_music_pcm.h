#ifndef CUPHEAD_TITLE_MUSIC_PCM_H
#define CUPHEAD_TITLE_MUSIC_PCM_H
#include "cuphead_title_bundle_file.h"
#include "cuphead_stage_pcm_file_3ds.h"

typedef struct {
    const char *basename;
    const CupStagePcmDiskCatalog *disk;
} CupTitleMusicPcmTrack;
typedef struct {
    const CupTitleBundleCatalog *sources;
    const CupTitleMusicPcmTrack *tracks;
    uint32_t count;
} CupTitleMusicPcmCatalog;
extern const CupTitleMusicPcmCatalog cup_original_title_music_pcm;

/* Join an authenticated, still-open AudioClip bundle/object to the exact
 * privately prepared track. The caller supplies both genuine proofs from
 * the bundle reader. Does not publish an AudioClip or begin playback.
 * The basename is relative to the private PCM directory; bytes still
 * have to pass the separate disk catalog's per-block digest checks. */
const CupTitleMusicPcmTrack *cup_title_music_pcm_select(const CupTitleMusicPcmCatalog *,
    const CupTitleBundleCatalog *,uint32_t ordinal,const CupTitleBundleFile *,const CupTitleCabObject *);
#endif
