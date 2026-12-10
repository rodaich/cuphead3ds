"""Synthetic instruction-only checks; does not create a save or run the game."""
from types import SimpleNamespace as Row
import os
from pathlib import Path
import unittest

try:
    from . import cuphead_playerdata_slot_proof as p
except ImportError:
    import cuphead_playerdata_slot_proof as p


def slot_body():
    raw=[Row(opcode=Row(name=op),offset=0x92614+i,operand=None)
         for i,op in enumerate(p.SLOT_OPS.split())]
    for i,value in p.SLOT_OPERANDS.items():
        raw[i].operand=Row(value=value)
    for src,dst in p.SLOT_BRANCHES:
        raw[src].operand=raw[dst].offset
    return raw


class SaveSlotProofTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                         "requires linked original DLLs and canonical private index")
    def test_original_lazy_slot_array_and_puzzle_refresh(self):
        try:
            from .cuphead_arm11_aot import read_methods
            from .cuphead_collision_layout import Metadata
        except ImportError:
            from cuphead_arm11_aot import read_methods
            from cuphead_collision_layout import Metadata
        dll = Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"])
        log = Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        metadata = Metadata(dll)
        try:
            result = p.prove_save_slot(metadata,metadata.game.net.mdtables,read_methods(log,"Assembly-CSharp.dll"))
            self.assertEqual(result["save_files_publish"],0x9263d)
            self.assertEqual(result["puzzle_init_call"],0x92691)
            self.assertFalse(result["covers_save_loading"])
        finally:
            metadata.close()

    def test_publish_then_construct_with_original_puzzle_refresh(self):
        raw=slot_body()
        proof=p.prove_slot_instructions(raw)
        self.assertEqual(proof["save_files_field"],0x040017be)
        self.assertEqual(proof["puzzle_order_field"],0x040017cf)
        self.assertLess(proof["new_typed_array"],proof["save_files_publish"])
        self.assertLess(proof["save_files_publish"],proof["new_element"])
        self.assertLess(proof["new_element"],proof["install_element"])
        self.assertLess(proof["puzzle_init_call"],proof["save_files_reads"][-1])

    def test_wrong_type_or_unscoped_constructor_refuses(self):
        for site in (12,19,45):
            raw=slot_body()
            raw[site].operand.value ^= 1
            with self.subTest(site=site), self.assertRaisesRegex(p.SaveSlotProofError,"operand_changed"):
                p.prove_slot_instructions(raw)

    def test_puzzle_null_and_empty_checks_and_reuse_are_required(self):
        for site in (1,8,29,34,41):
            raw=slot_body()
            raw[site].operand+=1
            with self.subTest(site=site), self.assertRaisesRegex(p.SaveSlotProofError,"branch_changed"):
                p.prove_slot_instructions(raw)

    def test_unsigned_fill_loop_or_removed_rechecked_puzzle_rejected(self):
        for site,op in ((29,"blt.un"),(38,"pop"),(46,"dup")):
            raw=slot_body()
            raw[site].opcode.name=op
            with self.subTest(site=site), self.assertRaisesRegex(p.SaveSlotProofError,"opcode_shape_changed"):
                p.prove_slot_instructions(raw)


if __name__=="__main__":
    unittest.main()
