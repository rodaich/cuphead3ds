"""A selected hardware digit reaches the checked original-compatible frame."""
import os
import unittest
from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11


class ThreeDsRewiredDigitalTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_direct_digital_profile_preserves_edges_and_rejects_missing_mapping(self):
        run_private_arm11(r"""
#include "cuphead_3ds_rewired_digital.h"
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char arena[1024];
static const uint32_t ids[]={2u,3u};
static const Cup3dsDigitalAction actions[]={{2u,1u},{3u,2u}},invalid[]={{2u,1u},{3u,3u}};
static unsigned calls;
static int check(void *player,uint32_t frame) {
    uint32_t held,down,up;
    ++calls;
    return frame==7u && cup_rt_rewired_get_button(player,2,CUP_REWIRED_BUTTON_HELD,&held) && held==1 &&
        cup_rt_rewired_get_button(player,2,CUP_REWIRED_BUTTON_DOWN,&down) && down==1 &&
        cup_rt_rewired_get_button(player,3,CUP_REWIRED_BUTTON_UP,&up) && up==1;
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    uint32_t g=cup_rt_generation();
    unsigned char *player=cup_rt_new(CUP_REWIRED_PLAYER_TAG,4);
    const CupRewiredButtonProfile p={player,ids,2};
    const Cup3dsHidSample sample={g,7,1,1,2,91,-102};
    if (!player || !cup_rewired_buttons_bind(g,&p,1) ||
        cup_3ds_rewired_digital_step(&sample,&p,invalid,2,check,player) ||
        cup_3ds_rewired_digital_step(&sample,&p,actions,1,check,player) || calls)
        return 2;
    if (!cup_3ds_rewired_digital_step(&sample,&p,actions,2,check,player) ||
        cup_3ds_rewired_digital_step(&sample,&p,actions,2,check,player) || calls!=1)
        return 3;
    return 0;
}
""",os.environ["ARM11_CC"],extra_sources=("cuphead_3ds_rewired_digital.c","cuphead_rewired_buttons.c"))
