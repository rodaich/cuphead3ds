#ifndef CUPHEAD_TITLE_MUSIC_PLAY_3DS_H
#define CUPHEAD_TITLE_MUSIC_PLAY_3DS_H

#include "cuphead_title_bundle_request.h"
#include "cuphead_title_music_pcm.h"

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
