"""Raw DLL check and negative tests for the PlayerData dialogue gate."""
import os
from pathlib import Path
from types import SimpleNamespace as Row
import unittest

try:
    from . import cuphead_playerdata_dialogue_proof as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
    from .cuphead_transform_list_proof import TransformListProofError
except ImportError:
    import cuphead_playerdata_dialogue_proof as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata
    from cuphead_transform_list_proof import TransformListProofError


class DialogueProofTests(unittest.TestCase):
    def test_preserve_gate_publication_and_final_store(self):
        operands={0:0x0a00018c,1:p.CACHE,2:p.STRING_TEST,4:p.INITIALIZE,
                  5:p.STATE_READ,6:p.CACHE,8:p.CACHE,9:p.STATE}
        offsets=[0x92584,0x92589,0x9258e,0x92593,0x92598,0x9259d,0x925a2,
                 0x925a7,0x925a8,0x925ad,0x925b2]
        ops="call ldsfld call brfalse call call stsfld ldarg.0 ldsfld stfld ret"
        tail=[Row(offset=offset,opcode=Row(name=op),
                  operand=offsets[7] if i==3 else Row(value=operands.get(i)))
              for i,(offset,op) in enumerate(zip(offsets,ops.split()))]
        p.check_ctor_tail(tail)
        tail[3].operand=offsets[-1]
        with self.assertRaisesRegex(TransformListProofError,"wrong_original_branch"):
            p.check_ctor_tail(tail)
        tail[3].operand=offsets[7]
        tail[6].operand.value=p.STATE
        with self.assertRaisesRegex(TransformListProofError,"wrong_original_operand"):
            p.check_ctor_tail(tail)

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "needs untouched linked original assemblies")
    def test_linked_original_dialogue_gate(self):
        audit=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            game=read_methods(audit,"Assembly-CSharp.dll")
            signed_clr=read_methods(audit,p.CLR)
            result=p.prove_playerdata_dialogue(md,game,signed_clr)
        except (TransformListProofError,p.DialogueProofError) as error:
            self.fail(str(error))
        except Exception:
            self.fail("dialogue_original_metadata_unavailable")
        finally:
            md.close()
        self.assertTrue(result["signed_string_predicate_verified"])
        self.assertEqual(result["string_call_site"],0x9258e)
        self.assertEqual(result["scoped_handler_count"],8)
        self.assertFalse(result["constructor_callable"])
