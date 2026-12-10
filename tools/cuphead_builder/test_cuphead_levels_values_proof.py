"""Test alias preservation and signed-I4 metadata with the original private CI opt-in."""
import os
from pathlib import Path
from types import SimpleNamespace as Row
import unittest
from unittest.mock import patch

try:
    from . import cuphead_levels_values_proof as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
    from .cuphead_transform_list_proof import TransformListProofError
    from .cuphead_playerdata_layout import PlayerDataLayoutError
except ImportError:
    import cuphead_levels_values_proof as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata
    from cuphead_transform_list_proof import TransformListProofError
    from cuphead_playerdata_layout import PlayerDataLayoutError


def fixture():
    names=["value__","Negative","Alias1","Alias2","Zero"]
    fs=[Row(Name=n,Signature=bytes.fromhex("0608" if not i else "06118bb8"),
            Flags=Row(fdStatic=bool(i),fdLiteral=bool(i),fdRTSpecialName=not i,fdSpecialName=not i,
                      fdHasFieldRVA=False,fdHasDefault=bool(i))) for i,n in enumerate(names)]
    constants=[Row(Parent=Row(table=Row(name="Field"),row=f),Type=8,Padding=0,
                   Value=n.to_bytes(4,"little",signed=True)) for f,n in zip(fs[1:],[-1,7,7,0])]
    enum=Row(FieldList=[Row(row=f) for f in fs])
    tables=Row(Field=Row(rows=[None]*((p.VALUE_FIELD&0xffffff)-1)+fs),Constant=Row(rows=constants))
    return enum,tables


class LevelsValuesTests(unittest.TestCase):
    @patch.object(p,"LEVEL_COUNT",4)
    def test_unsigned_order_preserves_alias_multiplicity(self):
        enum,tables=fixture()
        result=p.read_i4_constants(tables,enum)
        self.assertEqual(result.table_order_words,(0xffffffff,7,7,0))
        self.assertEqual(result.unsigned_order_words,(0,7,7,0xffffffff))
        self.assertEqual(result.aliased_elements,1)
        self.assertNotIn("4294967295",repr(result))
        self.assertFalse(result.raw_runtime_boundary_verified)

    @patch.object(p,"LEVEL_COUNT",4)
    def test_wrong_kind_duplicate_rows_and_field_order_are_rejected(self):
        enum,tables=fixture()
        rows=tables.Constant.rows
        rows[0].Type=9
        with self.assertRaisesRegex(p.LevelsProofError,"wrong_i4_constant"):
            p.read_i4_constants(tables,enum)
        rows[0].Type=8
        rows.append(rows[0])
        with self.assertRaisesRegex(p.LevelsProofError,"wrong_i4_constant"):
            p.read_i4_constants(tables,enum)
        rows.pop()
        enum.FieldList[1],enum.FieldList[2]=enum.FieldList[2],enum.FieldList[1]
        with self.assertRaisesRegex(p.LevelsProofError,"field_order"):
            p.read_i4_constants(tables,enum)

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "requires original linked DLLs in private CI")
    def test_exact_original_levels_constants_and_callers(self):
        md=None
        try:
            audit=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
            md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
            proof=p.prove_original_levels(md,read_methods(audit,"Assembly-CSharp.dll"),read_methods(audit,p.CLR))
        except (p.LevelsProofError,TransformListProofError,PlayerDataLayoutError) as error:
            self.fail(str(error))
        except Exception:
            self.fail("levels_original_metadata_unavailable")
        finally:
            if md is not None:
                md.close()
        self.assertEqual(len(proof.unsigned_order_words),p.LEVEL_COUNT)
        self.assertTrue(all(a<=b for a,b in zip(proof.unsigned_order_words,proof.unsigned_order_words[1:])))
        self.assertFalse(proof.raw_runtime_boundary_verified)
