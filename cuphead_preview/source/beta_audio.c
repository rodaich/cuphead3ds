#include "beta_audio.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char* const audio_keys[BETA_AUDIO_COUNT] = {
    "menu_bgm", "stage_bgm", "shoot", "jump", "hit", "menu_select"
};

static int audio_key_index(const char* key) {
    for (int i = 0; i < BETA_AUDIO_COUNT; ++i)
        if (strcmp(key, audio_keys[i]) == 0) return i;
    return -1;
}

static u16 read_u16(const u8* p) {
    return (u16)p[0] | ((u16)p[1] << 8);
}

static u32 read_u32(const u8* p) {
    return (u32)p[0] | ((u32)p[1] << 8) | ((u32)p[2] << 16) | ((u32)p[3] << 24);
}

static bool load_wav(BetaAudioClip* clip, const char* path) {
    FILE* f = fopen(path, "rb");
    if (!f) return false;
    u8 riff[12];
    if (fread(riff, 1, sizeof(riff), f) != sizeof(riff) ||
        memcmp(riff, "RIFF", 4) || memcmp(riff + 8, "WAVE", 4)) {
        fclose(f);
        return false;
    }

    u16 format = 0, channels = 0, bits = 0;
    u32 rate = 0, data_size = 0;
    long data_offset = -1;
    if (fseek(f, 0, SEEK_END) != 0) { fclose(f); return false; }
    long file_length = ftell(f);
    if (file_length < 44 || fseek(f, 12, SEEK_SET) != 0) { fclose(f); return false; }

    while (ftell(f) >= 0 && ftell(f) + 8 <= file_length) {
        u8 header[8];
        if (fread(header, 1, sizeof(header), f) != sizeof(header)) break;
        u32 size = read_u32(header + 4);
        long body = ftell(f);
        if (body < 0 || (u64)body + size > (u64)file_length) break;
        if (!memcmp(header, "fmt ", 4) && size >= 16) {
            u8 fmt[16];
            if (fread(fmt, 1, sizeof(fmt), f) != sizeof(fmt)) break;
            format = read_u16(fmt);
            channels = read_u16(fmt + 2);
            rate = read_u32(fmt + 4);
            bits = read_u16(fmt + 14);
        } else if (!memcmp(header, "data", 4)) {
            data_offset = body;
            data_size = size;
        }
        if (fseek(f, body + (long)size + (long)(size & 1u), SEEK_SET) != 0) break;
    }

    bool supported = format == 1 && data_offset >= 0 && data_size > 0 &&
        (channels == 1 || channels == 2) && (bits == 8 || bits == 16) &&
        rate >= 8000 && rate <= 48000;
    if (!supported) { fclose(f); return false; }
    clip->pcm = (u8*)linearAlloc(data_size);
    if (!clip->pcm) { fclose(f); return false; }
    if (fseek(f, data_offset, SEEK_SET) != 0 ||
        fread(clip->pcm, 1, data_size, f) != data_size) {
        linearFree(clip->pcm);
        clip->pcm = NULL;
        fclose(f);
        return false;
    }
    fclose(f);

    /* RIFF PCM8 is unsigned; NDSP PCM8 expects signed 8-bit samples. */
    if (bits == 8) {
        for (u32 i = 0; i < data_size; ++i) clip->pcm[i] ^= 0x80;
    }
    clip->data_size = data_size;
    clip->sample_rate = rate;
    clip->channels = channels;
    clip->bits_per_sample = bits;
    clip->loaded = true;
    return true;
}

static bool make_fallback_tone(BetaAudioClip* clip, BetaAudioId id) {
    static const u16 frequencies[] = {0, 0, 760, 520, 185, 980};
    static const u16 durations_ms[] = {0, 0, 65, 115, 155, 45};
    if (!clip || id < BETA_AUDIO_SHOOT || id >= BETA_AUDIO_COUNT) return false;
    u32 samples = (u32)durations_ms[id] * 11025u / 1000u;
    if (!samples) return false;
    clip->pcm = (u8*)linearAlloc(samples);
    if (!clip->pcm) return false;
    u32 phase = 0;
    u32 step = ((u32)frequencies[id] << 16) / 11025u;
    for (u32 i = 0; i < samples; ++i) {
        int amplitude = 52 - (int)(44u * i / samples);
        clip->pcm[i] = (u8)(((phase & 0x8000u) ? amplitude : -amplitude) & 0xff);
        phase = (phase + step) & 0xffffu;
    }
    clip->data_size = samples;
    clip->sample_rate = 11025;
    clip->channels = 1;
    clip->bits_per_sample = 8;
    clip->loaded = true;
    return true;
}

