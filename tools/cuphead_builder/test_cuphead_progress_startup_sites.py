"""No runtime enumeration or player-phase boot is claimed by these proofs."""
import os
from pathlib import Path
from types import SimpleNamespace as Row
import unittest

try:
    from . import cuphead_progress_startup_sites as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_progress_startup_sites as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata


TABLES={"TypeRef":1,"TypeDef":2,"Field":4,"MethodDef":6,"MemberRef":10,"MethodSpec":0x2b}
METHODS=(0x06000e82,0x06000ef7,0x06000f0d,0x06000f10)


def decoded_body(record):
    def ins(i):
        arg=i["operand"]
        if isinstance(arg,dict):
            arg=Row(value=(TABLES[arg["table"]]<<24)|arg["rid"])
        return Row(opcode=Row(name=i["opcode"]),offset=i["offset"],operand=arg)
    return [ins(i) for i in record["instructions"]]


class ProgressStartupSitesTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("CUPHEAD_ARCHIVED_PROGRESS_METHODS"), "requires local authorized audit")
    def test_archived_allocation_sequences_preserve_duplicate_coin_manager_write(self):
        game=read_methods(Path(os.environ["CUPHEAD_ARCHIVED_PROGRESS_METHODS"]),"Assembly-CSharp.dll")
        parent,coin,map_,level=(decoded_body(game[k]) for k in METHODS)
        hits=p.verify_shapes(parent,coin,map_,level)
        self.assertEqual(len(hits),7)
        self.assertEqual(hits[(0x06000ef7,0x94688)],hits[(0x06000ef7,0x94699)])
        coin[9].operand.value=0x0a00068c
        with self.assertRaisesRegex(ValueError,"wrong_original_operand"):
            p.verify_shapes(parent,coin,map_,level)
        coin[9].operand.value=0x0a00068d
        coin[33].operand=coin[34].offset
        with self.assertRaisesRegex(ValueError,"wrong_original_branch"):
            p.verify_shapes(parent,coin,map_,level)

    def test_map_list_scope_is_distinct_from_coin_lists(self):
        specs={member:spec for member,_,_,spec in p.LIST_MEMBERS}
        self.assertEqual(specs[0x68d],specs[0x68f])
        self.assertEqual(specs[0x697],specs[0x698])
        self.assertEqual(len(set(specs.values())),4)

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "requires original linked DLLs in private CI")
    def test_raw_original_progress_manager_list_ctors(self):
        audit=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            proof=p.prove_original_progress_startup(
                md,read_methods(audit,"Assembly-CSharp.dll"),read_methods(audit,p.CLR))
        except ValueError as exc:
            self.fail(str(exc))
        except Exception:
            self.fail("progress_startup_original_metadata_unavailable")
        finally:
            md.close()
        self.assertEqual(len(proof["list_sites"]),7)
        self.assertEqual(len(proof["parent_sites"]),4)
        self.assertTrue(proof["coin_constructor_requires_enumerator_and_finally"])
        self.assertFalse(proof["proves_runtime_enumeration"])
