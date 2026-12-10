import copy
import os
import shlex
import subprocess
import tempfile
from pathlib import Path
import unittest

from tools.cuphead_builder import cuphead_stats_level_events_proof as p
from tools.cuphead_builder import cuphead_arm11_aot as aot
from tools.cuphead_builder.cuphead_arm11_aot import read_methods
from tools.cuphead_builder.cuphead_collision_layout import Metadata
from tools.cuphead_builder.test_cuphead_player_camera_levelinit import audit
from tools.cuphead_builder import test_cuphead_fixed_time as arm_test


def veggies_layout_fixture():
    sha="f"*64
    base="0x02000491"
    def slot(event,off):
        return dict(owner="Level",owner_token=base,symbol="Level::"+event,
                    signature_hex="061209",object_size=40,offset=off)
    field_one,field_two="0x04001c23","0x04001c25"
    shape=dict(shape="class",raw_type_token="0x01000002",width=4)
    layout=dict(assembly_sha256=sha,authoritative_component={
                "abi":"cuphead-arm32-source-component-v1","assembly":p.GAME,
                "assembly_sha256":sha,"class":"VeggiesLevel","typedef_token":0x020002ed,
                "inherits_verified_engine_monobehaviour":True,"instance_payload_bytes":64},
                object_sizes={base:40,"0x020002ed":64},inherited_prefixes={"0x020002ed":base},
                external_types={"0x01000002":"System.Action"},
                fields={field_one:slot("OnWinEvent",12),field_two:slot("OnLoseEvent",20)},
                reference_slot_shapes={field_one:shape,field_two:shape})
    return sha,layout


