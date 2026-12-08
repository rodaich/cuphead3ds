#ifndef CUPHEAD_BETA_AUDIO_H
#define CUPHEAD_BETA_AUDIO_H

#include <3ds.h>
#include <stdbool.h>
#include <stdint.h>

typedef enum {
    BETA_AUDIO_MENU_BGM,
    BETA_AUDIO_STAGE_BGM,
    BETA_AUDIO_SHOOT,
    BETA_AUDIO_JUMP,
    BETA_AUDIO_HIT,
    BETA_AUDIO_MENU_SELECT,
    BETA_AUDIO_COUNT
} BetaAudioId;

typedef struct {
    u8* pcm;
    u32 data_size;
    u32 sample_rate;
    u16 channels;
    u16 bits_per_sample;
    ndspWaveBuf wave;
    bool loaded;
} BetaAudioClip;

typedef struct {
    BetaAudioClip clips[BETA_AUDIO_COUNT];
    char paths[BETA_AUDIO_COUNT][384];
    int active_music;
    bool initialized;
} BetaAudio;

bool beta_audio_init(BetaAudio* audio, const char* directory);
void beta_audio_play(BetaAudio* audio, BetaAudioId id);
void beta_audio_stop_music(BetaAudio* audio);
void beta_audio_exit(BetaAudio* audio);

#endif
