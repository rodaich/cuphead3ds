import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from .cuphead_title_update import source


NATIVE=Path(__file__).with_name("native")
FIXTURE=r'''
#include <assert.h>
#include <stdint.h>
#include "cuphead_title_update.h"
#include "cuphead_unity_objects.h"

static unsigned char screen[64],other,names[2];
static uint32_t generation=9;
static int32_t state;
static int get_calls,update_calls,mode;

uint32_t cup_rt_generation(void) { return generation; }
uint32_t cup_rt_typeof(const unsigned char *p) { return p==screen?CUP_START_SCREEN_TAG:0; }

int cup_rt_matches_payload(const unsigned char *p,uint32_t tag,uint32_t size)
{
    return p==screen && tag==CUP_START_SCREEN_TAG && size==sizeof screen;
}

int cup_u_set_behaviour_enabled_scoped(unsigned char *p,uint32_t tag,uint32_t enabled,
                                       CupBehaviourLifecycle call,void *context)
{
    return p==screen && tag==CUP_START_SCREEN_TAG && enabled<=1 && call(context,p,enabled);
}

unsigned char *cup_rt_intern_string(const uint16_t *units,uint32_t size)
{
    const char *want=size==16?"ui_playerconfirm":"level_select";
    for (uint32_t i=0;i<size;++i) assert(want[i] && (unsigned char)want[i]==units[i]);
    assert(!want[size]);
    return names+(size==16?0:1);
}

static int events,refuse;
static int play(void *context,unsigned char *name)
{
    assert(context==&events && (events==0 || events==1) && name==names+events);
    return ++events!=refuse;
}
static int load(void *context,int32_t a,int32_t b,int32_t c,int32_t d,unsigned char *e)
{
    assert(context==&events && events==2 && a==2 && b==0 && c==1 && d==0 && !e);
    return ++events!=refuse;
}
static int disable(void *context,unsigned char *r,uint32_t enabled)
{
    assert(context==&events && events==3 && r==screen && enabled==0);
    return ++events!=refuse;
}

static int get(void *context,unsigned char *r,int32_t *out)
{
    assert(context==&state && r==screen);
    ++get_calls;
    *out=state;
    if (mode==2) ++generation;
    return mode!=1;
}

static int update(void *context,unsigned char *r)
{
    assert(context==&state && r==screen && state==2);
    ++update_calls;
    if (mode==4) ++generation;
    return mode!=3;
}

int main(void)
{
    CupTitleUpdateCalls calls={&state,get,update};
    assert(!cup_aot_title_update_original(&calls,&other) && !get_calls && !update_calls);
    const int32_t states[]={INT32_MIN,-1,0,1,2,3,INT32_MAX};
    for (unsigned i=0;i<sizeof states/sizeof *states;++i) {
        state=states[i];
        assert(cup_aot_title_update_original(&calls,screen));
    }
    assert(get_calls==7 && update_calls==1);
    state=2;
    for (mode=1;mode<=4;++mode) assert(!cup_aot_title_update_original(&calls,screen));
    assert(get_calls==11 && update_calls==3);

    CupTitleScreenServices services={&events,play,load,disable};
    CupTitleUpdateCalls real={&services,cup_aot_title_update_read_state,cup_aot_title_update_screen};
    int32_t observed=123;
    assert(!cup_aot_title_update_read_state(0,&other,&observed) && observed==123);
    screen[35]=128;
    assert(cup_aot_title_update_read_state(0,screen,&observed) && observed==INT32_MIN);
    assert(cup_aot_title_update_original(&real,screen) && events==0);
    screen[35]=0;
    screen[32]=2;
    assert(cup_aot_title_update_original(&real,screen) && events==0);
    assert(!cup_aot_title_on_player_joined(&other,INT32_MIN) && screen[60]==0);
    assert(cup_aot_title_on_player_joined(screen,INT32_MIN) && screen[60]==1);
    assert(cup_aot_title_set_enabled(0,screen,0) && !cup_aot_title_set_enabled(0,&other,0));
    assert(!cup_aot_title_set_enabled(0,screen,2));
    assert(cup_aot_title_on_player_joined(screen,INT32_MAX) && screen[60]==1);
    screen[60]=255;
    assert(!cup_aot_title_update_screen(0,screen) && events==0);
    assert(cup_aot_title_update_original(&real,screen) && events==4);
    for (refuse=1;refuse<=4;++refuse) {
        events=0;
        assert(!cup_aot_title_update_original(&real,screen) && events==refuse);
    }
    return 0;
}
'''


