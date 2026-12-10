"""Proof of base-prefix rules using synthetic metadata only."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Row
try:
    from .cuphead_playerinput_layout import (allocate_prefixes, field_shape,
                                             PlayerInputLayoutError, BASE, PLAYER, CAMERA,
                                             prove_local_enum_i4)
except ImportError:
    from cuphead_playerinput_layout import (allocate_prefixes, field_shape,
                                            PlayerInputLayoutError, BASE, PLAYER, CAMERA,
                                             prove_local_enum_i4)


def resolve(coded):
    return {13:"0x01000003",225:"0x01000038"}[coded]


class PlayerInputLayoutTests(unittest.TestCase):
    def test_scope_and_prefix(self):
        plan = allocate_prefixes([
            (BASE,"AbstractMonoBehaviour",[
                ("0x04001601","small",bytes.fromhex("0602")),
                ("0x04001602","engineRef",bytes.fromhex("06120d")),
            ]),
            (PLAYER,"PlayerInput",[
                ("0x040048b9","actions",bytes.fromhex("061280e1")),
                (CAMERA,"cameraTransform",bytes.fromhex("06120d")),
            ]),
        ],resolve)
        self.assertEqual(plan["inherited_prefixes"],{PLAYER:BASE})
        self.assertEqual(plan["object_sizes"],{BASE:8,PLAYER:16})
        self.assertEqual(plan["fields"]["0x04001602"]["offset"],4)
        self.assertEqual(plan["fields"][CAMERA]["offset"],12)
        self.assertEqual(plan["reference_slot_shapes"][CAMERA],
                         {"shape":"class","raw_type_token":"0x01000003","width":4})

    def test_unsupported_values_scopes_and_noncanonical_references_fail_closed(self):
        for raw in ("06110d","0615120d010c","061280","0612800d","061207","060200"):
            with self.subTest(raw=raw), self.assertRaises(PlayerInputLayoutError):
                field_shape(bytes.fromhex(raw),resolve)
        calls=[]
        self.assertEqual(field_shape(bytes.fromhex("061d120d"),lambda n:calls.append(n)),
                         (4,4,None,"szarray"))
        self.assertEqual(calls,[13])

    def test_verified_inline_enums_clear_inherited_boundary_without_ref_slots(self):
        proven=[]
        plan=allocate_prefixes([
            (BASE,"AbstractMonoBehaviour",[
                ("first","first",b"\x06\x02"),
                ("layer","layer",bytes.fromhex("06118fc4")),
            ]),
            (PLAYER,"PlayerInput",[
                ("player","player",bytes.fromhex("0611ab20")),
                (CAMERA,"cameraTransform",bytes.fromhex("06120d")),
            ]),
        ],resolve,proven.append)
        self.assertEqual(proven,[0xfc4,0x2b20])
        self.assertEqual(plan["fields"]["layer"]["offset"],4)
        self.assertEqual(plan["fields"]["player"]["offset"],8)
        self.assertEqual(plan["fields"][CAMERA]["offset"],12)
        self.assertEqual(plan["object_sizes"],{BASE:8,PLAYER:16})
        self.assertEqual(set(plan["reference_slot_shapes"]),{CAMERA})
        with self.assertRaisesRegex(PlayerInputLayoutError,"unverified_inline_enum"):
            field_shape(bytes.fromhex("06110c"),resolve,proven.append)

    def test_raw_enum_requires_exact_signed_scope_and_i4_storage(self):
        def ref(table,row):
            return Row(table=Row(name=table),row=row)

        signed=bytes.fromhex("b77a5c561934e089")
        assembly=dict(Name="mscorlib",MajorVersion=4,MinorVersion=0,BuildNumber=0,
                      RevisionNumber=0,Culture="",Flags=Row(afPublicKey=False))
        linked=Row(**assembly,PublicKey=signed)
        scope=Row(**assembly,PublicKey=signed)
        root=Row(TypeName="Enum",TypeNamespace="System",ResolutionScope=ref("AssemblyRef",scope))
        value=Row(Name="value__",Signature=b"\x06\x08",
                  Flags=Row(fdStatic=False,fdLiteral=False,fdHasFieldRVA=False,
                            fdRTSpecialName=True,fdSpecialName=True))
        enum=Row(TypeName="Layer",TypeNamespace="",Extends=ref("TypeRef",root),
                 FieldList=[Row(row=value)])
        clr=Row(Assembly=Row(rows=[linked]),TypeDef=Row(rows=[root]))
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            (folder/"mscorlib.dll").touch()
            md=Row(directory=folder,load=lambda _:Row(net=Row(mdtables=clr)))
            types=[None]*((0xfc4>>2)-1)+[enum]
            prove_local_enum_i4(md,types,0xfc4)
            for mutation,reason in (
                ((linked,"MajorVersion",9),"wrong_inline_enum_scope"),
                ((scope,"PublicKey",b"bad"),"wrong_inline_enum_scope"),
                ((root,"TypeName","ValueType"),"wrong_inline_enum_base"),
                ((value,"Signature",b"\x06\x09"),"wrong_inline_enum_storage"),
                ((value.Flags,"fdRTSpecialName",False),"wrong_inline_enum_storage"),
                ((enum,"FieldList",[Row(row=value),Row(row=value)]),"wrong_inline_enum_storage"),
            ):
                row,attribute,forged=mutation
                valid=getattr(row,attribute)
                setattr(row,attribute,forged)
                with self.subTest(reason=reason), self.assertRaisesRegex(PlayerInputLayoutError,reason):
                    prove_local_enum_i4(md,types,0xfc4)
                setattr(row,attribute,valid)

    def test_duplicate_instance_fields_rejected(self):
        with self.assertRaisesRegex(PlayerInputLayoutError,"duplicate_field"):
            allocate_prefixes([
                (BASE,"AbstractMonoBehaviour", [("same","one",b"\x06\x02")]),
                (PLAYER,"PlayerInput",[("same","two",b"\x06\x02")]),
            ],resolve)


if __name__=="__main__":
    unittest.main()