static void start_clip(BetaAudioClip* clip, int channel, bool looping, float volume) {
    if (!clip || !clip->loaded) return;
    ndspChnWaveBufClear(channel);
    ndspChnReset(channel);
    ndspChnSetInterp(channel, NDSP_INTERP_LINEAR);
    ndspChnSetRate(channel, (float)clip->sample_rate);
    u16 format;
    if (clip->bits_per_sample == 8)
        format = clip->channels == 1 ? NDSP_FORMAT_MONO_PCM8 : NDSP_FORMAT_STEREO_PCM8;
    else
        format = clip->channels == 1 ? NDSP_FORMAT_MONO_PCM16 : NDSP_FORMAT_STEREO_PCM16;
    ndspChnSetFormat(channel, format);
    float mix[12] = {0};
    mix[0] = mix[1] = volume;
    ndspChnSetMix(channel, mix);
    memset(&clip->wave, 0, sizeof(clip->wave));
    clip->wave.data_vaddr = clip->pcm;
    clip->wave.nsamples = clip->data_size / (clip->bits_per_sample / 8);
    clip->wave.looping = looping;
    clip->wave.status = NDSP_WBUF_FREE;
    DSP_FlushDataCache(clip->pcm, clip->data_size);
    ndspChnWaveBufAdd(channel, &clip->wave);
}

bool beta_audio_init(BetaAudio* audio, const char* directory) {
    if (!audio || !directory || !directory[0]) return false;
    memset(audio, 0, sizeof(*audio));
    audio->active_music = -1;
    if (R_FAILED(ndspInit())) return false;
    ndspSetOutputMode(NDSP_OUTPUT_STEREO);
    ndspSetMasterVol(0.85f);

    char map_path[256];
    int n = snprintf(map_path, sizeof(map_path), "%s%scuphead-audio-map.txt",
                     directory, directory[strlen(directory)-1] == '/' ? "" : "/");
    if (n < 0 || (size_t)n >= sizeof(map_path)) {
        ndspExit();
        return false;
    }
    FILE* map = fopen(map_path, "r");
    if (map) {
        char line[192], key[32], filename[128];
        while (fgets(line, sizeof(line), map)) {
            if (line[0] == '#' || sscanf(line, "%31[^|]|%127s", key, filename) != 2) continue;
            int id = audio_key_index(key);
            if (id < 0 || audio->clips[id].loaded) continue;
            char path[384];
            n = snprintf(path, sizeof(path), "%s%s%s", directory,
                         directory[strlen(directory)-1] == '/' ? "" : "/", filename);
            if (n > 0 && (size_t)n < sizeof(path))
                snprintf(audio->paths[id], sizeof(audio->paths[id]), "%s", path);
        }
        fclose(map);
    }
    audio->initialized = true;
    return true;
}

void beta_audio_play(BetaAudio* audio, BetaAudioId id) {
    if (!audio || !audio->initialized || id < 0 || id >= BETA_AUDIO_COUNT) return;
    static const int channels[BETA_AUDIO_COUNT] = {0, 0, 1, 2, 3, 4};
    bool looping = id == BETA_AUDIO_MENU_BGM || id == BETA_AUDIO_STAGE_BGM;
    if (looping) {
        if (audio->active_music == id && audio->clips[id].loaded) return;
        if (audio->active_music >= 0 && audio->active_music < BETA_AUDIO_COUNT) {
            ndspChnWaveBufClear(0);
            ndspChnReset(0);
            BetaAudioClip* previous = &audio->clips[audio->active_music];
            if (previous->pcm) linearFree(previous->pcm);
            memset(previous, 0, sizeof(*previous));
            audio->active_music = -1;
        }
    }
    if (!audio->clips[id].loaded) {
        if (audio->paths[id][0]) {
            if (!load_wav(&audio->clips[id], audio->paths[id])) return;
        } else if (!make_fallback_tone(&audio->clips[id], id)) {
            return;
        }
    }
    start_clip(&audio->clips[id], channels[id], looping, looping ? 0.48f : 0.72f);
    if (looping) audio->active_music = id;
}

void beta_audio_stop_music(BetaAudio* audio) {
    if (!audio || !audio->initialized) return;
    ndspChnWaveBufClear(0);
    ndspChnReset(0);
    if (audio->active_music >= 0 && audio->active_music < BETA_AUDIO_COUNT) {
        BetaAudioClip* clip = &audio->clips[audio->active_music];
        if (clip->pcm) linearFree(clip->pcm);
        memset(clip, 0, sizeof(*clip));
    }
    audio->active_music = -1;
}

void beta_audio_exit(BetaAudio* audio) {
    if (!audio || !audio->initialized) return;
    for (int i = 0; i < BETA_AUDIO_COUNT; ++i) {
        int channel = (i <= BETA_AUDIO_STAGE_BGM) ? 0 : i - 1;
        ndspChnWaveBufClear(channel);
        if (audio->clips[i].pcm) linearFree(audio->clips[i].pcm);
        audio->clips[i].pcm = NULL;
        audio->clips[i].loaded = false;
    }
    ndspExit();
    audio->initialized = false;
}
