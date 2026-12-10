"""Original linked-list checks and synthetic forged-callsite guards."""
import os
from pathlib import Path
from types import SimpleNamespace as Row

from tools.cuphead_builder import cuphead_puzzle_list_remove_proof as remove
import unittest

try:
    from . import cuphead_playerdata_list_proof as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_playerdata_list_proof as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata


def puzzle():
    code=[Row(opcode=Row(name="nop"),operand=None,offset=0x926ac+i) for i in range(66)]
    for key,(rid,_,_,positions) in p.INT32_SITES.items():
        for pos in positions:
            code[pos].opcode.name="newobj" if key=="ctor" else "callvirt"
            code[pos].operand=Row(value=0x0a000000|rid)
    for i in range(8):
        code[3+3*i].opcode.name=f"ldc.i4.{i}"
    return code


class PlayerDataListProofTests(unittest.TestCase):
    def test_puzzle_closed_list_mutations_are_authentic_order(self):
        raw=puzzle()
        sites=p.prove_puzzle_sites(raw)
        self.assertEqual(sites["ctor"], (0x926ac,))
        self.assertEqual(len(sites["add"]),8)
        self.assertEqual(len(sites["count"]),1)
        self.assertEqual(len(sites["item"]),2)
        self.assertLess(sites["item"][-1],sites["remove"][0])

    def test_forged_ctor_item_and_reordered_add_are_rejected(self):
        for i in (0,39,47,53):
            raw=puzzle()
            raw[i].operand.value ^= 1
            with self.subTest(site=i),self.assertRaisesRegex(p.PlayerDataListProofError,"site_changed"):
                p.prove_puzzle_sites(raw)
        raw=puzzle()
        raw[3].opcode.name="ldc.i4.1"
        with self.assertRaisesRegex(p.PlayerDataListProofError,"add_order"):
            p.prove_puzzle_sites(raw)

    def test_mono_object_constructor_attaches_to_type_not_module_rid(self):
        ctor=Row(Name=".ctor", Signature=Row(value=bytes.fromhex("200001")))
        module=Row(TypeNamespace="", TypeName="<Module>", MethodList=[])
        obj=Row(TypeNamespace="System", TypeName="Object",
                MethodList=[Row(row=ctor)], Extends=Row(row_index=0))
        types=Row(name="TypeDef", rows=[module,obj])
        tables=Row(TypeDef=types, MethodDef=Row(rows=[ctor]))
        cls=Row(Extends=Row(table=types, row_index=2,row=obj))
        p.check_mono_object(tables,cls)
        for bad in (Row(table=types,row_index=1,row=module),
                    Row(table=Row(name="TypeRef"),row_index=2,row=obj),
                    Row(table=types,row_index=2,row=Row(**vars(obj)))):
            with self.subTest(edge=bad),self.assertRaisesRegex(p.PlayerDataListProofError,"wrong_mono_object"):
                p.check_mono_object(tables,Row(Extends=bad))
        module.MethodList,obj.MethodList=obj.MethodList,[]
        with self.assertRaisesRegex(p.TransformListProofError,"wrong_original_method"):
            p.check_mono_object(tables,cls)

    def test_exact_int32_equatable_signature(self):
        def checked(sig,table="TypeSpec"):
            link=Row(table=Row(name=table),row=Row(Signature=Row(value=bytes.fromhex(sig))))
            return remove.is_exact_int_equatable(link)
        self.assertTrue(checked("1512380108"))
        self.assertTrue(checked("151238011118"))
        self.assertFalse(checked("15123801111c"))
        self.assertFalse(checked("151238011119"))
        self.assertFalse(checked("1512380108","TypeRef"))

    @unittest.skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE"),"needs archived original method index")
    def test_original_archive_copy_clear_shift_and_comparer_body_digests(self):
        log=Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
        methods=read_methods(log,p.CLR)
        for rid in remove.BODY_SHA256:
            code=[bytes.fromhex(x["bytes"]) for x in methods[0x06000000|rid]["instructions"]]
            with self.subTest(rid=rid):
                remove.bytes_match(rid,code)
                code[-1]=b"\x00"
                with self.assertRaises(remove.PuzzleListRemoveProofError):
                    remove.bytes_match(rid,code)

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "needs untouched linked original assemblies")
    def test_exact_original_playerdata_lists(self):
        md=None
        try:
            log=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
            game,mono=(read_methods(log,name) for name in (p.GAME,p.CLR))
            md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
            result=p.prove_playerdata_lists(md,md.game.net.mdtables,game,mono)
        except p.PlayerDataListProofError as exc:
            self.fail(str(exc))
        except Exception:
            self.fail("playerdata_list_original_fixture_unavailable")
        finally:
            if md is not None:
                md.close()
        self.assertTrue(result["original_playerdata_lists_verified"])
        self.assertEqual(result["zone_ctor_site"],0x92525)
        self.assertEqual(tuple(result[k] for k in ("initial_count","initial_capacity","initial_version")),(0,0,0))
        self.assertEqual(result["puzzle_int32_sites"]["ctor"],(0x926ac,))
        self.assertEqual(result["puzzle_int32_sites"]["remove"],(0x92725,))
        self.assertEqual(result["puzzle_native_prefix"]["second_capacity"],8)
        self.assertFalse(result["covers_mutator_runtime"])

    @unittest.skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                         "needs untouched linked original assemblies")
    def test_exact_original_int32_remove_chain(self):
        md=None
        try:
            log=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
            md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
            game,mono=(read_methods(log,name) for name in (p.GAME,p.CLR))
            assembly=md.load(md.directory/p.CLR)
            direct=remove.prove_puzzle_native_remove(assembly,mono)
            result=p.prove_playerdata_lists(md,md.game.net.mdtables,game,mono)
            self.assertEqual(result.get("puzzle_native_remove"),direct)
        except (p.PlayerDataListProofError,remove.PuzzleListRemoveProofError,p.TransformListProofError) as exc:
            self.fail(str(exc))
        except Exception:
            self.fail("puzzle_remove_original_fixture_unavailable")
        finally:
            if md is not None:
                md.close()
        self.assertEqual(direct,{"closed_spec":"1512050108","remove_method":0x06000d4c,"first_match":True,
                                 "clears_tail":True,"managed_exception_dispatch":False})


if __name__=="__main__":
    unittest.main()
