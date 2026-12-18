#ifndef CUPHEAD_TITLE_MUSIC_PLAY_3DS_H
#define CUPHEAD_TITLE_MUSIC_PLAY_3DS_H

#include "cuphead_title_bundle_request.h"
#include "cuphead_title_music_pcm.h"

typedef struct CupTitleMusicPrepared {
    const struct CupTitleMusicPrepared *owner;
    const CupTitleMusicPcmTrack *track;
    uint32_t generation;
    uint8_t preparing;
} CupTitleMusicPrepared;

/* Authenticate the original AudioClip route once during preload. No PCM
 * file or NDSP channel is opened here. The builder catalog must be immutable
 * and the prepared handle must stay at this address for the arena lifetime. */
int cup_title_music_prepare(CupTitleMusicPrepared *,const CupTitleBundleRequest *,
    const CupTitleBundleCatalog *,const CupTitleMusicPcmCatalog *,
    const char *bundle_directory,const CupTitleMusicWorkspaces *);

/* Prepare PCM and stage authored AudioClip fields in one authenticated bundle
 * visit. Callback borrows are synchronous, non-reentrant, and object-relative.
 * Commit any staged managed fields only after OK; this never starts NDSP. */
int cup_title_music_prepare_clip(CupTitleMusicPrepared *,const CupTitleBundleRequest *,
    const CupTitleBundleCatalog *,const CupTitleMusicPcmCatalog *,
    const char *bundle_directory,const CupTitleMusicWorkspaces *,CupTitleBundleVisitObject,void *);

/* Canonical metadata preload. Publish both outputs only after the matching
 * serialized AudioClip and PCM catalog agree on channels and sample rate.
 * Outputs and the workspace must be distinct; neither output starts audio. */
int cup_title_music_prepare_fields(CupTitleMusicPrepared *,const CupTitleBundleRequest *,
    const CupTitleBundleCatalog *,const CupTitleMusicPcmCatalog *,const char *,
    const CupTitleMusicWorkspaces *,CupTitleAudioClipFields *);

/* A real AudioSource playback request can open the prepared track without
 * rereading the UnityFS bundle. Reads PCM from its exact basename and
 * leaves per-block verification to cup_stage_pcm_file_pump. */
int cup_title_music_open_prepared(CupStagePcmFile *,const CupTitleMusicPrepared *,
    const char *pcm_directory,uint32_t channel,void *stream_scratch,uint32_t scratch_bytes);

/* Open exact prepared title PCM for an already selected original request.
 * Only the live AudioSource backend may call this after gameplay logic
 * requests playback; mere preload must not call it. Authentication does
 * synchronous SD I/O, so the owner must budget it off the frame path. Pump/close using
 * cup_stage_pcm_file_*; each block is verified before NDSP submission.
 * Directories are the private SD layout in production (injectable for tests). */
int cup_title_music_play_open(CupStagePcmFile *,const CupTitleBundleRequest *,
    const CupTitleBundleCatalog *,const CupTitleMusicPcmCatalog *,
    const char *bundle_directory,const char *pcm_directory,const CupTitleMusicWorkspaces *,
    uint32_t channel,void *stream_scratch,uint32_t stream_scratch_bytes);

#endif
