"""Prove authenticated native RNG boundaries without substituting a PRNG."""
import os
from pathlib import Path
from types import SimpleNamespace as Row
import unittest

from tools.cuphead_builder import cuphead_puzzle_random_proof as p
from tools.cuphead_builder import test_cuphead_playerdata_list_proof as lists
from tools.cuphead_builder.cuphead_arm11_aot import read_methods
from tools.cuphead_builder.cuphead_collision_layout import Metadata


def synthetic_sites():
    # Only a negative-test fixture: original IL still must be read from DLL.
    raw=lists.puzzle()
    setup="ldloc.1 stloc.0 ldc.i4.0 stloc.2 ldarg.0 ldc.i4.3 newarr stfld ldc.i4.0 stloc.3 br".split()
    for i,op in enumerate(setup+p.LOOP,26):
        raw[i].opcode.name=op
    raw[40].offset=p.PUZZLE_SITE
    for i,tok in p.TOKEN_POSITIONS.items():
        raw[i].operand=Row(value=tok)
    raw[36].operand=raw[59].offset
    raw[64].operand=raw[37].offset
    return raw


class PuzzleRandomProofTests(unittest.TestCase):
    def test_alias_mutation_and_draw_sites_fail_closed(self):
        p.verify_call_flow(synthetic_sites())
        for i,change in ((36,0),(40,Row(value=0x0A000173)),(53,Row(value=0x0A000185)),(64,0)):
            raw=synthetic_sites()
            raw[i].operand=change
            with self.subTest(i=i), self.assertRaises(ValueError):
                p.verify_call_flow(raw)

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "needs original game and engine modules with exact private audit")
    def test_linked_original_puzzle_rng_is_managed_forwarder_to_native(self):
        root=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])
        log=root/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            facts=p.prove_original_puzzle_random(md,read_methods(log,p.GAME),read_methods(log,p.CORE))
        except Exception:
            self.fail("original_puzzle_random_proof_unverified")
        finally:
            md.close()
        self.assertEqual(facts["draw_count"],3)
        self.assertEqual(facts["state_word_count"],4)
        self.assertFalse(facts["covers_native_state_transitions"])
