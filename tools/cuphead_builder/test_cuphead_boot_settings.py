import json
import os
import unittest

from tools.cuphead_builder.cuphead_arm11_aot import read_methods
from tools.cuphead_builder.cuphead_boot_settings_source import GAME,TYPE,emit_native,layout
from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
from tools.cuphead_builder.test_cuphead_player_camera_levelinit import audit


def host_exec_options():
    # The Windows CI MinGW compiler does not supply the UBSan runtime.
    # Run the same behavioral fixture there without the optional instrumentation.
    if os.name=="nt":
        return ".exe",[]
    return "",["-fsanitize=undefined","-fno-sanitize-recover=all"]


class BootSettingsTests(unittest.TestCase):
    @unittest.skipUnless(audit(),"requires the original settings audit")
    def test_original_payload_and_awake_tail(self):
        source=audit()
        types=source.with_name("types.json")
        if not types.is_file():
            types=source.with_name("CUPHEAD-MANAGED-TYPE-INDEX.json")
        if not types.is_file():
            self.skipTest("matching original type index unavailable")
        row,=(x for x in json.loads(types.read_text())["classes"]
              if x["assembly"]==GAME and x.get("metadata_token")==f"0x{TYPE:08x}")
        fields=tuple((r["metadata_token"],r["name"],bytes.fromhex(r["signature_hex"]))
                     for r in row["field_metadata"] if not r["static"])
        self.assertEqual(layout(fields)["hasBootedUpGame"],(0,1))
        self.assertEqual(layout(fields)["brightness"],(52,4))
        with self.assertRaisesRegex(ValueError,"field_inventory_unverified"):
            layout(fields[:-1])
        methods=read_methods(source,GAME)
        entry=emit_native(methods,fields)
        if not os.getenv("ARM11_CC"):
            return
        run_private_arm11(entry+r'''
#include "cuphead_unity_create.h"
static _Alignas(8) unsigned char arena[256];
static unsigned step,reads;
static unsigned char *settings;
static int resolution(void *ctx,uint32_t *w,uint32_t *h)
{
    if (ctx!=&step || step>1u) return 0;
    *w=400u+step; *h=240u+step++;
    return 1;
}
static int fullscreen(void *ctx,uint32_t *out)
{
    if (ctx!=&step || step++!=2u) return 0;
    *out=1u;
    return 1;
}
static int vsync(void *ctx,uint32_t *out)
{
    if (ctx!=&step || step++!=3u) return 0;
    *out=2u;
    return 1;
}
static int get_data(void *ctx,unsigned char **out)
{
    if (ctx!=&reads) return 0;
    ++reads; *out=settings; return 1;
}
static uint32_t get(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    settings=cup_rt_new(CUP_BOOT_SETTINGS_TYPE,56u);
    unsigned char *cup=cup_rt_new(0x020003edu,4),*go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    const CupBootSettingsDisplay display={&step,resolution,fullscreen,vsync};
    const CupBootSettingsAudio audio={0x80000000u,0xbe800000u,0x3f000000u};
    if (!settings || !cup || !go || !cup_u_register(go,go) || !cup_u_register(cup,go) ||
        !cup_u_boot_store_current(cup)) return 2;
    if (!cup_aot_settings_data_ctor(settings,&display,&audio) || step!=4u ||
        settings[0] || get(settings+4)!=0 || get(settings+8)!=0x3f800000u ||
        get(settings+12)!=400u || get(settings+16)!=241u || get(settings+20)!=2u ||
        settings[24]!=1u || settings[25] || get(settings+28)!=audio.master_bits ||
        get(settings+32)!=audio.sfx_bits || get(settings+36)!=audio.music_bits ||
        settings[40]!=1u || settings[41] || get(settings+44)!=UINT32_MAX ||
        settings[48]!=1u || settings[49]!=1u || settings[50]!=1u || get(settings+52)!=0) return 3;
    if (!cup_aot_boot_settings_resume(cup,get_data,&reads) || reads!=1u) return 4;
    settings[0]=1u;
    if (!cup_aot_boot_settings_resume(cup,get_data,&reads) || reads!=2u) return 5;
    settings[0]=2u;
    if (cup_aot_boot_settings_resume(cup,get_data,&reads) || reads!=3u ||
        cup_aot_boot_settings_resume(go,get_data,&reads) || reads!=3u) return 6;
    return 0;
}
''',os.environ["ARM11_CC"],extra_sources=("cuphead_boot_statics.c",))

    @unittest.skipUnless(audit() and os.getenv("ARM11_CC"),"requires original settings audit and ARM11 compiler")
    def test_original_getter_routes_cached_json_and_defaults_without_masking_io_failure(self):
        from tools.cuphead_builder.cuphead_boot_settings_get import emit_getter
        methods=read_methods(audit(),GAME)
        run_private_arm11(emit_getter(methods,0x02000019)+r'''
static _Alignas(8) unsigned char arena[4096];
static unsigned sequence,present,route;
static unsigned char *loaded;
static int audio(void *c,unsigned ordinal,uint32_t *bits)
{
    if (c!=&sequence || sequence!=ordinal) return 0;
    *bits=0x80000000u+sequence++;
    return 1;
}
static int has_key(void *c,uint32_t *out)
{
    if (c!=&sequence || sequence++!=3) return 0;
    *out=present;
    return 1;
}
static int json(void *c,uint32_t tag,unsigned char **out)
{
    if (c!=&sequence || sequence++!=4 || tag!=0x02000019u) return -1;
    *out=loaded;
    return (int)route;
}
int cup_aot_settings_data_ctor(unsigned char *value,const CupBootSettingsDisplay *display,
                               const CupBootSettingsAudio *a)
{
    if (!display || !value || a->master_bits!=0x80000000u || a->sfx_bits!=0x80000001u ||
        a->music_bits!=0x80000002u || sequence++!=(present ? 5u : 4u)) return 0;
    value[0]=1;
    return 1;
}
static int save(void *c,unsigned char *value)
{
    return c==&sequence && sequence++==(present ? 6u : 5u) && value && value[0]==1;
}
static int apply(void *c,unsigned char *value)
{
    unsigned expected=present ? (route==1u ? 5u : 7u) : 6u;
    return c==&sequence && sequence++==expected && value;
}
/* Static storage avoids an implicit memset for a partially initialized
 * automatic aggregate in the freestanding GNU ARM11 fixture. */
static CupBootSettingsGetter template={.context=&sequence,.audio_value=audio,.has_key=has_key,
    .load_json=json,.save=save,.apply=apply};
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    template.generation=cup_rt_generation();
    CupBootSettingsGetter s=template;
    unsigned char *out=0;
    if (!cup_aot_settings_data_get(&s,&out) || !out || out!=s.data || sequence!=7u) return 2;
    if (!cup_aot_settings_data_get(&s,&out) || out!=s.data || sequence!=7u) return 3;
    for (unsigned r=0;r<4;++r) {
        sequence=0; s=template; present=1;
        route=r==0 ? (unsigned)CUP_BOOT_SETTINGS_JSON_UNHANDLED :
            r==1 ? CUP_BOOT_SETTINGS_JSON_CAUGHT : CUP_BOOT_SETTINGS_JSON_OK;
        loaded=r==3 ? cup_rt_new(CUP_BOOT_SETTINGS_TYPE,56u) : 0;
        out=arena;
        int ok=cup_aot_settings_data_get(&s,&out);
        if (r==0 && (ok || s.data || out!=arena || sequence!=5u)) return 4;
        if (r==1 && (!ok || !out || out!=s.data || sequence!=8u)) return 5;
        if (r==2 && (!ok || out || s.data || sequence!=5u)) return 6;
        if (r==3 && (!ok || out!=loaded || s.data!=loaded || sequence!=6u)) return 7;
        if (!s.original_audio_initialized || s.busy) return 8;
    }
    return 0;
}
''',os.environ["ARM11_CC"])

    def test_catch_resolves_signed_mscorlib_without_unity_only_resolver(self):
        from pathlib import Path
        from types import SimpleNamespace as N
        from tools.cuphead_builder.cuphead_boot_settings_get import resolve_catch_type
        signed=N(Name="mscorlib",MajorVersion=4,MinorVersion=0,BuildNumber=0,RevisionNumber=0,
                 Culture="",PublicKey=bytes.fromhex("b77a5c561934e089"),Flags=N(afPublicKey=False))
        target=N(TypeNamespace="System",TypeName="Object")
        tables=N(Assembly=N(rows=[signed]),TypeDef=N(rows=[target]))
        md=N(directory=Path("Managed"),load=lambda p:N(net=N(mdtables=tables)))
        ref=N(TypeNamespace="System",TypeName="Object",ResolutionScope=N(table=N(name="AssemblyRef"),row=signed))
        self.assertEqual(resolve_catch_type(md,ref),0x02000001)
        ref.ResolutionScope.row=N(**{**vars(signed),"MajorVersion":2})
        with self.assertRaisesRegex(ValueError,"catch_scope_unverified"):
            resolve_catch_type(md,ref)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_pref_apply_saves_reloaded_static_after_event(self):
        from tools.cuphead_builder.cuphead_boot_settings_get import emit_io
        run_private_arm11(emit_io("fixture-key")+r'''
static _Alignas(8) unsigned char arena[512];
static unsigned step,fail;
static unsigned char *first,*replacement,*json,*key;
static CupBootSettingsGetter getter;
static int has_key(void *c,unsigned char *literal,uint32_t *out)
{
    if (c!=&step || literal!=key) return 0;
    *out=1;
    return 1;
}
static int fetch(void *c,unsigned char **out)
{
    if (c!=&step || step++!=0) return 0;
    *out=first;
    return 1;
}
static int invoke(void *c,unsigned char *action)
{
    if (c!=&step || step++!=1 || action!=first || fail) return 0;
    getter.data=replacement;
    return 1;
}
static int to_json(void *c,unsigned char *value,unsigned char **out)
{
    if (c!=&step || step++!=2 || value!=replacement) return 0;
    *out=json;
    return 1;
}
static int set_string(void *c,unsigned char *literal,unsigned char *value)
{
    return c==&step && step++==3 && literal==key && value==json;
}
static int flush(void *c) { return c==&step && step++==4; }
int main(void)
{
    static const uint16_t chars[]={'f','i','x','t','u','r','e','-','k','e','y'};
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    first=cup_rt_new(CUP_BOOT_SETTINGS_TYPE,56u);
    replacement=cup_rt_new(CUP_BOOT_SETTINGS_TYPE,56u);
    key=cup_rt_intern_string(chars,sizeof chars/sizeof *chars);
    json=cup_rt_intern_string(0,0);
    CupBootSettingsIo io={&step,has_key,to_json,set_string,flush,fetch,invoke};
    getter.generation=cup_rt_generation();
    getter.data=first;
    uint32_t present=0;
    if (!first || !replacement || !key || !json || !cup_aot_settings_pref_has_key(&io,&present) ||
        present!=1) return 2;
    if (!cup_aot_settings_pref_apply(&io,&getter) || step!=5u || getter.data!=replacement) return 3;
    step=0; fail=1; getter.data=first;
    if (cup_aot_settings_pref_apply(&io,&getter) || step!=2u || getter.data!=first) return 4;
    return 0;
}
''',os.environ["ARM11_CC"],extra_sources=("cuphead_managed_string.c",))

    def test_pref_store_journal_round_trips_and_recovers_without_treating_corruption_as_absent(self):
        from pathlib import Path
        import shutil
        import subprocess
        import tempfile
        compiler=shutil.which("cc")
        if not compiler:
            self.skipTest("host C compiler unavailable")
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            data=root/"data"
            data.mkdir()
            source=root/"test.c"
            source.write_text(r'''
#include "cuphead_settings_pref_store.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include <stdio.h>

static _Alignas(8) unsigned char arena[8192], other[8192];

static int truncate_file(const char *path)
{
    FILE *f=fopen(path,"wb");
    return f && fclose(f)==0;
}
int main(int argc,char **argv)
{
    if (argc!=2 || !cup_rt_bind_arena(arena,sizeof arena)) return 1;
    uint16_t k[]={'k'},w[]={'w'},a[]={0,0xd83d,0xde00},b[]={'b'};
    unsigned char *key=cup_rt_intern_string(k,1),*wrong=cup_rt_intern_string(w,1),
                  *first=cup_rt_intern_string(a,3),*second=cup_rt_intern_string(b,1),*value=0;
    CupSettingsPrefStore s={0},probe={0};
    uint32_t present=5;
    if (!key || !wrong || !first || !second || !cup_settings_pref_open(&s,argv[1],key) ||
        !cup_settings_pref_has_key(&s,key,&present) || present ||
        cup_settings_pref_has_key(&s,wrong,&present)) return 2;
    if (!cup_settings_pref_set_string(&s,key,first) ||
        !cup_settings_pref_get_string(&s,key,&value) || value!=first ||
        !cup_settings_pref_open(&probe,argv[1],key) ||
        !cup_settings_pref_has_key(&probe,key,&present) || present) return 3;
    if (!cup_settings_pref_flush(&s) || s.serial!=1 ||
        !cup_settings_pref_set_string(&s,key,second) || !cup_settings_pref_flush(&s) || s.serial!=2 ||
        !cup_settings_pref_open(&probe,argv[1],key) || !cup_settings_pref_get_string(&probe,key,&value) ||
        value!=second || probe.serial!=2) return 4;
    if (cup_settings_pref_open(&probe,argv[1],wrong) ||
        !truncate_file(s.paths[s.active]) || !cup_settings_pref_open(&probe,argv[1],key) ||
        !cup_settings_pref_get_string(&probe,key,&value) || value!=first || probe.serial!=1) return 5;
    if (!truncate_file(s.paths[s.active^1]) || cup_settings_pref_open(&probe,argv[1],key)) return 6;
    if (!cup_rt_bind_arena(other,sizeof other) || cup_settings_pref_get_string(&s,key,&value) ||
        cup_settings_pref_flush(&s)) return 7;
    return 0;
}
''',encoding="ascii")
            suffix,sanitize=host_exec_options()
            executable=root/("test"+suffix)
            subprocess.run([compiler,"-std=c11","-Wall","-Wextra","-Werror",*sanitize,"-I",str(native),str(source),
                            *(str(native/(name+".c")) for name in (
                                "cuphead_settings_pref_store","cuphead_managed_string","cuphead_object_arena")),
                            "-o",str(executable)],check=True,capture_output=True)
            subprocess.run([str(executable),str(data)],check=True,capture_output=True)

    @unittest.skipUnless(audit(),"requires original settings audit")
    def test_session_connects_generated_getter_with_real_file_reopen(self):
        from pathlib import Path
        import shutil
        import subprocess
        import tempfile
        from tools.cuphead_builder.cuphead_boot_settings_get import emit_getter,emit_io
        compiler=shutil.which("cc")
        source=audit()
        index=source.with_name("types.json")
        if not index.is_file():
            index=source.with_name("CUPHEAD-MANAGED-TYPE-INDEX.json")
        if not compiler or not index.is_file():
            self.skipTest("host compiler or original type index unavailable")
        original,=(x for x in json.loads(index.read_text())["classes"]
                   if x["assembly"]==GAME and x.get("metadata_token")==f"0x{TYPE:08x}")
        fields=tuple((r["metadata_token"],r["name"],bytes.fromhex(r["signature_hex"]))
                     for r in original["field_metadata"] if not r["static"])
        methods=read_methods(source,GAME)
        entry=emit_native(methods,fields)+emit_getter(methods,0x02000001)+emit_io("session-fixture")
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            data=root/"data"
            data.mkdir()
            code=root/"test.c"
            code.write_text(entry+r'''
#include "cuphead_boot_settings_session.h"
static _Alignas(8) unsigned char arena[8192],other[8192];
static unsigned audio_count,serializes,deserializes,apply_calls;
static CupBootSettingsSession s;
static int audio(void *c,unsigned channel,uint32_t *out)
{
    (void)c;
    if (audio_count++%3u!=channel) return 0;
    *out=0x3f800000u;
    return 1;
}
static int resolution(void *c,uint32_t *w,uint32_t *h)
{
    (void)c; *w=400; *h=240; return 1;
}
static int display(void *c,uint32_t *value) { (void)c; *value=0; return 1; }
static int to_json(void *c,unsigned char *value,unsigned char **out)
{
    (void)c;
    const uint16_t json[]={'{','}'};
    if (value!=s.getter.data) return 0;
    ++serializes;
    *out=cup_rt_intern_string(json,2u);
    return *out!=0;
}
static int from_json(void *c,unsigned char *text,uint32_t tag,unsigned char **out)
{
    (void)c;
    uint16_t a,b;
    if (tag!=0x02000001u || !cup_rt_string_char_at(text,0,&a) ||
        !cup_rt_string_char_at(text,1,&b) || a!='{' || b!='}')
        return CUP_BOOT_SETTINGS_JSON_UNHANDLED;
    ++deserializes;
    *out=cup_rt_new(CUP_BOOT_SETTINGS_TYPE,56u);
    return *out ? CUP_BOOT_SETTINGS_JSON_OK : CUP_BOOT_SETTINGS_JSON_UNHANDLED;
}
static int action(void *c,unsigned char **out) { (void)c; *out=s.getter.data; return *out!=0; }
static int invoke(void *c,unsigned char *event)
{
    (void)c;
    if (event!=s.getter.data) return 0;
    ++apply_calls;
    return 1;
}
int main(int argc,char **argv)
{
    const CupBootSettingsServices services={0,{0,resolution,display,display},
        audio,from_json,to_json,action,invoke};
    unsigned char *data=0;
    if (argc!=2 || !cup_rt_bind_arena(arena,sizeof arena) ||
        !cup_boot_settings_session_open(&s,argv[1],&services) ||
        cup_boot_settings_session_open(&s,argv[1],&services) ||
        !cup_boot_settings_session_get(&s,&data) || !data ||
        audio_count!=3 || serializes!=2 || deserializes || apply_calls!=1 || s.prefs.serial!=2)
        return 1;
    if (!cup_boot_settings_session_get(&s,&data) || audio_count!=3 ||
        serializes!=2 || apply_calls!=1) return 2;
    if (!cup_rt_bind_arena(other,sizeof other) || cup_boot_settings_session_get(&s,&data) ||
        !cup_boot_settings_session_open(&s,argv[1],&services) ||
        !cup_boot_settings_session_get(&s,&data) || !data ||
        audio_count!=6 || serializes!=3 || deserializes!=1 || apply_calls!=2 || s.prefs.serial!=3)
        return 3;
    return 0;
}
''',encoding="ascii")
            suffix,sanitize=host_exec_options()
            exe=root/("test"+suffix)
            subprocess.run([compiler,"-std=c11","-Wall","-Wextra","-Werror",*sanitize,
                            "-ffunction-sections","-Wl,--gc-sections",
                            "-I",str(native),str(code),
                            *(str(native/(name+".c")) for name in (
                                "cuphead_boot_settings_session","cuphead_settings_pref_store",
                                "cuphead_managed_string","cuphead_object_arena")),
                            "-o",str(exe)],check=True,capture_output=True)
            subprocess.run([str(exe),str(data)],check=True,capture_output=True)
