import json
import os
import unittest

from tools.cuphead_builder.cuphead_arm11_aot import read_methods
from tools.cuphead_builder.cuphead_boot_settings_source import GAME,TYPE,emit_native,layout
from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
from tools.cuphead_builder.test_cuphead_player_camera_levelinit import audit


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
