#ifndef CUPHEAD_BOOT_SETTINGS_H
#define CUPHEAD_BOOT_SETTINGS_H
#include <stdint.h>
#define CUP_BOOT_SETTINGS_TYPE UINT32_C(0x0200041d)
typedef int (*CupBootSettingsGetData)(void *,unsigned char **);
typedef struct {
    void *context;
    int (*resolution)(void *,uint32_t *,uint32_t *);
    int (*fullscreen)(void *,uint32_t *);
    int (*vsync)(void *,uint32_t *);
} CupBootSettingsDisplay;
typedef struct {
    uint32_t master_bits,sfx_bits,music_bits;
} CupBootSettingsAudio;

enum {
    CUP_BOOT_SETTINGS_JSON_UNHANDLED=-1,
    CUP_BOOT_SETTINGS_JSON_OK=1,
    CUP_BOOT_SETTINGS_JSON_CAUGHT=2
};
typedef struct {
    void *context;
    CupBootSettingsDisplay display;
    int (*audio_value)(void *,unsigned ordinal,uint32_t *out_bits);
    int (*has_key)(void *,uint32_t *present);
    /* The verified PlayerPrefs.GetString and closed JsonUtility.FromJson
     * region; CAUGHT requires an actual CLR exception matching catch_tag in
     * the original mscorlib. Read/decode infrastructure errors are UNHANDLED. */
    int (*load_json)(void *,uint32_t catch_tag,unsigned char **);
    int (*save)(void *,unsigned char *);
    int (*apply)(void *,unsigned char *);
    uint32_t generation;
    unsigned char *data;
    CupBootSettingsAudio original_audio;
    uint8_t original_audio_initialized,busy;
} CupBootSettingsGetter;

/* Use one zeroed mutable statics store with bound services per arena,
 * setting generation before use. A successful getter can return CLR null. */
int cup_aot_settings_data_get(void *,unsigned char **);

/* Original default constructor, for a fresh exact CLR SettingsData payload.
 * Display getters and original mixer snapshot must be authenticated services.
 * Neither this nor the tail substitutes a PlayerPrefs/JsonUtility provider. */
int cup_aot_settings_data_ctor(unsigned char *,const CupBootSettingsDisplay *,const CupBootSettingsAudio *);
/* Invoke only after completed original noise setup. The original get_Data
 * service owns persistence, lazy construction, JSON and event semantics. */
int cup_aot_boot_settings_resume(unsigned char *,CupBootSettingsGetData,void *);
#endif
