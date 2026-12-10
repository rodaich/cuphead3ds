"""Exercise structural checks; original linked images stay in private CI."""
import os
from pathlib import Path
from types import SimpleNamespace as Row
import unittest

try:
    from . import cuphead_ground_center_offset_proof as proof, cuphead_ground_center_component_proof as cache
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_ground_center_offset_proof as proof
    import cuphead_ground_center_component_proof as cache
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata


class GroundCenterOffsetProofTests(unittest.TestCase):
    def test_wrapper_targets_only_exact_byref_offset_call(self):
        code=[Row(opcode=Row(name=op),operand=arg) for op,arg in (
            ("ldarg.0",None),("ldloca.s",Row(index=0)),("call",Row(value=proof.INJECTED)),
            ("ldloc.0",None),("ret",None))]
        proof.verify_wrapper_flow(code)
        code[2].operand.value+=1
        with self.assertRaisesRegex(proof.GroundCenterOffsetProofError,"wrapper_flow"):
            proof.verify_wrapper_flow(code)
        code[2].operand.value=proof.INJECTED
        code[1].operand.index=1
        with self.assertRaisesRegex(proof.GroundCenterOffsetProofError,"wrapper_flow"):
            proof.verify_wrapper_flow(code)

    def test_distinct_raw_reference_rows_must_link_to_same_exact_image_and_type(self):
        canonical,duplicate,impostor=object(),object(),object()
        image,typ=object(),object()
        destinations={canonical:(image,typ,proof.PHYSICS),duplicate:(image,typ,proof.PHYSICS),
                      impostor:(object(),typ,proof.PHYSICS)}
        md=Row(resolve_ref=lambda tables,ref:destinations[ref])
        member=Row(Name="get_offset",Signature=Row(value=bytes.fromhex("2000112d")),
                   Class=Row(table=Row(name="TypeRef"),row=duplicate))
        scope=lambda:proof.linked_member_owner(md,object(),member,canonical,"get_offset","2000112d","private")
        self.assertEqual(scope(),destinations[canonical])
        member.Class.row=impostor
        with self.assertRaisesRegex(proof.GroundCenterOffsetProofError,"^private$"):
            scope()
        member.Class.row=duplicate
        member.Class.table.name="TypeDef"
        with self.assertRaisesRegex(proof.GroundCenterOffsetProofError,"^private$"):
            scope()

    @unittest.skipUnless(os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY") and os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                         "requires original game and linked Physics 2D/Core images")
    def test_original_exact_ground_center_and_native_offset_path(self):
        audit=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            game=read_methods(audit,proof.GAME)
            core=read_methods(audit,proof.CORE+".dll")
            actual=proof.prove_ground_center_offset(md,game,read_methods(audit,proof.PHYSICS+".dll"))
            vector3=proof.prove_ground_center_vector3(md,core)
            components=cache.prove_ground_center_components(md,game,core)
        finally:
            md.close()
        self.assertEqual(actual["sites"],(0x21ce28,0x21ce3b))
        self.assertEqual(actual["member"],0x0a0003b8)
        self.assertFalse(actual["covers_runtime_geometry"])
        self.assertEqual(vector3["zero_bits"],(0,0,0))
        self.assertEqual(vector3["add"],0x060008fc)
        self.assertEqual(components["slots"][0x06003b1d]["spec"],0x2b000087)
        self.assertEqual(components["slots"][0x06003d58]["spec"],0x2b000015)
