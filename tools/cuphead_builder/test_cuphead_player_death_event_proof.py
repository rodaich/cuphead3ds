"""Keep the authored death event's scoped owner, type and add/remove metadata."""
import os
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
