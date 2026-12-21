#ifndef CUPHEAD_TITLE_AUDIO_CLIP_BANK_H
#define CUPHEAD_TITLE_AUDIO_CLIP_BANK_H

#include "cuphead_title_music_play_3ds.h"
#include "cuphead_title_audio_clip_type.h"

#define CUP_TITLE_AUDIO_CLIP_LIMIT 16u

typedef struct {
    CupTitleMusicPrepared prepared;
    CupTitleAudioClipFields fields;
    unsigned char *handle;
} CupTitleAudioClipEntry;

typedef struct CupTitleAudioClipBank {
    const struct CupTitleAudioClipBank *owner;
    const CupTitleBundleCatalog *bundles;
    const CupTitleMusicPcmCatalog *pcm;
    uint32_t generation;
    uint8_t busy,completing;
    CupTitleAudioClipEntry entries[CUP_TITLE_AUDIO_CLIP_LIMIT];
} CupTitleAudioClipBank;

/* One bank for the original closed AudioClip loader; keep it through arena
 * retirement. The handle is an engine-owned Unity AudioClip identity, not
 * an arbitrary CLR class payload or a generic asset cast. */
int cup_title_audio_clip_bank_bind(CupTitleAudioClipBank *,uint32_t generation);
/* At exactly the original typed request. Authenticate UnityFS + class-83
 * fields and PCM catalog first; no playback or fake IEnumerator completion. */
int cup_title_audio_clip_bank_load(CupTitleAudioClipBank *,const CupTitleBundleRequest *,
    const char *bundle_directory,const CupTitleMusicWorkspaces *,unsigned char **);
/* Verify the exact completed route, not just an AudioClip of the right type. */
int cup_title_audio_clip_bank_matches(const CupTitleAudioClipBank *,const CupTitleBundleRequest *,
    const unsigned char *);
/* Resolve only the exact still-live registered handle. */
int cup_title_audio_clip_bank_read(const CupTitleAudioClipBank *,const unsigned char *,CupTitleAudioClipFields *);
int cup_title_audio_clip_bank_bind_playback(CupTitleAudioClipBank *,const unsigned char *,
    CupTitleMusicClipBinding *);

#endif
