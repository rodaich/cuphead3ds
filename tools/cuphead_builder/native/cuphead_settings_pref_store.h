#ifndef CUPHEAD_SETTINGS_PREF_STORE_H
#define CUPHEAD_SETTINGS_PREF_STORE_H
#include <stdint.h>

#define CUP_SETTINGS_PREF_MAX_UNITS 2048

/* Bounded one-key PlayerPrefs store. The original key comes from the
 * source compiler; it is never used as a filename. Callers provide an
 * existing private application directory and one session on the game thread. */
typedef struct {
    char paths[2][256];
    uint32_t generation,serial,key_crc;
    int active;
    unsigned char *key, *value;
    uint8_t opened,dirty;
} CupSettingsPrefStore;

int cup_settings_pref_open(CupSettingsPrefStore *,const char *directory,unsigned char *key);
int cup_settings_pref_has_key(void *,unsigned char *key,uint32_t *present);
int cup_settings_pref_get_string(void *,unsigned char *key,unsigned char **value);
int cup_settings_pref_set_string(void *,unsigned char *key,unsigned char *value);
int cup_settings_pref_flush(void *);

#endif
