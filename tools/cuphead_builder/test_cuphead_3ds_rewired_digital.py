"""A generation-bound hardware map supplies the original-compatible frame."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11

UNITS=("cuphead_3ds_rewired_digital.c","cuphead_rewired_buttons.c")
FIXTURE=r"""
#include "cuphead_3ds_rewired_digital.h"
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char arena[1024];
static const uint32_t ids[]={2u,0xfffffffdu};
static const Cup3dsDigitalAction actions[]={{2u,1u},{0xfffffffdu,2u}},invalid[]={{2u,1u},{0xfffffffdu,3u}};
static unsigned calls;
static int check(void *player,uint32_t frame) {
    uint32_t held,down,up;
    ++calls;
    return (frame==7u || frame==8u) && cup_rt_rewired_get_button(player,2,CUP_REWIRED_BUTTON_HELD,&held) && held==1 &&
        cup_rt_rewired_get_button(player,2,CUP_REWIRED_BUTTON_DOWN,&down) && down==1 &&
        cup_rt_rewired_get_button(player,0xfffffffdu,CUP_REWIRED_BUTTON_UP,&up) && up==1;
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    uint32_t g=cup_rt_generation();
    unsigned char *player=cup_rt_new(CUP_REWIRED_PLAYER_TAG,4);
    const CupRewiredButtonProfile p={player,ids,2};
    Cup3dsDigitalAction supplied[]={actions[0],actions[1]};
    Cup3dsHidSample sample={g,7,1,1,2,91,-102,0,0};
    if (!player || cup_3ds_rewired_digital_step(&sample,&p,actions,2,check,player) ||
        cup_3ds_rewired_digital_bind(g,&p,invalid,2) ||
        !cup_3ds_rewired_digital_bind(g,&p,supplied,2) ||
        cup_3ds_rewired_digital_step(&sample,&p,actions,1,check,player) || calls)
        return 2;
    supplied[0].physical_bit=4;
    if (cup_3ds_rewired_digital_bind(g,&p,supplied,2) ||
        cup_3ds_rewired_digital_step(&sample,&p,supplied,2,check,player) ||
        !cup_3ds_rewired_digital_step(&sample,&p,actions,2,check,player) ||
        cup_3ds_rewired_digital_step(&sample,&p,actions,2,check,player) || calls!=1)
        return 3;

    if (!cup_rt_unbind_arena(arena,g)) return 4;
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 4;
    sample.generation=cup_rt_generation();
    sample.frame=8;
    player=cup_rt_new(CUP_REWIRED_PLAYER_TAG,4);
    const CupRewiredButtonProfile next={player,ids,2};
    if (!player || sample.generation==g || cup_3ds_rewired_digital_step(&sample,&next,actions,2,check,player) ||
        !cup_3ds_rewired_digital_bind(sample.generation,&next,actions,2) ||
        !cup_3ds_rewired_digital_step(&sample,&next,actions,2,check,player) || calls!=2)
        return 5;
    return 0;
}
"""


class ThreeDsRewiredDigitalTests(unittest.TestCase):
    def test_host_digital_profile_is_immutable_per_generation(self):
        cc=shutil.which("cc")
        if os.name=="nt" or not cc:
            self.skipTest("requires host C compiler")
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/"fixture.c"
            exe=Path(d)/"fixture"
            source.write_text(FIXTURE,encoding="ascii")
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-fsanitize=undefined",
                            "-fno-sanitize-recover=undefined","-I",str(native),str(source),
                            *(str(native/name) for name in (*UNITS,"cuphead_object_arena.c")),
                            "-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_arm11_digital_profile_is_immutable_per_generation(self):
        run_private_arm11(FIXTURE,os.environ["ARM11_CC"],extra_sources=UNITS)
