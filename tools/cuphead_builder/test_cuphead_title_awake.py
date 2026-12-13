"""Original title Awake call order with an explicit ARM11 dependency fixture."""
import os
from pathlib import Path
import unittest

from tools.cuphead_builder import cuphead_original_clock as clock, cuphead_title_awake as m
from tools.cuphead_builder.cuphead_arm11_aot import read_methods
from tools.cuphead_builder.cuphead_collision_layout import Metadata
from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
from tools.cuphead_builder.cuphead_stage_index import data_directory


FIXTURE=r"""
static _Alignas(8) unsigned char arena[24576];
static CupTitleAwake call;
static CupBootFullInit boot;
static CupTitleAwakeServices api;
static unsigned char *self,*clock_event;
static uint32_t notifications;
static uint32_t step,refuse;
static const uint16_t version_units[]={49,46,50,0xd83c,0xdfb5};
static const uint16_t original_prefix[]={@PREFIX@};
enum { PREFIX_COUNT=sizeof original_prefix/sizeof *original_prefix };
enum { VERSION_COUNT=sizeof version_units/sizeof *version_units };

static int order(const CupSceneComponentRow *rows,uint32_t n,uint32_t *slots,void *ctx)
{
    (void)rows; (void)n; (void)slots; (void)ctx;
    return 0;
}
static int version(void *ctx,unsigned char **out)
{
    uint32_t gui=1;
    if (ctx!=&call || step++!=0 || !cup_u_read_monobehaviour_use_gui_layout(self,&gui) || gui ||
        cup_aot_title_awake(&call,self,&api)) return 0;
    return (*out=cup_rt_intern_string(version_units,VERSION_COUNT))!=0;
}
static int log_message(void *ctx,unsigned char *text)
{
    uint16_t received[PREFIX_COUNT+VERSION_COUNT];
    if (ctx!=&call || step++!=1 ||
        !cup_rt_copy_string_units(text,received,PREFIX_COUNT+VERSION_COUNT)) return 0;
    for (uint32_t i=0;i<PREFIX_COUNT;++i)
        if (received[i]!=original_prefix[i]) return 0;
    for (uint32_t i=0;i<VERSION_COUNT;++i)
        if (received[i+PREFIX_COUNT]!=version_units[i]) return 0;
    return !refuse;
}
int cup_boot_full_init_original(void *ctx)
{
    return ctx==&boot && step++==2;
}
static int time_changed(void *ctx,unsigned char *event)
{
    uint32_t paused=0,global=0,layer=0;
    if (ctx!=&call || event!=clock_event || step!=3 || self[@SLOT@]!=1 ||
        !cup_u_pause_state_read(&paused) || paused!=1 ||
        !cup_aot_clock_read_global(&global) || global!=0x3f800000u ||
        !cup_aot_clock_read_layer(keys[0],&layer) || layer!=0x3f800000u)
        return 0;
    if (++notifications==2) ++step;
    return notifications<=2;
}
static int game(void *ctx,uint32_t value)
{
    uint32_t paused=1;
    return ctx==&call && step++==4 && !value && self[@SLOT@]==0 &&
           cup_u_pause_state_read(&paused) && paused==0;
}
static int players(void *ctx)
{
    return ctx==&call && step++==5;
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *tr=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    self=cup_rt_new(0x020009b2u,@SIZE@u);
    if (!go || !tr || !self || !cup_u_register(go,go) || !cup_u_register(tr,go) ||
        !cup_u_register(self,go) || !cup_u_publish_monobehaviour_provenance(self) ||
        !cup_u_publish_transform_parent(tr,0,CUP_NATIVE_TRANSFORM) ||
        !cup_u_publish_gameobject_active_self(go,0) || !cup_u_set_monobehaviour_use_gui_layout(self,1)) return 2;
    for (uint32_t i=0;i<@SIZE@u;++i) self[i]=1;
    api.context=&call;
    api.boot=&boot;
    api.get_version=version;
    api.debug_log=log_message;
    api.store_in_game=game;
    api.reset_players=players;
    if (cup_aot_title_awake(&call,self,&api)) return 3;
    const CupSceneMembershipComponent parts[]={{tr,tr,0},{self,tr,0}};
    const CupSceneWorldRoot root={tr,parts,2};
    if (!cup_u_scene_membership_publish_world(g,&root,1,order,0) ||
        cup_aot_title_awake(&call,self,&api) || step || call.owner ||
        !cup_u_publish_gameobject_active_self(go,1) ||
        !cup_u_pause_state_publish_initialized(g) || !cup_u_pause_state_write(0x2109c9u,1)) return 4;
    unsigned char *clock_delta=cup_rt_new(0x020003f2u,4);
    clock_event=cup_rt_new(0x02000b26u,12);
    if (!cup_aot_clock_publish(g,clock_delta,clock_event,time_changed,&call)) return 7;
    refuse=@REFUSE@u;
    if (cup_aot_title_awake(&call,self,&api)==(int)refuse || call.owner!=&call ||
        call.receiver!=self || call.generation!=g || call.finished==refuse ||
        cup_aot_title_awake(&call,self,&api) || step!=(refuse?2u:6u) ||
        notifications!=(refuse?0u:2u)) return 5;
    for (uint32_t i=0;i<@SIZE@u;++i)
        if (self[i]!=(refuse || i!=@SLOT@u)) return 6;
    return 0;
}
"""


class TitleAwakeTests(unittest.TestCase):
    def test_rejects_unverified_generated_payload_shape(self):
        for p in (None,m.AwakePlan(0,0,(3,)),m.AwakePlan(8,8,(3,)),
                  m.AwakePlan(8,1,()),m.AwakePlan(8,1,(0x10000,))):
            with self.subTest(p=p), self.assertRaisesRegex(ValueError,"title_awake_original_contract"):
                m.emit(p)

    def test_original_title_awake_arm11(self):
        audit,cc=os.getenv("CUPHEAD_PRIVATE_AUDIT"),os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("requires authorized audit and ARM11 toolchain")
        root=Path(audit)
        methods=read_methods(next(p for p in (root/"CUPHEAD-MANAGED-METHODS.jsonl",root/"methods.jsonl")
                                  if p.is_file()),m.GAME)
        original=os.getenv("CUPHEAD_ORIGINAL_INSTALL")
        if original:
            md=Metadata(data_directory(Path(original))/"Managed"/m.GAME)
            try:
                plan=m.prove(md,methods)
                keys=clock.prove(md,methods)
            finally:
                md.close()
        else:
            m.verify(methods)
            literal=methods[m.AWAKE]["instructions"][2]["operand"]["value"]
            clock.verify(methods)
            keys=(1,4,7,19)
            plan=m._plan(methods,96,53,literal)  # Controlled storage only; not the original layout.
        bad=dict(methods)
        bad[m.AWAKE]=dict(methods[m.AWAKE],signature_hex="000001")
        with self.assertRaisesRegex(ValueError,"title_awake_original_contract"):
            m.verify(bad)
        common=FIXTURE.replace("@SIZE@",str(plan.size)).replace("@SLOT@",str(plan.slot)).replace(
            "@PREFIX@",",".join(str(x) for x in plan.prefix))
        for mode in (0,1):
            with self.subTest(refused_log=bool(mode)):
                run_private_arm11(clock.emit(keys)+m.emit(plan)+common.replace("@REFUSE@",str(mode)),cc,
                                  extra_sources=("cuphead_scene_membership.c","cuphead_pause_state.c",
                                                 "cuphead_managed_string.c","cuphead_clock_action_list.c"))
