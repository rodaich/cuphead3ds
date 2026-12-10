"""Verify original float flow and use a controlled out-word provider."""
import os
from pathlib import Path
import unittest

from tools.cuphead_builder import cuphead_dialoguer_float_projection as p


def archive():
    if os.getenv("CUPHEAD_PRIVATE_AUDIT"):
        return Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
    if os.getenv("CUPHEAD_LOCAL_ARCHIVE"):
        return Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
    return None


class DialoguerFloatProjectionTests(unittest.TestCase):
    def test_preserves_utf16_order_and_output_on_parse_failure(self):
        rows=[{"id":5,"name":"ignored","variable":"-0"}, {"id":1,"name":"ignored 2","variable":"未"}]
        data={"globals":{"booleans":{"variables":[]},"floats":{"variables":rows},"strings":{"variables":[]}},
              "dialogues":[],"themes":{"themes":[]}}
        seen=[]
        def parse(raw):
            seen.append(raw)
            return (True,0x80000000) if len(seen)==1 else (False,0)
        self.assertEqual(p.project_float_words(data,parse),(0x80000000,0))
        self.assertEqual(seen,[r["variable"].encode("utf-16le") for r in rows])
        with self.assertRaisesRegex(p.DialoguerFloatError,"mono_result_unverified"):
            p.project_float_words(data,lambda _:(False,True))
        with self.assertRaisesRegex(p.DialoguerFloatError,"provider_required"):
            p.project_float_words(data,None)

    @unittest.skipUnless(archive(),"requires authorized original CIL audit")
    def test_exact_original_branch_targets_following_instruction(self):
        nodes=p.read_methods(archive(),p.GAME)[p.ROOT]["instructions"]
        p.verify_original_float_flow(nodes)
        change=[dict(node) for node in nodes]
        change[49]["operand"]+=1
        with self.assertRaisesRegex(p.DialoguerFloatError,"original_flow_unverified"):
            p.verify_original_float_flow(change)

    @unittest.skipUnless(archive() and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "requires exact linked original game and Mono DLLs")
    def test_linked_float_try_parse_original_proof(self):
        md=p.Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            p.prove_original_float_prefix(md,p.read_methods(archive(),p.GAME),p.read_methods(archive(),p.CLR))
        finally:
            md.close()
