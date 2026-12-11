#include "cuphead_boot_settings_session.h"
#include "cuphead_object_arena.h"

static int live(const CupBootSettingsSession *s)
{
    return s && s->prefs.opened && s->getter.generation &&
        s->getter.generation==cup_rt_generation() && s->getter.context==s;
}

static int audio(void *opaque,unsigned ordinal,uint32_t *word)
{
    CupBootSettingsSession *s=opaque;
    return live(s) && s->live.audio_value(s->live.context,ordinal,word)==1;
}

static int raw_has(void *opaque,unsigned char *key,uint32_t *present)
{
    CupBootSettingsSession *s=opaque;
    return live(s) && cup_settings_pref_has_key(&s->prefs,key,present);
}

static int has(void *opaque,uint32_t *present)
{
    CupBootSettingsSession *s=opaque;
    return live(s) && cup_aot_settings_pref_has_key(&s->io,present);
}

static int load(void *opaque,uint32_t catch_tag,unsigned char **out)
{
    CupBootSettingsSession *s=opaque;
    unsigned char *value=0;
    if (!live(s) || !cup_settings_pref_get_string(&s->prefs,cup_aot_settings_pref_key(),&value))
        return CUP_BOOT_SETTINGS_JSON_UNHANDLED;
    return s->live.from_json(s->live.context,value,catch_tag,out);
}

static int to_json(void *opaque,unsigned char *data,unsigned char **out)
{
    CupBootSettingsSession *s=opaque;
    return live(s) && s->live.to_json(s->live.context,data,out)==1;
}

static int set_string(void *opaque,unsigned char *key,unsigned char *value)
{
    CupBootSettingsSession *s=opaque;
    return live(s) && cup_settings_pref_set_string(&s->prefs,key,value);
}

static int flush(void *opaque)
{
    CupBootSettingsSession *s=opaque;
    return live(s) && cup_settings_pref_flush(&s->prefs);
}

static int fetch(void *opaque,unsigned char **out)
{
    CupBootSettingsSession *s=opaque;
    return live(s) && s->live.fetch_action(s->live.context,out)==1;
}

static int invoke(void *opaque,unsigned char *action)
{
    CupBootSettingsSession *s=opaque;
    return live(s) && s->live.invoke_action(s->live.context,action)==1;
}

static int save(void *opaque,unsigned char *data)
{
    CupBootSettingsSession *s=opaque;
    return live(s) && data==s->getter.data && cup_aot_settings_pref_save(&s->io,data);
}

static int apply(void *opaque,unsigned char *data)
{
    CupBootSettingsSession *s=opaque;
    return live(s) && data==s->getter.data && cup_aot_settings_pref_apply(&s->io,&s->getter);
}

int cup_boot_settings_session_open(CupBootSettingsSession *s,const char *directory,
                                   const CupBootSettingsServices *services)
{
    const uint32_t generation=cup_rt_generation();
    if (!s || !generation || s->getter.generation==generation || !services ||
        !services->display.resolution || !services->display.fullscreen || !services->display.vsync ||
        !services->audio_value || !services->from_json || !services->to_json ||
        !services->fetch_action || !services->invoke_action)
        return 0;
    CupBootSettingsSession next={0};
    if (!cup_settings_pref_open(&next.prefs,directory,cup_aot_settings_pref_key())) return 0;
    next.live=*services;
    next.getter=(CupBootSettingsGetter){
        .context=s,.display=services->display,.audio_value=audio,.has_key=has,.load_json=load,
        .save=save,.apply=apply,.generation=generation
    };
    next.io=(CupBootSettingsIo){s,raw_has,to_json,set_string,flush,fetch,invoke};
    *s=next;
    return 1;
}

int cup_boot_settings_session_get(void *opaque,unsigned char **out)
{
    CupBootSettingsSession *s=opaque;
    return live(s) && cup_aot_settings_data_get(&s->getter,out);
}
