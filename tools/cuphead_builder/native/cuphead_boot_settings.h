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

/* Original default constructor, for a fresh exact CLR SettingsData payload.
 * Display getters and original mixer snapshot must be authenticated services.
 * Neither this nor the tail substitutes a PlayerPrefs/JsonUtility provider. */
int cup_aot_settings_data_ctor(unsigned char *,const CupBootSettingsDisplay *,const CupBootSettingsAudio *);
/* Invoke only after completed original noise setup. The original get_Data
 * service owns persistence, lazy construction, JSON and event semantics. */
int cup_aot_boot_settings_resume(unsigned char *,CupBootSettingsGetData,void *);
#endif