class StatsLevelEventsProofTests(unittest.TestCase):
    def test_level_slots_require_proved_concrete_lineage_and_exact_distinct_fields(self):
        sha,layout=veggies_layout_fixture()
        field_two="0x04001c25"
        self.assertEqual(p.prove_veggies_event_slots(layout,sha),(0x020002ed,64,12,20))
        layout["fields"][field_two]["offset"]=12
        with self.assertRaisesRegex(p.StatsLevelEventsError,"slots_alias"):
            p.prove_veggies_event_slots(layout,sha)
        layout["fields"][field_two]["offset"]=20
        layout["external_types"]["0x01000002"]="Wrong.Action"
        with self.assertRaisesRegex(p.StatsLevelEventsError,"layout_scope"):
            p.prove_veggies_event_slots(layout,sha)

    @unittest.skipUnless(audit(),"requires authorized original method audit")
    def test_archived_original_attachment_cleanup_and_signed_scope(self):
        methods=read_methods(audit(),p.GAME)
        self.assertTrue(p.prove_archive(methods))
        altered=dict(methods)
        key=0x06000000|p.STATS_INIT
        changed=copy.deepcopy(methods[key])
        changed["instructions"][3]["operand"]["scope_assembly"]="Other"
        altered[key]=changed
        with self.assertRaisesRegex(p.StatsLevelEventsError,"stats_level_event_action_scope"):
            p.prove_archive(altered)
        changed=copy.deepcopy(methods[key])
        changed["instructions"][2]["operand"]["rid"]=p.STATS_DESTROY
        altered[key]=changed
        with self.assertRaisesRegex(p.StatsLevelEventsError,"stats_level_event_operand_changed"):
            p.prove_archive(altered)

    @unittest.skipUnless(audit(),"requires authorized original method audit")
    def test_aot_passes_both_original_subscriptions_without_skipping_remaining_loadout(self):
        game=read_methods(audit(),p.GAME)
        root=0x060042c8
        methods={k:game[k] for k in (root,0x06001269,0x0600126a,0x06000e87,0x06000e99)}
        methods[0x060012c4]={}  # Proof anchor, not the direction of this test.
        proof=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,
                   call_offset=1,level_current={"getter":0x06001269,"setter":0x0600126a,"field":0x04001bda})
        refs={"0x02000ad3":"PlayerStatsManager","0x02000491":"Level","0x020009d2":"AbstractPlayerController",
              "0x02000734":"PlanePlayerLoadout","0x0200040b":"PlayerData"}
        def compile_stats():
            return aot.emit_c(methods,[root],ref_types=refs,unity_registry=True,player_find_proof=proof)
        with self.assertRaisesRegex(aot.Unsupported,"IL_23c876 ldftn"):
            compile_stats()
        # Exercise the compiler contract with an isolated receipt fixture.
        # The separate test below verifies this receipt against original DLLs.
        proof["stats_level_events"]=dict(verified_closed_action_subscriptions=2,verified_symmetric_cleanup=2,
                                       covers_levelinit_execution=False,covers_callback_execution=False)
        with self.assertRaisesRegex(aot.Unsupported,"IL_23c8a2 callvirt.*0x0200040e"):
            compile_stats()
        methods[root]=copy.deepcopy(game[root])
        methods[root]["instructions"][8]["operand"]["scope_assembly"]="Different.System.Core"
        with self.assertRaisesRegex(aot.Unsupported,"original stats event caller changed"):
            compile_stats()

    @unittest.skipUnless(audit() and os.getenv("ARM11_CC"),"requires original audit and ARM11_CC")
    def test_original_win_and_loss_set_the_same_generation_scoped_static_in_arm11(self):
        methods=read_methods(audit(),p.GAME)
        getter,setter=p.INVINCIBILITY_GET,p.INVINCIBILITY_SET
        for token in (getter,setter):
            p.verify_invincibility_accessor(token,methods[token])
        roots=(0x060042cd,0x060042ce,getter,setter)
        methods={k:methods[k] for k in roots}
        methods[0x060012c4]={}
        proof=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,
                   call_offset=1,stats_invincibility=dict(field=p.INVINCIBILITY_FIELD,get=getter,
                                                          set=setter,zero_initialized=True,byte_width=1))
        refs={"0x020009d2":"AbstractPlayerController","0x02000ad3":"PlayerStatsManager"}
        source=aot.emit_c(methods,roots,ref_types=refs,player_find_proof=proof,unity_registry=True)
        native=Path(__file__).with_name("native")
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            obj,main,ld,elf=(folder/n for n in ("stats.o","test.c","test.ld","test.elf"))
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            main.write_text(r"""
#include "cuphead_object_arena.h"
#include "cuphead_level_stats_event.h"
extern uint32_t cup_aot_0600428d(void);
extern void cup_aot_0600428e(uint32_t);
extern void cup_aot_060042cd(unsigned char *);
extern void cup_aot_060042ce(unsigned char *);
static _Alignas(8) unsigned char arena[4096], other[4096];
static int dispatch(unsigned char *target,uint32_t method,void *expected,int invoke) {
    if (target!=expected || (method!=CUP_LEVEL_STATS_WIN && method!=CUP_LEVEL_STATS_LOSE)) return 0;
    if (invoke) {
        if (method==CUP_LEVEL_STATS_WIN) cup_aot_060042cd(target);
        else cup_aot_060042ce(target);
    }
    return 1;
}
int main(void) {
    uint32_t bits=5;
    if (cup_stats_get_global_invincibility(&bits) || bits!=5 || !cup_rt_bind_arena(arena,sizeof arena))
        return 1;
    unsigned char *player=cup_rt_new(CUP_LEVEL_STATS_RECEIVER,4);
    const CupLevelStatsPayload abi={0x020002edu,64u,12u,20u};
    unsigned char *level=cup_rt_new(abi.concrete_tag,abi.payload_bytes);
    uint32_t generation=cup_rt_generation();
    unsigned char *win=cup_delegate_bind_level_stats_action(player,CUP_LEVEL_STATS_WIN);
    unsigned char *lose=cup_delegate_bind_level_stats_action(player,CUP_LEVEL_STATS_LOSE);
    if (!player || !level || cup_aot_0600428d()!=0 ||
        !cup_level_stats_payload_update_action(&abi,generation,level,CUP_LEVEL_STATS_WIN,win,1) ||
        !cup_level_stats_payload_update_action(&abi,generation,level,CUP_LEVEL_STATS_LOSE,lose,1)) return 2;
    if (!cup_level_stats_payload_invoke(&abi,generation,level,CUP_LEVEL_STATS_WIN,dispatch,player) ||
        cup_aot_0600428d()!=1) return 3;
    cup_aot_0600428e(0);
    if (cup_aot_0600428d()!=0) return 4;
    if (!cup_level_stats_payload_invoke(&abi,generation,level,CUP_LEVEL_STATS_LOSE,dispatch,player) ||
        cup_aot_0600428d()!=1 || cup_stats_set_global_invincibility(2)) return 5;
    if (!cup_rt_bind_arena(other,sizeof other) || cup_aot_0600428d()!=0) return 6;
    return 0;
}
""")
            aot.compile_object(source,obj,cc)
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                            "-I",str(native),str(main),str(obj),
                            *(str(native/(n+".c")) for n in ("cuphead_level_stats_event","cuphead_object_arena",
                                "cuphead_delegate","cuphead_delegate_slot","cuphead_damage_event")),
                            "-o",str(elf)],check=True)
            arm_test.FixedTimeTests.run_elf(self,elf)

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and audit(),
                         "requires linked original assemblies")
    def test_linked_original_action_and_two_interlocked_level_event_slots(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            methods=read_methods(audit(),p.GAME)
            proof=p.prove(md,methods)
        finally:
            md.close()
        self.assertEqual(proof["verified_closed_action_subscriptions"],2)
        self.assertEqual(proof["verified_symmetric_cleanup"],2)
        self.assertFalse(proof["covers_levelinit_execution"])


    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and audit(),
                         "requires linked original assemblies")
    def test_linked_original_invincibility_cell_has_no_initializer_or_other_direct_access(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            slot=p.prove_invincibility_layout(md,read_methods(audit(),p.GAME))
        finally:
            md.close()
        self.assertEqual(slot["byte_width"],1)
        self.assertTrue(slot["zero_initialized"])


    @unittest.skipUnless(audit(),"requires authorized original method audit")
    def test_original_level_action_dispatch_keeps_nullable_flags_and_double_load(self):
        methods=read_methods(audit(),p.GAME)
        expected={0x060012f1:(0x4d18c,0x4d197,0x4d19c),0x060012f3:(0x4da9f,0x4daaa,0x4daaf)}
        for token,sites in expected.items():
            self.assertEqual(p.verify_level_action_dispatch(token,methods[token]),sites)
        corrupted=copy.deepcopy(methods[0x060012f3])
        corrupted["instructions"][8]["operand"]=0x4daaf
        with self.assertRaisesRegex(p.StatsLevelEventsError,"branch_or_order"):
            p.verify_level_action_dispatch(0x060012f3,corrupted)

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and audit(),
                         "requires linked original assemblies")
    def test_linked_original_level_action_invoke_and_distinct_null_guards(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            proof=p.prove_level_action_dispatch(md,read_methods(audit(),p.GAME))
        finally:
            md.close()
        self.assertEqual(len(proof["sites"]),2)
        self.assertEqual(proof["win_finally_clause_count"],2)
        self.assertFalse(proof["covers_runtime_event_execution"])


    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and audit(),
                         "requires linked original assemblies")
    def test_linked_original_veggies_loss_dispatch_inherits_the_real_base_slot(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            proof=p.prove_veggies_loss_virtual(md,read_methods(audit(),p.GAME))
        finally:
            md.close()
        self.assertEqual(proof,{"receiver":0x020002ed,"target":0x06001302,"caller":0x060012f3,"site":0x4da99})

    @unittest.skipUnless(audit() and os.getenv("ARM11_CC"),"requires original audit and ARM11_CC")
    def test_original_loss_body_runs_double_load_and_callback_with_controlled_neighbors(self):
        game=read_methods(audit(),p.GAME)
        getter,setter=p.INVINCIBILITY_GET,p.INVINCIBILITY_SET
        roots=(0x060012f3,getter,setter)
        methods={k:game[k] for k in (*roots,0x06001302,0x060042ce,0x06001269,0x0600126a)}
        # Isolate the complete original _OnLose body from the unrelated game
        # clock, joining, save and LevelEnd providers. Never ship these fixtures.
        for t in (0x060012ef,0x060012f4,0x06004257,0x06000e95,0x06001359,0x0600128a):
            body=[] if t!=0x0600128a else [dict(offset=0,opcode="ldc.i4.0",bytes="16")]
            methods[t]=dict(game[t],instructions=body+[dict(offset=len(body),opcode="ret",bytes="2a")],
                            local_signature_hex="",exception_handlers=[])
        methods[0x060012c4]={}
        proof=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1,
                   level_current={"getter":0x06001269,"setter":0x0600126a,"field":0x04001bda},
                   stats_level_events=dict(verified_closed_action_subscriptions=2,verified_symmetric_cleanup=2,
                                          covers_levelinit_execution=False,covers_callback_execution=False),
                   stats_invincibility=dict(field=p.INVINCIBILITY_FIELD,get=getter,set=setter,
                                            zero_initialized=True,byte_width=1),
                   veggies_stats_loss=dict(receiver=0x020002ed,target=0x06001302,caller=0x060012f3,site=0x4da99))
        refs={"0x020009d2":"AbstractPlayerController","0x02000ad3":"PlayerStatsManager",
              "0x02000491":"Level","0x020002ed":"VeggiesLevel","0x02000acb":"PlayerManager","0x0200040b":"PlayerData"}
        fields={f"0x0400{k:04x}":dict(owner="Level",owner_token="0x02000491",symbol="Level::"+name,
                                      signature_hex="0602",offset=off,object_size=52)
                for k,name,off in ((0x1c09,"isMausoleum",40),(0x1c0c,"secretTriggered",41))}
        code=aot.emit_c(methods,roots,fields=fields,ref_types=refs,enum32={"0x02000ac8":"08"},
                        base_prefixes={"0x020002ed":"0x02000491"},unity_registry=True,player_find_proof=proof)
        self.assertEqual(code.count("cup_level_stats_payload_read(cup_root_pack_level_stats_payload"),2)
        native=Path(__file__).with_name("native")
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            obj,main,ld,elf=(folder/n for n in ("loss.o","test.c","test.ld","test.elf"))
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            main.write_text(r"""
#include "cuphead_object_arena.h"
#include "cuphead_level_stats_event.h"
extern uint32_t cup_aot_0600428d(void);
extern void cup_aot_060012f3(unsigned char *);
static _Alignas(8) unsigned char arena[4096];
static const CupLevelStatsPayload abi={0x020002edu,64u,12u,20u};
const CupLevelStatsPayload *const cup_root_pack_level_stats_payload=&abi;
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *player=cup_rt_new(CUP_LEVEL_STATS_RECEIVER,4);
    unsigned char *level=cup_rt_new(abi.concrete_tag,abi.payload_bytes);
    if (!player || !level) return 2;
    cup_aot_060012f3(level);
    if (cup_aot_0600428d()!=0) return 3;
    unsigned char *lose=cup_delegate_bind_level_stats_action(player,CUP_LEVEL_STATS_LOSE);
    if (!cup_level_stats_payload_update_action(&abi,cup_rt_generation(),level,CUP_LEVEL_STATS_LOSE,lose,1))
        return 4;
    cup_aot_060012f3(level);
    if (cup_aot_0600428d()!=1) return 5;
    return 0;
}
""")
            aot.compile_object(code,obj,cc)
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                            "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",
                            "-I",str(native),str(main),str(obj),
                            *(str(native/(n+".c")) for n in ("cuphead_level_stats_event","cuphead_object_arena",
                                "cuphead_delegate","cuphead_delegate_slot","cuphead_damage_event")),
                            "-o",str(elf)],check=True)
            arm_test.FixedTimeTests.run_elf(self,elf)
