import copy
import os
from pathlib import Path
import unittest

from tools.cuphead_builder import cuphead_stats_level_events_proof as p
from tools.cuphead_builder import cuphead_arm11_aot as aot
from tools.cuphead_builder.cuphead_arm11_aot import read_methods
from tools.cuphead_builder.cuphead_collision_layout import Metadata
from tools.cuphead_builder.test_cuphead_player_camera_levelinit import audit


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

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and audit(),
                         "requires linked original assemblies")
    def test_linked_original_action_and_two_interlocked_level_event_slots(self):
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            proof=p.prove(md,read_methods(audit(),p.GAME))
        finally:
            md.close()
        self.assertEqual(proof["verified_closed_action_subscriptions"],2)
        self.assertEqual(proof["verified_symmetric_cleanup"],2)
        self.assertFalse(proof["covers_levelinit_execution"])
