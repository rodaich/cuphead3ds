import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from .cuphead_title_audio_operations import source

NATIVE=Path(__file__).with_name("native")
FIXTURE=r'''
#include "cuphead_title_audio_operations.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char arena[4096];
static const uint16_t t[]={'t'}, a[]={'a'};
static const CupAuthoredPreloadString tracks[]={{a,1},{a,1}};
static const CupTitlePreloadCatalog catalog={{t,1},{{0x020003b2u,0,0,0},{0x020003afu,1,2,tracks}}};

int main(void)
{
    CupTitlePreloadNames names={0};
    CupTitleAudioOperations s={0};
    if (!cup_rt_bind_arena(arena,sizeof arena) || !cup_title_preload_names_open(&names,&catalog)) return 1;
    const uint32_t ctag=0x02ffffd1,htag=0x02ffffd2;
    unsigned char *loader=cup_rt_new(0x020003af,20),*coroutine=cup_rt_new(ctag,4),*handler=cup_rt_new(htag,4);
    unsigned char *array=0,*scene=cup_rt_intern_string(t,1);
    if (!loader || !coroutine || !handler || !cup_title_preload_names_lookup(&names,0x020003afu,scene,&array) ||
        !cup_aot_title_audio_operations_initialize(&s,loader,&names,ctag,htag)) return 2;
    unsigned char *key[2];
    for (unsigned i=0;i<2;++i) {
        const unsigned char *p=cup_rt_array_reference_slot(array,CUP_START_PRELOAD_NAMES,i);
        if (!p) return 3;
        key[i]=(unsigned char *)(uintptr_t)((uint32_t)p[0]|(uint32_t)p[1]<<8|
                                          (uint32_t)p[2]<<16|(uint32_t)p[3]<<24);
    }
    unsigned char *op=0,*repeat=0,*ref=0;
    if (!key[0] || !key[1] || key[0]==key[1] ||
        !cup_aot_title_audio_operation_reserve(&s,key[0],&op) || !op ||
        cup_aot_title_audio_operation_reserve(&s,key[1],&repeat) || repeat ||
        !cup_aot_title_audio_operation_get(&s,loader,key[1],&repeat) || repeat!=op ||
        cup_aot_title_audio_operation_subscribe(&s,op,handler) ||
        cup_aot_title_audio_operation_attach(&s,op,handler) ||
        !cup_aot_title_audio_operation_attach(&s,op,coroutine) ||
        !cup_aot_title_audio_operation_coroutine(&s,op,&ref) || ref!=coroutine ||
        cup_aot_title_audio_operation_attach(&s,op,coroutine) ||
        !cup_aot_title_audio_operation_subscribe(&s,op,0) ||
        cup_aot_title_audio_operation_subscribe(&s,op,coroutine) ||
        !cup_aot_title_audio_operation_subscribe(&s,op,handler)) return 4;
    uint32_t cursor[4],more=7;
    if (!cup_aot_title_audio_operation_handlers(&s,op,cursor) ||
        !cup_aot_title_audio_operation_next(&s,cursor,&more) || more!=1 ||
        !cup_aot_title_audio_operation_current(&s,cursor,&ref) || ref ||
        !cup_aot_title_audio_operation_next(&s,cursor,&more) || more!=1 ||
        !cup_aot_title_audio_operation_current(&s,cursor,&ref) || ref!=handler ||
        !cup_aot_title_audio_operation_next(&s,cursor,&more) || more!=0 ||
        !cup_aot_title_audio_operation_current(&s,cursor,&ref) || ref!=handler ||
        !cup_aot_title_audio_operation_dispose(&s,cursor) ||
        cup_aot_title_audio_operation_next(&s,cursor,&more)) return 5;
    if (!cup_aot_title_audio_operation_handlers(&s,op,cursor) ||
        !cup_aot_title_audio_operation_subscribe(&s,op,0) ||
        cup_aot_title_audio_operation_next(&s,cursor,&more) ||
        !cup_aot_title_audio_operation_dispose(&s,cursor) ||
        !cup_aot_title_audio_operation_remove(&s,loader,key[1]) ||
        cup_aot_title_audio_operation_get(&s,loader,key[0],&repeat) ||
        !cup_aot_title_audio_operation_reserve(&s,key[1],&repeat) || repeat==op ||
        cup_aot_title_audio_operation_coroutine(&s,op,&ref)) return 6;
    return 0;
}
'''


class TitleAudioOperationsTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),"requires private original DLL")
    def test_deduplicated_request_versioned_callback_order(self):
        cc=shutil.which("cc")
        if os.name=="nt" or not cc:
            self.skipTest("requires host C compiler with a low address arena")
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            fixture=d/"fixture.c"
            fixture.write_text(source(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"])+FIXTURE,encoding="ascii")
            exe=d/"fixture"
            subprocess.run([cc,"-no-pie","-std=c11","-Wall","-Wextra","-Werror","-fsanitize=undefined",
                            "-I",str(NATIVE),str(fixture),
                            *(str(NATIVE/f"cuphead_{n}.c") for n in ("object_arena","managed_string",
                                "title_preload_names")),"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
