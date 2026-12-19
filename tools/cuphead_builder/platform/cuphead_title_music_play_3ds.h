#ifndef CUPHEAD_TITLE_MUSIC_PLAY_3DS_H
#define CUPHEAD_TITLE_MUSIC_PLAY_3DS_H

#include "cuphead_title_bundle_request.h"
#include "cuphead_title_music_pcm.h"

typedef struct CupTitleMusicPrepared {
    const struct CupTitleMusicPrepared *owner;
    const CupTitleMusicPcmTrack *track;
    const CupTitleBundleRow *source;
    uint32_t generation;
    uint8_t preparing;
} CupTitleMusicPrepared;

/* The real loader must attest the exact managed AudioClip identity and
 * liveness for this loaded original CAB/path ID, not just a numeric tag.
 * The same read-only callback is checked on bind and every playback lookup. */
typedef int (*CupTitleMusicClipAuthority)(void *,const unsigned char *,uint32_t,uint32_t,
    const CupTitleBundleRow *);

typedef struct CupTitleMusicClipBinding {
    const struct CupTitleMusicClipBinding *owner;
    const CupTitleMusicPrepared *prepared;
    const CupTitleMusicPcmTrack *track;
    const CupTitleBundleRow *source;
    const unsigned char *clip;
    CupTitleMusicClipAuthority authority;
    void *context;
    uint32_t generation,type;
    uint8_t checking;
} CupTitleMusicClipBinding;

/* Keep the proof, binding, and callback context at stable addresses for the
 * arena lifetime. A binding never owns the clip or the PCM catalog. */
int cup_title_music_bind_clip(CupTitleMusicClipBinding *,const CupTitleMusicPrepared *,
    const unsigned char *,CupTitleMusicClipAuthority,void *);
int cup_title_music_open_bound_clip(CupStagePcmFile *,CupTitleMusicClipBinding *,
    const unsigned char *,const char *pcm_directory,uint32_t channel,void *,uint32_t);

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

/* A provider-owned, single-channel one-shot stream. Start only on the
 * actual AudioSource playback request after admitting its exact clip. The
 * provider retains exclusive scratch/channel until retire succeeds. It must
 * not model a loop, fade, replacement, or pause using this one-shot API. */
typedef struct CupTitleMusicFrameStream {
    const struct CupTitleMusicFrameStream *owner;
    CupStagePcmFile file;
    uint32_t last_frame;
    uint8_t busy,draining,terminal;
} CupTitleMusicFrameStream;

int cup_title_music_frame_start(CupTitleMusicFrameStream *,CupTitleMusicClipBinding *,
    const unsigned char *clip,const char *directory,uint32_t channel,void *scratch,uint32_t bytes);
/* Service once per admitted frame, with bounded work. EOF means the last
 * queued DSP block has finished and the file is closed. BUSY includes drain
 * or queue backpressure. Stale generations drain without submitting data. */
int cup_title_music_frame_tick(CupTitleMusicFrameStream *,uint32_t generation,uint32_t frame);
/* Stop submitting and wait for buffers the DSP already borrowed. Call
 * repeatedly on BUSY. No frame advancement is required for retirement. */
int cup_title_music_frame_retire(CupTitleMusicFrameStream *);
/* CupDeviceTitleAudio callbacks: an idle stream is normal. Actual playback
 * must still be started by the authenticated AudioSource backend. */
int cup_title_music_frame_service(void *,uint32_t generation,uint32_t epoch,uint32_t frame);
int cup_title_music_frame_release(void *);

#endif
