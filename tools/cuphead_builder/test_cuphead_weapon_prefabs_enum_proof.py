import os
from pathlib import Path
from types import SimpleNamespace as S
from unittest import TestCase, skipUnless

try:
    from . import cuphead_weapon_prefabs_enum_proof as p
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_weapon_prefabs_enum_proof as p
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata


class WeaponPrefabsEnumTests(TestCase):
    @skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE"),"requires authorized original method audit")
    def test_exact_original_weapon_array_branches(self):
        path=Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])/"methods.jsonl"
        method=read_methods(path,p.GAME)[p.METHOD]
        def instruction(row):
            arg=row.get("operand")
            if isinstance(arg,dict) and arg.get("kind")=="metadata_token":
                table={"Field":4,"MethodDef":6,"MemberRef":10,"MethodSpec":43,"TypeDef":2}
                arg=S(value=(table[arg["table"]]<<24)|arg["rid"])
            return S(offset=row["offset"],opcode=S(name=row["opcode"]),operand=arg)
        il=[instruction(i) for i in method["instructions"]]
        p.verify_flow(il)
        for off,mutation in ((p.ARRAY_SITE,{"operand":S(value=0x2b00029a)}),(0x223bc8,{"opcode":S(name="ldelem.ref")}),
                             (0x223bff,{"operand":0x223bc7}),(0x223be6,{"operand":0x223bf7})):
            index=next(i for i,x in enumerate(il) if x.offset==off)
            changed=il.copy()
            changed[index]=S(**{**vars(il[index]),**mutation})
            with self.subTest(off=off),self.assertRaises(p.WeaponPrefabsEnumProofError):
                p.verify_flow(changed)

    def test_private_named_values_do_not_leak_in_repr(self):
        private=p.PrivateWeaponNames((("test_label",42),),(("test_label",42),))
        self.assertNotIn("test_label",repr(private))
        self.assertNotIn("42",repr(private))

    @skipUnless(os.getenv("CUPHEAD_PRIVATE_AUDIT") and os.getenv("CUPHEAD_ORIGINAL_GAME_ASSEMBLY"),
                "requires exact linked original game and mscorlib")
    def test_signed_original_weapon_enum_dictionary_and_array_brand(self):
        path=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
        try:
            design,private=p._prove(md,read_methods(path,p.GAME),read_methods(path,p.CLR))
        finally:
            md.close()
        self.assertEqual(design["enum_count"],24)
        self.assertEqual(design["dict_closed_signature"],"15122502118d5c12a974")
        self.assertEqual(design["array_brand"],"Weapon[]")
        self.assertEqual(len(private.by_unsigned_value),24)
        self.assertTrue(all(a[1]<=b[1] for a,b in zip(private.by_unsigned_value,private.by_unsigned_value[1:])))
        self.assertFalse(design["covers_culture_sensitive_filter"])
