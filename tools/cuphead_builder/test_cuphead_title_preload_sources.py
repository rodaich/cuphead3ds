import os
import unittest

from tools.cuphead_builder import cuphead_title_preload_sources as source
from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11


class TitlePreloadSourceTests(unittest.TestCase):
    def test_serialized_keys_use_ordinal_comparison_and_names_keep_duplicates(self):
        rows=[{"sceneName":"Scene_title","assetNames":["unrelated"]},
              {"sceneName":"scene_title","assetNames":["entry","A","entry",""]}]
        self.assertEqual(source.title_names("scene_title",rows),
                         tuple(source.units(x) for x in ("entry","A","entry","")))
        self.assertIsNone(source.title_names("unrelated",rows))
        with self.assertRaises(ValueError):
            source.title_names("scene_title",rows+[{"sceneName":"Scene_title","assetNames":[]}])
        with self.assertRaises(ValueError):
            source.title_names("scene_title",[{"sceneName":"scene_title","assetNames":None}])

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_original_preload_shape_preserves_present_array_and_fresh_empty_miss(self):
        fixture=source.emit("fixture_title",((0x020003b2,tuple(map(source.units,("A","B","A")))),
                                              (0x020003af,None))).decode("ascii")+r"""
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
static _Alignas(8) unsigned char arena[8192];
static CupTitlePreloadNames state;
static uint32_t word(const unsigned char *p) {
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint16_t wrong[]={0x46u};
    unsigned char *key=cup_rt_intern_string(cup_original_title_preload_catalog.scene.units,
                                             cup_original_title_preload_catalog.scene.length);
    unsigned char *bad=cup_rt_intern_string(wrong,1u), *a=0,*b=0,*miss1=0,*miss2=0;
    uint32_t count=99u;
    if (!key || !bad || cup_title_preload_names_lookup(&state,0x020003b2,key,&a) ||
        !cup_title_preload_names_open(&state,&cup_original_title_preload_catalog) ||
        cup_title_preload_names_open(&state,&cup_original_title_preload_catalog) ||
        cup_title_preload_names_lookup(&state,0x020003b2,bad,&a) || a ||
        cup_title_preload_names_lookup(&state,0x020003b3,key,&a) || a) return 2;
    if (!cup_title_preload_names_lookup(&state,0x020003b2,key,&a) ||
        !cup_title_preload_names_lookup(&state,0x020003b2,key,&b) || a!=b ||
        !cup_rt_read_mapped_array_count(a,CUP_START_PRELOAD_NAMES,4u,0u,&count) || count!=3u) return 3;
    const unsigned char *strings[3];
    for (uint32_t i=0;i<3u;++i) {
        const unsigned char *slot=cup_rt_array_reference_slot(a,CUP_START_PRELOAD_NAMES,i);
        uint16_t unit=0;
        if (!slot) return 4;
        strings[i]=(const unsigned char *)(uintptr_t)word(slot);
        if (!cup_rt_string_char_at(strings[i],0,&unit) || unit!=(i==1u?'B':'A')) return 4;
    }
    if (strings[0]==strings[2] ||
        !cup_title_preload_names_lookup(&state,0x020003af,key,&miss1) ||
        !cup_title_preload_names_lookup(&state,0x020003af,key,&miss2) || miss1==miss2 ||
        !cup_rt_read_mapped_array_count(miss1,CUP_START_PRELOAD_NAMES,4u,0u,&count) || count ||
        !cup_rt_bind_arena(arena,sizeof arena) || cup_title_preload_names_lookup(&state,0x020003b2,key,&a)) return 5;
    return 0;
}
"""
        run_private_arm11(fixture,os.environ["ARM11_CC"],extra_sources=(
            "cuphead_title_preload_names.c","cuphead_managed_string.c"))
