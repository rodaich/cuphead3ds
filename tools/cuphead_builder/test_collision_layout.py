"""Regression tests for the conservative managed element layout proof."""
import unittest
from types import SimpleNamespace as NS

try:
    from .cuphead_collision_layout import Metadata, field_shape, identity
except ImportError:
    from cuphead_collision_layout import Metadata, field_shape, identity


def table(name, row):
    return NS(table=NS(name=name), row=row)


def typedef(name, signatures):
    namespace, _, name = name.rpartition(".")
    runtime = table("AssemblyRef", NS(Name="mscorlib"))
    base = table("TypeRef", NS(TypeNamespace="System", TypeName="ValueType", ResolutionScope=runtime))
    return NS(TypeNamespace=namespace, TypeName=name, Extends=base,
              Flags=NS(tdSequentialLayout=True, tdExplicitLayout=False),
              FieldList=[NS(row=NS(Signature=bytes.fromhex(sig), Flags=NS(fdStatic=static)))
                         for sig, static in signatures])


class CollisionLayoutTests(unittest.TestCase):
    def test_counts_nested_vectors_and_managed_reference(self):
        vector = typedef("UnityEngine.Vector2", [("060c", False), ("060c", False)])
        hit = typedef("UnityEngine.RaycastHit2D", [
            ("061104", False), ("061104", False), ("061104", False),
            ("060c", False), ("060c", False), ("061209", False),
            ("0609", True),
        ])
        tables = NS(TypeDef=NS(rows=[vector, hit]))
        m = Metadata.__new__(Metadata)
        self.assertEqual(m.value_layout(tables, hit), (
            36, 4, (32,), ((0, 8), (8, 8), (16, 8), (24, 4), (28, 4), (32, 4))))

    def test_rejects_bad_packing_bad_nested_type_and_auto_layout(self):
        hit = typedef("UnityEngine.RaycastHit2D", [("0602", False), ("061209", False)])
        m = Metadata.__new__(Metadata)
        pack = NS(ClassSize=0, PackingSize=1, Parent=NS(row=hit))
        with self.assertRaisesRegex(ValueError, "unaligned"):
            m.value_layout(NS(ClassLayout=NS(rows=[pack])), hit)
        hit.FieldList[0].row.Signature = bytes.fromhex("061104")
        vector = typedef("UnityEngine.Vector2", [("0608", False), ("0608", False)])
        with self.assertRaisesRegex(ValueError, "binary32"):
            m.value_layout(NS(TypeDef=NS(rows=[vector, hit])), hit)
        hit.Flags.tdSequentialLayout = False
        with self.assertRaisesRegex(ValueError, "sequential"):
            m.value_layout(NS(), hit)

    def test_rejects_unverified_field_signature_and_type_token(self):
        for sig in ("061d08", "061200", "061203", "060801"):
            with self.subTest(sig=sig), self.assertRaises(ValueError):
                field_shape(bytes.fromhex(sig), None)

    def test_identity_tracks_version_culture_and_signing(self):
        def assembly(**kwargs):
            return NS(**dict(dict(Name="UnityEngine.Physics2DModule", MajorVersion=0,
                                 MinorVersion=0, BuildNumber=0, RevisionNumber=0,
                                 Culture="", PublicKey=b"", Flags=NS(afPublicKey=False)), **kwargs))

        self.assertNotEqual(identity(assembly()), identity(assembly(MajorVersion=1)))
        self.assertNotEqual(identity(assembly()), identity(assembly(PublicKey=b"not-the-same")))
