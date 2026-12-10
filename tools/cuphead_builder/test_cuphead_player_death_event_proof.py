"""Keep the authored death event's scoped owner, type and add/remove metadata."""
import os
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace as Row
import unittest

from tools.cuphead_builder import cuphead_player_death_event_proof as p
from tools.cuphead_builder.cuphead_arm11_aot import read_methods
from tools.cuphead_builder.cuphead_collision_layout import Metadata


def fixture():
    def index(row, table):
        return Row(row=row,table=Row(name=table))
    owner,delegate,add,remove=Row(),Row(),Row(),Row()
    event=Row(Name="OnPlayerDeathEvent",EventType=index(delegate,"TypeDef"))
    event_map=Row(Parent=index(owner,"TypeDef"),EventList=[index(event,"Event")])
    semantics=[Row(Association=index(event,"Event"),Method=index(method,"MethodDef"),struct=Row(Semantics=flag))
               for method,flag in ((add,8),(remove,16))]
    return Row(EventMap=Row(rows=[event_map]),MethodSemantics=Row(rows=semantics)),owner,delegate,(add,remove)


class PlayerDeathEventProofTests(unittest.TestCase):
    def test_accessor_links_reject_swapped_roles_and_other_event(self):
        fixture_args=fixture()
        p.verify_event_metadata(*fixture_args)
        tables,*_=fixture_args
        tables.MethodSemantics.rows[0].struct.Semantics=16
        with self.assertRaisesRegex(p.PlayerDeathEventProofError,"accessor_links"):
            p.verify_event_metadata(*fixture_args)
        fixture_args=fixture()
        fixture_args[0].EventMap.rows[0].EventList[0].row.EventType.row=Row()
        with self.assertRaisesRegex(p.PlayerDeathEventProofError,"event_type"):
            p.verify_event_metadata(*fixture_args)

    def test_checked_backing_layout_rejects_wrong_member_width_and_bounds(self):
        stats,key="0x02000ad3","0x04004919"
        layout={"assembly":p.GAME,"authoritative_component":{"typedef_token":p.OWNER,"instance_payload_bytes":40},
            "fields":{key:{"owner_token":stats,"symbol":"PlayerStatsManager::OnPlayerDeathEvent",
                          "signature_hex":"0612ab68","offset":12,"object_size":40}},
            "object_sizes":{stats:40},
            "reference_slot_shapes":{key:{"shape":"class","raw_type_token":"0x02000ada","width":4}}}
        self.assertEqual(p.checked_player_death_field_layout(layout),
                         {"owner":p.OWNER,"field":p.FIELD,"delegate":p.DELEGATE,"payload_bytes":40,"offset":12})
        for area,k,v in (("fields","offset",3),("fields","offset",40),("fields","signature_hex","0612ab64"),
                         ("reference_slot_shapes","width",8),("reference_slot_shapes","shape","object")):
            altered=deepcopy(layout)
            altered[area][key][k]=v
            with self.subTest(area=area,k=k,v=v),self.assertRaisesRegex(p.PlayerDeathEventProofError,"field_layout"):
                p.checked_player_death_field_layout(altered)

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "requires original game and signed Mono")
    def test_original_player_death_accessors_and_invocation_prefix(self):
        log=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            actual=p.prove_player_death_event(md,read_methods(log,p.GAME),read_methods(log,p.CLR))
        finally:
            md.close()
        self.assertEqual(actual["field"],p.FIELD)
        self.assertEqual(actual["native_cas"],0x060038c4)
        self.assertFalse(actual["covers_event_execution"])


    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "requires original game and signed Mono")
    def test_original_player_death_field_matches_exact_arm32_owner_layout(self):
        log=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            actual=p.prove_player_death_field_abi(md,read_methods(log,p.GAME),read_methods(log,p.CLR))
        finally:
            md.close()
        self.assertEqual((actual["owner"],actual["field"],actual["delegate"]),(p.OWNER,p.FIELD,p.DELEGATE))
        self.assertGreaterEqual(actual["payload_bytes"],actual["offset"]+4)
