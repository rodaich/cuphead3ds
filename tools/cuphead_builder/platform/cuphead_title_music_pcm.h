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

typedef struct {
    uint32_t name_bytes,source_offset,source_bytes;
    uint32_t load_type,channels,rate,bits_per_sample,length_binary32,subsound_index,compression_format;
    uint64_t resource_offset,resource_size;
    uint8_t tracker,ambisonic,preload,background,legacy3d;
} CupTitleAudioClipFields;

/* Read Unity 2017.4 class-83 scalar metadata within the authenticated
 * object borrow. The name bytes start at object-relative offset 4; source
 * bytes start at source_offset. Do not retain the reader beyond the visit.
 * No audio decode, resampling, allocation, or managed state is implied. */
int cup_title_music_read_clip_fields(const CupTitleCabObject *,CupTitleBundleReadObject,void *,
    CupTitleAudioClipFields *);

/* Join an authenticated, still-open AudioClip bundle/object to the exact
 * privately prepared track. The caller supplies both genuine proofs from
 * the bundle reader. Does not publish an AudioClip or begin playback.
 * The basename is relative to the private PCM directory; bytes still
 * have to pass the separate disk catalog's per-block digest checks. */
const CupTitleMusicPcmTrack *cup_title_music_pcm_select(const CupTitleMusicPcmCatalog *,
    const CupTitleBundleCatalog *,uint32_t ordinal,const CupTitleBundleFile *,const CupTitleCabObject *);
typedef CupTitleBundleScratch CupTitleMusicScratch;
typedef CupTitleBundleWorkspaces CupTitleMusicWorkspaces;
/* Authenticate a live typed loader request end-to-end and return its immutable
 * prepared track only after the exact bundle is closed. The five bounded
 * workspaces are exclusive, pairwise disjoint, and may be reused afterwards.
 * This is admission for a future AudioClip provider, not an instruction to play. */
const CupTitleMusicPcmTrack *cup_title_music_pcm_authenticate(const CupTitleMusicPcmCatalog *,
    const CupTitleBundleCatalog *,uint32_t ordinal,const uint16_t *,uint32_t key_units,uint32_t location,
    const char *bundle_directory,const CupTitleMusicWorkspaces *);
/* Same exact typed join, with a scoped observer on the open CAB AudioClip.
 * The callback stages any decoded fields; it may not publish until the
 * bundle is closed and the function returns a track. Null visitor is allowed. */
const CupTitleMusicPcmTrack *cup_title_music_pcm_visit(const CupTitleMusicPcmCatalog *,
    const CupTitleBundleCatalog *,uint32_t,const uint16_t *,uint32_t,uint32_t,const char *,
    const CupTitleMusicWorkspaces *,CupTitleBundleVisitObject,void *,CupTitleCabObjectWorkspace *);
/* Optional private sizing probe; confirms the exact reported CAB scratch
 * capacities by doing the real lookup with them before returning. */
const CupTitleMusicPcmTrack *cup_title_music_pcm_authenticate_measured(const CupTitleMusicPcmCatalog *,
    const CupTitleBundleCatalog *,uint32_t,const uint16_t *,uint32_t,uint32_t,const char *,
    const CupTitleMusicWorkspaces *,CupTitleCabObjectWorkspace *);
#endif
