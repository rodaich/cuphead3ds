"""Regression tests for the conservative managed element layout proof."""
import importlib.util
import os
import shlex
import shutil
import struct
import unittest
from types import SimpleNamespace as NS

try:
    from .cuphead_collision_layout import Metadata, field_shape, identity, motor_scalar_stores, original_instruction, run_arm11
except ImportError:
    from cuphead_collision_layout import Metadata, field_shape, identity, motor_scalar_stores, original_instruction, run_arm11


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


    def test_native_mapped_array_preserves_reference_map(self):
        compiler = shlex.split(os.environ.get("ARM11_CC", "arm-none-eabi-gcc"))
        if not compiler or not shutil.which(compiler[0]) or any(
                importlib.util.find_spec(m) is None for m in ("elftools", "unicorn")):
            self.skipTest("ARM11 compiler, elftools and unicorn required")
        owner = "0x02000002"
        field = {"kind": "metadata_token", "table": "Field", "symbol": "LevelPlayerMotor::hitBuffer",
                 "rid": 17, "declaring_type_token": owner}
        element = {"kind": "metadata_token", "table": "TypeRef", "rid": 9,
                   "symbol": "UnityEngine.RaycastHit2D"}
        fixture = NS(
            binding=("0x01000009", {"name": "UnityEngine.RaycastHit2D", "tag": "0x02d00001",
                                   "stride": 36, "reference_offset": 32}),
            receiver=(owner, {"0x04000011": {"owner": "LevelPlayerMotor", "owner_token": owner,
                                             "symbol": field["symbol"], "signature_hex": "061d1125",
                                             "offset": 4, "object_size": 12}}),
            prefix=(0x06000001, {"name": ".ctor", "type": "LevelPlayerMotor", "body_status": "decoded", "exception_handlers": [], "local_signature_hex": "",
                               "declaring_type_token": owner, "signature_hex": "200001", "instructions": [
                {"offset": i, "opcode": opcode, "operand": operand} for i, (opcode, operand) in enumerate([
                    ("ldarg.0", None), ("ldc.i4.s", 25), ("newarr", element), ("stfld", field), ("ret", None),
                ])
            ]}),
        )
        run_arm11(fixture, compiler)
        # Relocate one synthetic base body, preserving the same receiver in
        # the native scene registry. The original chain runs in source CI.
        base_method = 0x06e10001
        base_owner = "0x02e10001"
        fixture.prefix[1]["instructions"][-1:] = [
            {"offset": 4, "opcode": "ldarg.0", "operand": None},
            {"offset": 5, "opcode": "call", "operand": Metadata.engine_call_operand(base_method, "FixtureBase")},
            {"offset": 6, "opcode": "ret", "operand": None},
        ]
        base = dict(fixture.prefix[1], type="FixtureBase", declaring_type_token=base_owner,
                    instructions=[{"offset": 1, "opcode": "ret", "operand": None}])
        fixture.base = ({base_method: base}, {base_owner: "FixtureBase"}, {owner: base_owner}, {}, {}, None)
        fixture.engine_base = True
        run_arm11(fixture, compiler)


    def test_scalar_prefix_rejects_wrong_owner_and_boundary(self):
        def ins(name, operand=None):
            return NS(opcode=NS(name=name), operand=operand)

        fields = []
        instructions = [None] * 4
        for idx, (name, sig, op, value) in enumerate([
            ("wallMask", "0608", "ldc.i4", 1),
            ("ceilingMask", "0608", "ldc.i4", 2),
            ("groundMask", "0608", "ldc.i4", 4),
            ("timeSinceInputBuffered", "060c", "ldc.r4", 0.125),
        ], 1):
            fields.append(NS(Name=name, Signature=bytes.fromhex(sig), Flags=NS(fdStatic=False)))
            instructions.extend([ins("ldarg.0"), ins(op, value), ins("stfld", NS(value=0x04000000 | idx))])
        instructions.extend([ins("ldarg.0"), ins("call"), ins("ret")])
        motor = NS(FieldList=[NS(row=f) for f in fields])
        stop, slots = motor_scalar_stores(instructions, motor, fields)
        self.assertEqual(stop, 16)
        self.assertEqual(b"".join(v[2] for v in slots.values()), struct.pack("<iiif", 1, 2, 4, 0.125))
        instructions[6].operand.value = 0x04000002
        with self.assertRaisesRegex(ValueError, "identity"):
            motor_scalar_stores(instructions, motor, fields)
        instructions[6].operand.value = 0x04000001
        instructions[17].opcode.name = "callvirt"
        with self.assertRaisesRegex(ValueError, "boundary"):
            motor_scalar_stores(instructions, motor, fields)


    def test_prefix_ir_carries_original_binary32_operand_bytes(self):
        try:
            from dncil.cil.body.reader import read_method_body_from_bytes
        except ImportError:
            self.skipTest("dncil required")
        try:
            from .cuphead_arm11_aot import emit_c
        except ImportError:
            from cuphead_arm11_aot import emit_c
        # Tiny CLR body: ldc.r4 of a negative zero, then ret.
        # The compiler must preserve its bits instead of re-encoding JSON.
        body = read_method_body_from_bytes(bytes.fromhex("1a22000000802a"))
        instructions = [original_instruction(None, i) for i in body.instructions]
        self.assertEqual(instructions[0]["bytes"], "2200000080")
        method = {"name": "NegativeZero", "type": "Fixture", "signature_hex": "00000c",
                  "body_status": "decoded", "exception_handlers": [], "local_signature_hex": "",
                  "instructions": instructions}
        self.assertIn("cup_f32(0x80000000u)", emit_c({0x06000001: method}, [0x06000001]))
