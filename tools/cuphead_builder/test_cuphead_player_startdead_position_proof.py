import os
from pathlib import Path
from types import SimpleNamespace as S
from unittest import TestCase, skipUnless

try:
    from . import cuphead_player_startdead_position_proof as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_player_startdead_position_proof as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata


class StartDeadPositionTests(TestCase):
    @skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE"),"needs original authorized method audit")
    def test_exact_original_world_y_and_factory_projection_flow(self):
        path=Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
        game=read_methods(path,p.GAME)
        def row(r):
            operand=r.get("operand")
            if isinstance(operand,dict):
                table={"MethodDef":6,"MemberRef":10,"Field":4}[operand["table"]]
                operand=S(value=table<<24|operand["rid"])
            return S(offset=r["offset"],opcode=S(name=r["opcode"]),operand=operand,
                     get_bytes=lambda:bytes.fromhex(r["bytes"]))
        il=[row(x) for x in game[p.METHOD]["instructions"]]
        p.exact_flow(il)
        for j,changes in ((8,{"get_bytes":lambda:b"\x12\x01"}),
                          (11,{"get_bytes":lambda:b"\x22\x00\x00\x80\x3f"}),
                          (13,{"operand":S(value=0x0a0001a8)}),
                          (21,{"operand":S(value=0x0a0001f6)}),
                          (27,{"operand":S(value=0x06003cac)})):
            with self.subTest(j=j),self.assertRaises(p.StartDeadPositionProofError):
                mutated=il.copy()
                mutated[j]=S(**{**vars(mutated[j]),**changes})
                p.exact_flow(mutated)

    @skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                "needs linked exact game and CoreModule DLLs")
    def test_linked_original_startdead_world_wrapper_and_vector_abi(self):
        path=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            facts=p.prove_player_startdead_position(md,read_methods(path,p.GAME),read_methods(path,p.CORE))
        finally:
            md.close()
        self.assertEqual(facts["core_internal_get_position"],0x0600113c)
        self.assertEqual(facts["core_conversion"],0x060016f2)
        self.assertEqual(facts["factory"],0x06003cab)
        self.assertEqual(facts["offset_bits"],0x447a0000)
        self.assertFalse(facts["covers_world_provider"])
