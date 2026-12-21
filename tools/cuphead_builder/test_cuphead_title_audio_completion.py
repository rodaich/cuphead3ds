import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from .cuphead_title_audio_completion import source

NATIVE=Path(__file__).with_name("native")
FIXTURE=r'''
#include "cuphead_arena_fresh_internal.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
#include "cuphead_start_preload.h"
#include "cuphead_title_audio_clip_type.h"
#include "cuphead_title_audio_completion.h"

static _Alignas(8) unsigned char arena[2048];
static unsigned char *loader,*key,*option,*clip;
static unsigned char operation,delegate;
static unsigned mode,used;
static char order[32];

static int emit(char c)
{
    if (used>=sizeof order) return 0;
    order[used++]=c;
    return 1;
}
static int admit(void *context,unsigned char *l,unsigned char *k,unsigned char *c,unsigned char *o)
{ return context==&used && l==loader && k==key && c==clip && o==option && emit('a') && mode!=1; }
static int cache(void *context,unsigned char *l,unsigned char *k,unsigned char *c,unsigned char *o)
{ return context==&used && l==loader && k==key && c==clip && o==option && emit('c') && mode!=2; }
static int op(void *context,unsigned char *l,unsigned char *k,unsigned char **out)
{
    *out=&operation;
    return context==&used && l==loader && k==key && emit('o');
}
static int begin(void *context,unsigned char *r,uint32_t cursor[4])
{
    cursor[0]=0;
    return context==&used && r==&operation && emit('b');
}
static int next(void *context,uint32_t cursor[4],uint32_t *out)
{
    ++cursor[0];
    *out=cursor[0]<4u;
    return context==&used && emit('n') && !(mode==4 && cursor[0]==3u);
}
static int current(void *context,const uint32_t cursor[4],unsigned char **out)
{
    *out=cursor[0]==2u?0:&delegate;
    return context==&used && emit('v');
}
static int invoke(void *context,unsigned char *d,unsigned char *c)
{ return context==&used && d==&delegate && c==clip && emit('i') && mode!=3; }
static int dispose(void *context,uint32_t cursor[4])
{ return context==&used && cursor[0] && emit('d') && mode!=5; }
static int remove_op(void *context,unsigned char *l,unsigned char *k)
{ return context==&used && l==loader && k==key && emit('r'); }

int main(void)
{
    const uint16_t units[]={'m','u','s'};
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    loader=cup_rt_new(0x020003afu,4);
    clip=cup_rt_new(CUP_TITLE_AUDIO_CLIP_HANDLE,12);
    option=cup_rt_new(CUP_START_ASSET_OPTION,8);
    key=cup_rt_intern_string(units,3);
    if (!loader || !clip || !option || !key) return 2;
    const CupTitleAudioCompletion c={&used,admit,cache,op,begin,next,current,invoke,dispose,remove_op};
    const char *wanted[]={"acobnvinvnvindr","a","ac","acobnvid","acobnvinvnd","acobnvinvnvind"};
    for (mode=0;mode<6u;++mode) {
        used=0;
        if (cup_aot_title_audio_complete(&c,loader,key,option,clip)!=(mode==0)) return 3+mode;
        unsigned i=0;
        for (const char *x=wanted[mode];*x;++x) {
            if (*x==' ') continue;
            if (i>=used || order[i++]!=*x) return 10+mode;
        }
        if (i!=used) return 17+mode;
    }
    used=0;
    option[0]=1;
    if (cup_aot_title_audio_complete(&c,loader,key,option,clip) || used) return 23;
    return 0;
}
'''


class TitleAudioCompletionTests(unittest.TestCase):
    @unittest.skipUnless(os.environ.get("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),"requires private original DLL")
    def test_original_callback_order_and_finally(self):
        cc=shutil.which("cc")
        if os.name=="nt" or not cc:
            self.skipTest("requires host C compiler")
        unit=source(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"])
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            fixture=d/"fixture.c"
            fixture.write_text(unit+FIXTURE,encoding="ascii")
            exe=d/"fixture"
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-fsanitize=undefined",
                "-I",str(NATIVE),str(fixture),str(NATIVE/"cuphead_object_arena.c"),
                str(NATIVE/"cuphead_managed_string.c"),"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
