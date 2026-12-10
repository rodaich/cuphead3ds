import os
from pathlib import Path
from types import SimpleNamespace as S
from unittest import TestCase, skipUnless

try:
    from . import cuphead_player_revive_slots_proof as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_player_revive_slots_proof as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata


class ReviveSlotsProofTests(TestCase):
    @skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE"),"requires authorized original method audit")
    def test_both_original_event_subscriptions_are_bound_to_same_clone(self):
        path=Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
        record=read_methods(path,p.GAME)[p.METHOD]
        rows=[S(offset=i["offset"],opcode=S(name=i["opcode"]),operand=
                S(value=0x06000000|i["operand"]["rid"]) if isinstance(i.get("operand"),dict) else i.get("operand"))
              for i in record["instructions"][-len(p.TAIL):]]
        p.exact_tail(rows)
        for pos,bad in ((5,p.REVIVE),(7,p.ADD_REVIVE),(10,None),(11,p.PRE)):
            mutated=rows.copy()
            mutated[pos]=S(**{**vars(rows[pos]),"operand":S(value=bad),
                              "opcode":S(name="pop" if bad is None else rows[pos].opcode.name)})
            with self.subTest(pos=pos),self.assertRaises(p.ReviveSlotProofError):
                p.exact_tail(mutated)

    @skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                "requires original raw linked game DLL")
    def test_original_revive_dispatch_slot_targets_and_vector_delegate(self):
        path=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            out=p.prove_player_revive_slots(md,read_methods(path,p.GAME))
        finally:
            md.close()
        receivers=(0x02000a1d,0x02000a99,0x020009dd)
        self.assertEqual(out["targets"],{t:dict.fromkeys(receivers,t) for t in (p.PRE,p.REVIVE)})
        self.assertFalse(out["covers_event_slot_runtime"])
