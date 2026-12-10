import os
from pathlib import Path
from types import SimpleNamespace as S
from unittest import TestCase, skipUnless

try:
    from . import cuphead_weapon_prefabs_dictionary_proof as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_weapon_prefabs_dictionary_proof as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata


class WeaponDictionaryProofTests(TestCase):
    @skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE"),"requires authorized original method audit")
    def test_original_field_publication_and_lookup_use_same_reference(self):
        log=Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
        game=read_methods(log,p.GAME)
        def row(i):
            arg=i.get("operand")
            if isinstance(arg,dict) and arg.get("kind")=="metadata_token":
                tables={"Field":4,"MethodDef":6,"MemberRef":10,"MethodSpec":43,"TypeDef":2}
                arg=S(value=(tables[arg["table"]]<<24)|arg["rid"])
            return S(offset=i["offset"],opcode=S(name=i["opcode"]),operand=arg)
        code={k:[row(i) for i in game[k]["instructions"]] for k in (p.INIT,p.GET,p.SET)}
        p.flow(code)
        for method,offset,changes in ((p.INIT,0x223bb4,{"operand":S(value=p.DICT_FIELD+1)}),
                                       (p.GET,0x223c0d,{"operand":S(value=0x0a000ae5)}),
                                       (p.SET,0x223d8a,{"opcode":S(name="ldloc.0")}),
                                       (p.SET,0x223d63,{"operand":S(value=0x06003f46)})):
            rows=code[method].copy()
            k=next(i for i,x in enumerate(rows) if x.offset==offset)
            rows[k]=S(**{**vars(rows[k]),**changes})
            with self.subTest(method=method,offset=offset),self.assertRaises(p.WeaponDictionaryProofError):
                p.flow({**code,method:rows})

    @skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                "requires exact raw original DLL and signed mscorlib")
    def test_linked_original_nested_dictionary_and_only_three_direct_methods(self):
        log=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            out=p.prove_weapon_prefabs_dictionary(md,read_methods(log,p.GAME),read_methods(log,p.CLR))
        finally:
            md.close()
        self.assertEqual(out["owner"],0x02000a40)
        self.assertEqual(out["manager"],0x02000a39)
        self.assertEqual(out["serial_owner_ctor"],0x06003e92)
        self.assertEqual(out["direct_uses"],p.DIRECT)
        self.assertEqual(out["set"][-1],0x06000c8e)
        self.assertFalse(out["covers_dictionary_runtime"])
