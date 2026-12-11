#ifndef CUPHEAD_BOOT_SETTINGS_SESSION_H
#define CUPHEAD_BOOT_SETTINGS_SESSION_H

#include "cuphead_boot_settings.h"
#include "cuphead_settings_pref_store.h"

/* Non-filesystem services supplied by the live game runtime. Unity JSON and
 * Action are not replaceable by file status or an empty callback. */
typedef struct {
    void *context;
    CupBootSettingsDisplay display;
    int (*audio_value)(void *,unsigned ordinal,uint32_t *);
    int (*from_json)(void *,unsigned char *text,uint32_t catch_tag,unsigned char **);
    int (*to_json)(void *,unsigned char *data,unsigned char **);
    int (*fetch_action)(void *,unsigned char **);
    int (*invoke_action)(void *,unsigned char *);
} CupBootSettingsServices;

typedef struct {
    CupSettingsPrefStore prefs;
    CupBootSettingsGetter getter;
    CupBootSettingsIo io;
    CupBootSettingsServices live;
} CupBootSettingsSession;

/* Begin with zeroed storage. Do not move a session after opening it.
 * A second activation in the same arena keeps the original static data. */
int cup_boot_settings_session_open(CupBootSettingsSession *,const char *directory,
    const CupBootSettingsServices *);
int cup_boot_settings_session_get(void *,unsigned char **);

#endif
