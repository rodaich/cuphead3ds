"""Run original CupheadTime reset semantics on ARM11."""
import os
from pathlib import Path
import unittest

from tools.cuphead_builder import cuphead_original_clock as m
from tools.cuphead_builder.cuphead_arm11_aot import read_methods
from tools.cuphead_builder.cuphead_collision_layout import Metadata
from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
from tools.cuphead_builder.cuphead_stage_index import data_directory


FIXTURE=r"""
static _Alignas(8) unsigned char clock_arena[4096],other_arena[4096];
static unsigned char *expected_event;
static uint32_t calls,phase;
static int record(void *opaque,unsigned char *event)
{
    uint32_t global=0,value=0;
    if (opaque!=&calls || event!=expected_event || !cup_aot_clock_read_global(&global) ||
        !cup_aot_clock_read_layer(keys[2],&value)) return 0;
    ++calls;
    switch (phase) {
    case 1:
        return calls==4 && global==ONE && value==0xc0000000u;
    case 2:
        if (calls==5) return global==ONE && value==0xc0000000u;
        return calls==6 && global==ONE && value==ONE;
    case 3:
        /* Rebinding from the callback must prevent final writes/dispatch. */
        return cup_rt_bind_arena(other_arena,sizeof other_arena);
    default:
        return 1;
    }
}
int main(void)
{
    if (!cup_rt_bind_arena(clock_arena,sizeof clock_arena)) return 1;
    const uint32_t g=cup_rt_generation();
    uint32_t w=0xdeadcafeu;
    unsigned char *event=cup_rt_new(0x02000b26u,12),*delta=cup_rt_new(0x020003f2u,4),*out=0;
    if (cup_aot_clock_read_global(&w) || w!=0xdeadcafeu || cup_aot_clock_reset() ||
        cup_aot_clock_publish(g,delta,delta,record,&calls) || calls) return 2;
    expected_event=event;
    if (!cup_aot_clock_publish(g,delta,event,record,&calls) ||
        cup_aot_clock_publish(g,delta,event,record,&calls) ||
        !cup_aot_clock_read_event(&out) || out!=event ||
        !cup_aot_clock_read_delta(&out) || out!=delta ||
        !cup_aot_clock_read_global(&w) || w!=ONE || calls) return 3;
    if (cup_aot_clock_set_layer(-1,2u) || cup_aot_clock_read_layer(-1,&w) || w!=ONE ||
        !cup_aot_clock_set_global(0x80000000u) || !cup_aot_clock_read_global(&w) || w!=0x80000000u ||
        !cup_aot_clock_set_global(0x7fc00123u) || !cup_aot_clock_read_global(&w) || w!=0x7fc00123u ||
        !cup_aot_clock_set_layer(keys[2],0xc0000000u) || calls!=3) return 4;
    phase=1;
    if (!cup_aot_clock_set_global(0x7f800000u) || calls!=4) return 5;
    phase=2;
    if (!cup_aot_clock_reset() || calls!=6) return 6;
    for (uint32_t i=0;i<4;++i)
        if (!cup_aot_clock_read_layer(keys[i],&w) || w!=ONE) return 7;
    phase=3;
    return cup_aot_clock_reset() || calls!=7 || cup_aot_clock_read_global(&w) ? 8 : 0;
}
"""


class OriginalClockTests(unittest.TestCase):
    def test_refuses_unknown_or_unordered_enum(self):
        for keys in ((),(0,1,1,2),(0,3,2,4),(-1,0,1,2),(0,1,2,0x80000000)):
            with self.assertRaisesRegex(ValueError,"original_clock_contract"):
                m.emit(keys)

    def test_original_clock_reset_arm11(self):
        audit,cc=os.getenv("CUPHEAD_PRIVATE_AUDIT"),os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("requires private audit and ARM11")
        root=Path(audit)
        game=read_methods(next(p for p in (root/"CUPHEAD-MANAGED-METHODS.jsonl",root/"methods.jsonl")
                               if p.is_file()),m.GAME)
        if original:=os.getenv("CUPHEAD_ORIGINAL_INSTALL"):
            md=Metadata(data_directory(original)/"Managed"/m.GAME)
            try:
                keys=m.prove(md,game)
            finally:
                md.close()
        else:
            m.verify(game)
            keys=(1,4,7,19)  # Noncontiguous synthetic values only for local ABI execution.
        run_private_arm11(m.emit(keys)+FIXTURE,cc)
