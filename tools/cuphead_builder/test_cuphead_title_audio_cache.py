import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from .cuphead_title_audio_cache import source

NATIVE=Path(__file__).with_name("native")
FIXTURE=r'''
#include "cuphead_title_audio_cache.h"
#include "cuphead_title_audio_clip_type.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
static _Alignas(8) unsigned char arena[4096];
static const uint16_t t[]={'t'}, a[]={'a'}, b[]={'b'};
static const CupAuthoredPreloadString music[]={{a,1},{a,1},{b,1}};
static const CupTitlePreloadCatalog catalog={{t,1},
    {{0x020003b2u,0,0,0},{0x020003afu,1,3,music}}};

int main(void)
{
    CupTitlePreloadNames names={0};
    CupTitleAudioCache cache={0},different={0};
    if (!cup_rt_bind_arena(arena,sizeof arena) || !cup_title_preload_names_open(&names,&catalog)) return 1;
    unsigned char *loader=cup_rt_new(0x020003afu,20),*other=cup_rt_new(0x020003afu,20);
    unsigned char *clip=cup_rt_new(CUP_TITLE_AUDIO_CLIP_HANDLE,12),*option=cup_rt_new(CUP_START_ASSET_OPTION,8);
    unsigned char *decoy=cup_rt_new_serialized_string(a,1);
    if (!loader || !other || !clip || !option || !decoy || !cup_u_register(clip,clip) ||
        !cup_aot_title_audio_cache_initialize(&cache,loader,&names) ||
        cup_aot_title_audio_cache_initialize(&different,loader,&names)) return 2;

    unsigned char *array=0,*scene=cup_rt_intern_string(t,1);
    if (!cup_title_preload_names_lookup(&names,0x020003afu,scene,&array)) return 3;
    unsigned char *keys[3];
    for (unsigned i=0;i<3;++i) {
        const unsigned char *p=cup_rt_array_reference_slot(array,CUP_START_PRELOAD_NAMES,i);
        if (!p) return 4;
        keys[i]=(unsigned char *)(uintptr_t)((uint32_t)p[0]|(uint32_t)p[1]<<8|
                                           (uint32_t)p[2]<<16|(uint32_t)p[3]<<24);
    }
    if (!keys[0] || keys[0]==keys[1]) return 5;
    unsigned char *out=clip;
    uint32_t found=22;
    if (cup_aot_title_audio_cache_try_get(&cache,loader,decoy,&found,&out) || found!=22 || out!=clip ||
        !cup_aot_title_audio_cache_try_get(&cache,loader,keys[0],&found,&out) || found || out) return 6;
    if (!cup_aot_title_audio_cache_add(&cache,loader,keys[0],clip,option)) return 7;
    uint32_t water=cup_rt_allocation_checkpoint();
    if (cup_aot_title_audio_cache_add(&cache,loader,keys[1],clip,option) ||
        cup_rt_allocation_checkpoint()!=water ||
        !cup_aot_title_audio_cache_try_get(&cache,loader,keys[1],&found,&out) ||
        !found || out!=clip || cup_aot_title_audio_cache_try_get(&cache,other,keys[1],&found,&out)) return 8;
    if (!cup_u_finalize_destroy(clip) || !cup_u_equal(clip,0) ||
        !cup_aot_title_audio_cache_try_get(&cache,loader,keys[0],&found,&out) || !found || out!=clip ||
        cup_aot_title_audio_cache_add(&cache,loader,keys[2],clip,option)) return 9;
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        cup_aot_title_audio_cache_try_get(&cache,loader,keys[0],&found,&out)) return 10;
    return 0;
}
'''


class TitleAudioCacheTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),"requires private original DLL")
    def test_original_cache_retains_clr_reference_and_string_equality(self):
        cc=shutil.which("cc")
        if os.name=="nt" or not cc:
            self.skipTest("requires host C compiler with a low address arena")
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            c=root/"fixture.c"
            c.write_text(source(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"])+FIXTURE,encoding="ascii")
            exe=root/"fixture"
            subprocess.run([cc,"-no-pie","-std=c11","-Wall","-Wextra","-Werror","-fsanitize=undefined",
                            "-I",str(NATIVE),str(c),
                            *(str(NATIVE/f"cuphead_{n}.c") for n in ("object_arena","managed_string",
                                "title_preload_names","unity_objects")),"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
