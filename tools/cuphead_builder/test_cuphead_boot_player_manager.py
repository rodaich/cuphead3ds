import os
from pathlib import Path
import unittest

from tools.cuphead_builder import cuphead_boot_player_manager as m
from tools.cuphead_builder.cuphead_arm11_aot import read_methods
from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11


FIXTURE=r"""
static _Alignas(8) unsigned char arena[2048];
static unsigned char *helpers[2],*mapped;
static uint32_t calls, fail_second;
static CupPlayerManagerAwake service;

static int players(void *ctx,unsigned char **out)
{
    unsigned char *actors=0,*actor=(void *)1;
    uint32_t mp=1, key=calls/2u;
    if (ctx!=&calls || calls>=4u || (calls&1u) ||
        cup_aot_player_manager_awake(&service) ||
        !cup_aot_player_manager_awake_multiplayer(&mp) || mp ||
        !cup_u_read_player_manager_players(&actors) ||
        !cup_u_player_manager_players_get(actors,key,&actor) || actor ||
        cup_aot_player_manager_awake_input(key,&actor)) return 0;
    *out=helpers[key];
    ++calls;
    return 1;
}
static int get_player(void *ctx,unsigned char *helper,uint32_t id,unsigned char **out)
{
    if (ctx!=&calls || calls!=2u*id+1u || helper!=helpers[id]) return 0;
    ++calls;
    if (fail_second && id==1u) return 0;
    *out=id==0 ? mapped : 0;
    return 1;
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    helpers[0]=cup_rt_new(0x02000003u,4);
    helpers[1]=cup_rt_new(0x02000003u,4);
    mapped=cup_rt_new(CUP_REWIRED_PLAYER_TAG,4);
    if (!helpers[0] || !helpers[1] || !mapped) return 2;
    service=(CupPlayerManagerAwake){&calls,0x02000003u,players,get_player};
    unsigned char *p=0;
    if (!cup_aot_player_manager_awake(&service) || calls!=4u ||
        !cup_aot_player_manager_awake_committed(cup_rt_generation()) ||
        !cup_aot_player_manager_awake_input(0,&p) || p!=mapped ||
        !cup_aot_player_manager_awake_input(1,&p) || p) return 3;
    calls=0; fail_second=1;
    if (cup_aot_player_manager_awake(&service) || calls!=4u ||
        cup_aot_player_manager_awake_committed(cup_rt_generation()) ||
        !cup_aot_player_manager_awake_input(0,&p) || p!=mapped ||
        cup_aot_player_manager_awake_input(1,&p) || p!=mapped) return 4;
    if (!cup_rt_bind_arena(arena,sizeof arena) || cup_aot_player_manager_awake_input(0,&p)) return 5;
    return 0;
}
"""


class BootPlayerManagerTests(unittest.TestCase):
    def test_exact_awake_order_and_partial_rewired_failure(self):
        root=os.environ.get("CUPHEAD_PRIVATE_AUDIT")
        if not root:
            self.skipTest("requires authorized original audit")
        folder=Path(root)
        file=next(p for p in (folder/"CUPHEAD-MANAGED-METHODS.jsonl",folder/"methods.jsonl") if p.is_file())
        game=read_methods(file,m.GAME)
        source=m.emit(game)
        compiler=os.environ.get("ARM11_CC")
        if compiler:
            run_private_arm11(source+FIXTURE,compiler,extra_sources=("cuphead_player_manager_players.c",))