class TitleUpdateTest(unittest.TestCase):
    def test_wrong_image_rejected_before_emission(self):
        with TemporaryDirectory() as path:
            not_original=Path(path)/"Other.dll"
            not_original.write_bytes(b"no")
            with self.assertRaisesRegex(ValueError,"title_update_original_image"):
                source(not_original)

    @unittest.skipUnless(os.environ.get("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),"requires private original DLL")
    def test_dispatch_from_actual_assembly(self):
        cc=shutil.which("cc")
        if not cc or os.name=="nt":
            self.skipTest("requires a host C compiler")
        unit=source(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"])
        with TemporaryDirectory() as path:
            directory=Path(path)
            generated=directory/"title-update.c"
            generated.write_text(unit,encoding="ascii")
            fixture=directory/"fixture.c"
            fixture.write_text(FIXTURE,encoding="ascii")
            exe=directory/"fixture"
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-fsanitize=undefined",
                            "-I",str(NATIVE),str(generated),str(fixture),"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    @unittest.skipUnless(os.environ.get("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and os.environ.get("ARM11_CC"),
                         "requires private original DLL and ARM11 compiler")
    def test_dispatch_on_arm11(self):
        from .cuphead_player_template_native import run_private_arm11

        unit=source(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"])
        # Keep the runtime callbacks under fixture-local symbols so the
        # ARM11 harness may still link the real arena without collisions.
        prelude=r'''
#define cup_rt_generation fixture_generation
#define cup_rt_typeof fixture_typeof
#define cup_rt_matches_payload fixture_matches_payload
#define cup_rt_intern_string fixture_intern_string
#define cup_u_set_behaviour_enabled_scoped fixture_set_behaviour_enabled_scoped
#define assert(x) do { if (!(x)) __builtin_trap(); } while (0)
'''
        run_private_arm11(prelude+unit+FIXTURE.replace("#include <assert.h>",""),os.environ["ARM11_CC"])


    @unittest.skipUnless(os.environ.get("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and os.environ.get("ARM11_CC"),
                         "requires private original DLL and ARM11 compiler")
    def test_join_and_disable_on_registered_arm11_behaviour(self):
        from .cuphead_player_template_native import run_private_arm11

        unit=source(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"])
        harness=r'''
#include "cuphead_unity_create.h"
static _Alignas(8) unsigned char arena[2048];
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *t=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *screen=cup_rt_new(CUP_START_SCREEN_TAG,64);
    if (!owner || !t || !screen) return 2;
    const CupTransformPoseWords identity={{0,0,0},{0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}};
    const CupPrefabOwnerBoot root={owner,t,UINT32_MAX,1,CUP_U_TRANSFORM_PLAIN,0,&identity};
    const CupPrefabComponentBoot rows[]={{t,0},{screen,0}};
    const CupAuthoredBehaviour header={screen,CUP_START_SCREEN_TAG,1};
    if (!cup_u_register_prefab_structure(&root,1,rows,2) ||
        !cup_u_publish_monobehaviour_provenance(screen) ||
        !cup_u_restore_authored_behaviour_batch(g,&header,1)) return 3;
    uint32_t enabled=2;
    if (!cup_u_read_current_behaviour_enabled(screen,&enabled) || enabled!=1 ||
        !cup_aot_title_on_player_joined(screen,-1) || screen[60]!=1 ||
        !cup_aot_title_set_enabled(0,screen,0) ||
        !cup_u_read_current_behaviour_enabled(screen,&enabled) || enabled!=0 ||
        !cup_aot_title_set_enabled(0,screen,0)) return 4;
    if (!cup_u_finalize_destroy(screen) || cup_aot_title_set_enabled(0,screen,1)) return 5;
    return 0;
}
'''
        run_private_arm11(unit+harness,os.environ["ARM11_CC"],
                          extra_sources=("cuphead_managed_string.c","cuphead_unity_create.c"))
