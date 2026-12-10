import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import sys
import struct
import unittest

try:
    from .cuphead_arm11_aot import Unsupported, emit_c, enums_from_type_index
except ImportError:
    from cuphead_arm11_aot import Unsupported, emit_c, enums_from_type_index


ROOT, CALLEE, GETTER, SETTER, SHIFT, FLOAT_ORD, FLOAT_UNORD, FLOAT_STORE, NESTED, NESTED_CALL, LOCAL_CALLEE, CONSTRUCTOR, INIT, BASE_CALL, REF_CAST, LOOKUP, EQUAL_NULL, WORD_CTOR, PAIR_CTOR, DIRECTION_INIT = range(0x06000001, 0x06000015)
FIELD = {"kind": "metadata_token", "table": "Field", "rid": 5, "symbol": "Fixture::value"}
FLOAT_FIELD = {"kind": "metadata_token", "table": "Field", "rid": 6, "symbol": "Fixture::timer"}
LAYOUT = {"0x04000005": {"owner": "Fixture", "symbol": "Fixture::value",
                         "signature_hex": "0608", "offset": 4, "object_size": 8},
          "0x04000006": {"owner": "Fixture", "symbol": "Fixture::timer",
                         "signature_hex": "060c", "offset": 4, "object_size": 8}}
ENUM32 = {"0x02000022": "08"}
REF_TYPES = {"0x02000002": "Fixture", "0x02000003": "State", "0x02000004": "State"}
NESTED_FIELDS = {
    "0x04000007": {"owner": "Fixture", "owner_token": "0x02000002", "symbol": "Fixture::child",
                   "signature_hex": "06120c", "offset": 0, "object_size": 8},
    "0x04000008": {"owner": "State", "owner_token": "0x02000003", "symbol": "State::value",
                   "signature_hex": "0608", "offset": 4, "object_size": 8},
}
NESTED_OWNERS = {"0x06000009": "0x02000002"}


ROOT_CTOR = {"kind": "metadata_token", "table": "MemberRef", "rid": 9,
             "symbol": "System.Object::.ctor", "signature_hex": "200001",
             "scope_assembly": "mscorlib", "scope_public_key_token": "b77a5c561934e089"}

VALUES = {"0x02000030": 4, "0x02000031": 8}
VALUE_FIELDS = {
    "0x04000020": {"owner": "Word", "owner_token": "0x02000030", "symbol": "Word::value",
                   "signature_hex": "0608", "offset": 0, "object_size": 4},
    "0x04000021": {"owner": "Pair", "owner_token": "0x02000031", "symbol": "Pair::x",
                   "signature_hex": "061180c0", "offset": 0, "object_size": 8},
    "0x04000022": {"owner": "Pair", "owner_token": "0x02000031", "symbol": "Pair::y",
                   "signature_hex": "061180c0", "offset": 4, "object_size": 8},
    "0x04000023": {"owner": "Fixture", "owner_token": "0x02000002", "symbol": "Fixture::direction",
                   "signature_hex": "061180c4", "offset": 8, "object_size": 16},
}

ARRAY_INIT = 0x06000015
ARRAY_TAG = 0x02e00001
ARRAY_TYPES = {"0x02000031": {"name": "Pair", "tag": f"0x{ARRAY_TAG:08x}"}}
ARRAY_FIELDS = {"0x04000050": {"owner": "Fixture", "owner_token": "0x02000002", "symbol": "Fixture::buffer",
                                "signature_hex": "061d1180c4", "offset": 0, "object_size": 8}}


def array_initializer(element):
    row = body("200001", (1, "ldarg.0"), (2, "ldc.i4.s", 25), (4, "newarr", element),
               (9, "stfld", {"kind": "metadata_token", "table": "Field", "rid": 0x50,
                             "symbol": "Fixture::buffer", "declaring_type_token": "0x02000002"}),
               (14, "ret"))
    row["declaring_type_token"] = "0x02000002"
    return row


PAIR_ELEMENT = {"kind": "metadata_token", "table": "TypeDef", "rid": 0x31, "symbol": "Pair"}


def value_field(rid):
    r = VALUE_FIELDS[f"0x{0x04000000 | rid:08x}"]
    return {"kind": "metadata_token", "table": "Field", "rid": rid, "symbol": r["symbol"],
            "declaring_type_token": r["owner_token"]}


def nested_field(rid, owner):
    slot = NESTED_FIELDS[f"0x{0x04000000 + rid:08x}"]
    return {"kind": "metadata_token", "table": "Field", "rid": rid,
            "symbol": slot["symbol"], "declaring_type_token": owner}


def float_instruction(offset, value):
    return dict(instruction(offset, "ldc.r4"), bytes="22" + struct.pack("<f", value).hex())


def float_body(op):
    row = body("200102118088", (1, "ldarg.1"), (2, "brfalse.s", 18), (4, "ldarg.0"),
               (5, "ldfld", FLOAT_FIELD), (10, "ldc.r4"), (15, op), (17, "ret"),
               (18, "ldc.i4.0"), (19, "ret"))
    row["instructions"][4] = float_instruction(10, 1.0)
    return row


def instruction(offset, opcode, operand=None):
    return {"offset": offset, "opcode": opcode, "operand": operand}


def body(sig, *items):
    return {"body_status": "decoded", "signature_hex": sig, "type": "Fixture",
            "exception_handlers": [], "instructions": [instruction(*item) for item in items]}


def methods():
    store = body("200001", (1, "ldarg.0"), (2, "ldc.r4"), (7, "stfld", FLOAT_FIELD), (12, "ret"))
    store["instructions"][1] = float_instruction(2, -0.0)
    nested = body("200008", (1, "ldarg.0"), (2, "ldfld", nested_field(7, "0x02000002")),
                  (7, "ldfld", nested_field(8, "0x02000003")), (12, "ret"))
    nested["declaring_type_token"] = "0x02000002"
    call = body("200008", (1, "ldarg.0"), (2, "ldfld", nested_field(7, "0x02000002")),
                (7, "callvirt", {"kind": "metadata_token", "table": "MethodDef", "rid": 11}), (12, "ret"))
    call["declaring_type_token"] = "0x02000002"
    callee = body("200008", (1, "ldarg.0"), (2, "ldfld", nested_field(8, "0x02000003")),
                  (7, "stloc.0"), (8, "ldloc.0"), (9, "ret"))
    callee.update(type="State", declaring_type_token="0x02000003", is_virtual=False,
                  is_static=False, local_signature_hex="070108")
    ctor = body("20010108", (1, "ldarg.0"), (2, "ldarg.1"),
                (3, "stfld", nested_field(8, "0x02000003")), (8, "ldarg.0"),
                (9, "call", ROOT_CTOR), (14, "ret"))
    ctor.update(name=".ctor", type="State", declaring_type_token="0x02000003",
                is_virtual=False, is_static=False)
    initialize = body("20010108", (1, "ldarg.0"), (2, "ldarg.1"),
                      (3, "newobj", {"kind": "metadata_token", "table": "MethodDef", "rid": 12}),
                      (8, "stfld", nested_field(7, "0x02000002")), (13, "ret"))
    initialize["declaring_type_token"] = "0x02000002"
    base_call = body("200008", (1, "ldarg.0"),
                     (2, "call", {"kind": "metadata_token", "table": "MethodDef", "rid": 11}), (7, "ret"))
    base_call["declaring_type_token"] = "0x02000002"
    cast = body("0001120c120c", (1, "ldarg.0"), (2, "isinst",
                {"kind": "metadata_token", "table": "TypeDef", "rid": 3, "symbol": "State"}),
                (7, "ret"))
    unity_scope = "UnityEngine.CoreModule"
    lookup = body("2000120c", (1, "ldarg.0"), (2, "call",
                  {"kind": "metadata_token", "table": "MethodSpec", "rid": 700, "symbol": "GetComponent",
                   "declaring_symbol": "UnityEngine.Component::GetComponent", "scope_assembly": unity_scope,
                   "signature_hex": "3001001e00", "instantiation_hex": "0a01120c"}),
                  (7, "ret"))
    lookup["declaring_type_token"] = "0x02000002"
    eql = body("000102120c", (1, "ldarg.0"), (2, "ldnull"), (3, "call",
               {"kind": "metadata_token", "table": "MemberRef", "symbol": "UnityEngine.Object::op_Equality",
                "scope_assembly": unity_scope, "signature_hex": "000202128205128205"}), (8, "ret"))
    def constructor(rid):
        return {"kind": "metadata_token", "table": "MethodDef", "rid": rid}

    word = body("20010108", (1, "ldarg.0"), (2, "ldarg.1"), (3, "stfld", value_field(0x20)), (8, "ret"))
    word.update(name=".ctor", declaring_type_token="0x02000030", type="Word", is_virtual=False, is_static=False)
    pair = body("2002010808", (1, "ldarg.0"), (2, "ldarg.1"), (3, "newobj", constructor(18)),
                (8, "stfld", value_field(0x21)), (13, "ldarg.0"), (14, "ldarg.2"),
                (15, "newobj", constructor(18)), (20, "stfld", value_field(0x22)), (25, "ret"))
    pair.update(name=".ctor", declaring_type_token="0x02000031", type="Pair", is_virtual=False, is_static=False)
    directions = body("2002010808", (1, "ldarg.0"), (2, "ldarg.1"), (3, "ldarg.2"),
                     (4, "newobj", constructor(19)), (9, "stfld", value_field(0x23)), (14, "ret"))
    directions["declaring_type_token"] = "0x02000002"
    return {
        BASE_CALL: base_call, REF_CAST: cast, LOOKUP: lookup, EQUAL_NULL: eql,
        WORD_CTOR: word, PAIR_CTOR: pair, DIRECTION_INIT: directions,
        INIT: initialize, CONSTRUCTOR: ctor, NESTED: nested, NESTED_CALL: call, LOCAL_CALLEE: callee,
        FLOAT_ORD: float_body("clt"),
        FLOAT_UNORD: float_body("clt.un"),
        FLOAT_STORE: store,
        ROOT: body("00010808", (1, "ldarg.0"), (2, "brfalse.s", 11), (4, "ldarg.0"),
                   (5, "call", {"kind": "metadata_token", "table": "MethodDef", "rid": 2}),
                   (10, "ret"), (11, "ldc.i4.m1"), (12, "ret")),
        CALLEE: body("00010808", (1, "ldarg.0"), (2, "ldc.i4.3"), (3, "mul"), (4, "ret")),
        GETTER: body("200008", (1, "ldarg.0"), (2, "ldfld", FIELD), (7, "ret")),
        SETTER: body("20010108", (1, "ldarg.0"), (2, "ldarg.s", "argument(0x0001)"),
                     (4, "stfld", FIELD), (9, "ret")),
        SHIFT: body("0002080808", (1, "ldarg.0"), (2, "ldarg.1"), (3, "shr"), (4, "ret")),
    }


class AotTests(unittest.TestCase):
    def test_argument_store_preserves_scalar_type_and_receiver(self):
        clamp = body("00010c0c", (1, "ldarg.0", None), (2, "starg.s", "argument(0x0000)"),
                     (4, "ldarg.0", None), (5, "ret", None))
        self.assertIn("arg0 = f_0;", emit_c({ROOT: clamp}, [ROOT]))
        invalid = body("200001", (1, "ldarg.0", None), (2, "starg.s", 0), (4, "ret", None))
        with self.assertRaisesRegex(Unsupported, "cannot replace"):
            emit_c({ROOT: invalid}, [ROOT])

    def test_resolves_calls_and_uses_checked_layout(self):
        src = emit_c(methods(), [ROOT, GETTER, SETTER], LAYOUT)
        self.assertIn("s_0 = cup_aot_06000002(s_0);", src)
        self.assertIn("self + 4u", src)
        self.assertNotIn("cup_aot_06000005", src)

    def test_rejects_bad_stack_and_targets(self):
        bad = body("000008", (1, "br", 42), (2, "ret"))
        with self.assertRaisesRegex(Unsupported, "invalid branch target"):
            emit_c({ROOT: bad}, [ROOT])
        bad = body("000008", (1, "ldc.i4.1"), (2, "dup"), (3, "brtrue", 6),
                   (4, "pop"), (5, "br", 6), (6, "ret"))
        with self.assertRaisesRegex(Unsupported, "inconsistent stack height"):
            emit_c({ROOT: bad}, [ROOT])

    def test_rejects_unsafe_semantic_gaps(self):
        suite = [
            (body("000008", (1, "callvirt"), (2, "ret")), "requires a same-module MethodDef"),
            (body("00000d", (1, "ret")), "signature"),
            ({**methods()[ROOT], "exception_handlers": [{"try_start": 1}]}, "exception handlers"),
            (methods()[ROOT], "unresolved MethodDef"),
            (methods()[GETTER], "no runtime binding"),
        ]
        for record, message in suite:
            with self.subTest(message=message), self.assertRaisesRegex(Unsupported, message):
                # Put the record under ROOT, which still calls missing CALLEE.
                emit_c({ROOT: record}, [ROOT])

    def test_rejects_incorrect_field_owner_narrowing_or_offset(self):
        for changed in ({"owner": "Other"}, {"signature_hex": "0607"}, {"offset": 8}):
            layout = {k: {**v, **changed} for k, v in LAYOUT.items()}
            with self.subTest(changed=changed), self.assertRaises(Unsupported):
                emit_c(methods(), [GETTER], layout)

    def test_same_receiver_call_and_boolean_field(self):
        field = dict(FIELD, rid=6, symbol="Fixture::enabled")
        layout = {"0x04000006": {"owner": "Fixture", "symbol": "Fixture::enabled",
                                  "signature_hex": "0602", "offset": 1, "object_size": 4}}
        target = {"kind": "metadata_token", "table": "MethodDef", "rid": 2}
        caller = body("200001", (1, "ldarg.0"), (2, "ldc.i4.1"), (3, "call", target), (8, "ret"))
        callee = body("20010102", (1, "ldarg.0"), (2, "ldarg.1"), (3, "stfld", field), (8, "ret"))
        src = emit_c({ROOT: caller, CALLEE: callee}, [ROOT], layout)
        self.assertIn("cup_aot_06000002(self, s_1);", src)
        self.assertIn("(self + 1u)[0] = (s_1 != 0);", src)
        caller["instructions"][0]["opcode"] = "ldc.i4.0"
        with self.assertRaisesRegex(Unsupported, "evaluation stack type mismatch"):
            emit_c({ROOT: caller, CALLEE: callee}, [ROOT], layout)

    def test_float_requires_enum_binding_and_rejects_mixed_stack_types(self):
        rows = methods()
        with self.assertRaisesRegex(Unsupported, "no verified int32 enum binding"):
            emit_c(rows, [FLOAT_ORD], LAYOUT)
        src = emit_c(rows, [FLOAT_ORD, FLOAT_UNORD], LAYOUT, ENUM32)
        self.assertIn("cup_f32(0x3f800000u)", src)
        self.assertIn("!(f_0 >= f_1)", src)
        rows[FLOAT_ORD]["instructions"][4] = instruction(10, "ldc.i4.1")
        with self.assertRaisesRegex(Unsupported, "evaluation stack type mismatch"):
            emit_c(rows, [FLOAT_ORD], LAYOUT, ENUM32)

    def test_type_index_only_accepts_verified_same_module_enum(self):
        value = {"name": "value__", "static": False, "runtime_special_name": True, "signature_hex": "0608"}
        item = {"assembly": "Game.dll", "base_type": "System.Enum",
                "metadata_token": "0x02000022", "field_metadata": [value]}
        self.assertEqual(enums_from_type_index({"classes": [item]}, "Game.dll"), ENUM32)
        self.assertEqual(enums_from_type_index({"classes": [item]}, "Other.dll"), {})
        wrong = dict(item, base_type="System.ValueType")
        self.assertEqual(enums_from_type_index({"classes": [wrong]}, "Game.dll"), {})
        with self.assertRaisesRegex(Unsupported, "ambiguous TypeDef"):
            enums_from_type_index({"classes": [item, wrong]}, "Game.dll")

    def test_typed_nested_fields_reject_wrong_declaring_token_and_reference_stores(self):
        rows = methods()
        src = emit_c(rows, [NESTED], NESTED_FIELDS, ENUM32, REF_TYPES)
        self.assertIn("if (!p_0) __builtin_trap();", src)
        fields = {k: dict(v) for k, v in NESTED_FIELDS.items()}
        # Another nested TypeDef has the same printed name. It must not alias.
        fields["0x04000008"]["owner_token"] = "0x02000004"
        with self.assertRaisesRegex(Unsupported, "does not match receiver"):
            emit_c(rows, [NESTED], fields, ENUM32, REF_TYPES)
        overwrite = body("200001", (1, "ldarg.0"), (2, "ldarg.0"),
                         (3, "ldfld", nested_field(7, "0x02000002")),
                         (8, "stfld", nested_field(7, "0x02000002")), (13, "ret"))
        overwrite["declaring_type_token"] = "0x02000002"
        with self.assertRaisesRegex(Unsupported, "write barrier"):
            emit_c({NESTED: overwrite}, [NESTED], NESTED_FIELDS, ENUM32, REF_TYPES)

    def test_callvirt_requires_nonvirtual_metadata_and_exact_type(self):
        rows = methods()
        src = emit_c(rows, [NESTED_CALL], NESTED_FIELDS, ENUM32, REF_TYPES)
        self.assertIn("cup_aot_0600000b(p_0)", src)
        row = rows[LOCAL_CALLEE]
        row["is_virtual"] = True
        with self.assertRaisesRegex(Unsupported, "verified nonvirtual"):
            emit_c(rows, [NESTED_CALL], NESTED_FIELDS, ENUM32, REF_TYPES)
        row["is_virtual"] = False
        row["declaring_type_token"] = "0x02000004"
        with self.assertRaisesRegex(Unsupported, "declaring TypeDef"):
            emit_c(rows, [NESTED_CALL], NESTED_FIELDS, ENUM32, REF_TYPES)

    def test_uninitialized_local_on_one_branch_is_rejected(self):
        row = body("00010808", (1, "ldarg.0"), (2, "brfalse.s", 6), (4, "ldc.i4.1"),
                   (5, "stloc.0"), (6, "ldloc.0"), (7, "ret"))
        row["local_signature_hex"] = "070108"
        with self.assertRaisesRegex(Unsupported, "not definitely initialized"):
            emit_c({ROOT: row}, [ROOT])
        row["init_locals"] = True
        self.assertIn("local_0 = 0", emit_c({ROOT: row}, [ROOT]))

    def test_factory_requires_verified_base_constructor_and_consistent_payload(self):
        rows = methods()
        src = emit_c(rows, [], NESTED_FIELDS, ref_types=REF_TYPES, factories=[CONSTRUCTOR],
                     object_sizes={"0x02000003": 8})
        self.assertIn("cup_rt_new(0x02000003u, 8u)", src)
        self.assertIn("cup_aot_0600000c(obj, arg0);", src)
        with self.assertRaisesRegex(Unsupported, "payload size disagree"):
            emit_c(rows, [], NESTED_FIELDS, ref_types=REF_TYPES, factories=[CONSTRUCTOR],
                   object_sizes={"0x02000003": 4})
        rows[CONSTRUCTOR]["instructions"][-2]["operand"] = dict(ROOT_CTOR, scope_assembly="NotCore")
        with self.assertRaisesRegex(Unsupported, "same-module MethodDef"):
            emit_c(rows, [], NESTED_FIELDS, ref_types=REF_TYPES, factories=[CONSTRUCTOR],
                   object_sizes={"0x02000003": 8})

    def test_member_ref_extraction_keeps_constructor_scope_and_signature(self):
        from types import SimpleNamespace as NS
        try:
            from .cuphead_deep_scan import _resolve_il_operand
        except ImportError:
            from cuphead_deep_scan import _resolve_il_operand
        mod = NS(Name="mscorlib", PublicKey=NS(value=bytes.fromhex("b77a5c561934e089")))
        parent = NS(TypeNamespace="System", TypeName="Object",
                    ResolutionScope=NS(table=NS(name="AssemblyRef"), row=mod))
        member = NS(Class=NS(table=NS(name="TypeRef"), row=parent), Name=".ctor",
                    Signature=NS(value=bytes.fromhex("200001")))
        pe = NS(net=NS(mdtables=NS(MemberRef=NS(rows=[member]))))
        found = _resolve_il_operand(pe, NS(table=10, rid=1))
        self.assertEqual(found, dict(ROOT_CTOR, rid=1))

    def test_newobj_requires_arena_write_opt_in_and_bound_constructor(self):
        rows = methods()
        with self.assertRaisesRegex(Unsupported, "bound direct System.Object constructor"):
            emit_c(rows, [INIT], NESTED_FIELDS, ref_types=REF_TYPES)
        with self.assertRaisesRegex(Unsupported, "runtime write barrier"):
            emit_c(rows, [INIT], NESTED_FIELDS, ref_types=REF_TYPES,
                   object_sizes={"0x02000003": 8})
        src = emit_c(rows, [INIT], NESTED_FIELDS, ref_types=REF_TYPES,
                     object_sizes={"0x02000003": 8}, arena_ref_writes=True)
        self.assertIn("p_1 = cup_new_0600000c(s_1);", src)
        self.assertIn("cup_rt_store_ref((self + 0u), p_1, 0x02000003u)", src)

    def test_inherited_receiver_requires_bound_base_and_reference_signature_is_checked(self):
        rows = methods()
        with self.assertRaisesRegex(Unsupported, "audited base prefix"):
            emit_c(rows, [BASE_CALL], NESTED_FIELDS, ref_types=REF_TYPES)
        src = emit_c(rows, [BASE_CALL, REF_CAST], NESTED_FIELDS, ref_types=REF_TYPES,
                     base_prefixes={"0x02000002":"0x02000003"})
        self.assertIn("cup_aot_0600000b(self)", src)
        self.assertIn("tag == 0x02000002u || tag == 0x02000003u", src)
        self.assertNotIn("tag == 0x02000004u", src)
        with self.assertRaisesRegex(Unsupported, "unbound class signature"):
            emit_c(rows, [REF_CAST])

    def test_unity_call_is_gated_by_assembly_signature_and_explicit_registry(self):
        rows = methods()
        with self.assertRaisesRegex(Unsupported, "same-module MethodDef"):
            emit_c(rows, [LOOKUP], ref_types=REF_TYPES)
        src = emit_c(rows, [LOOKUP, EQUAL_NULL], ref_types=REF_TYPES, unity_registry=True)
        self.assertIn("cup_u_get_component(self, cup_match_02000003)", src)
        self.assertIn("cup_u_equal(p_0, 0)", src)
        rows[LOOKUP]["instructions"][1]["operand"]["scope_assembly"] = "Other"
        with self.assertRaisesRegex(Unsupported, "same-module MethodDef"):
            emit_c(rows, [LOOKUP], ref_types=REF_TYPES, unity_registry=True)

    def test_method_spec_extraction_keeps_generic_method_and_instantiation(self):
        from types import SimpleNamespace as NS
        try:
            from .cuphead_deep_scan import _resolve_il_operand
        except ImportError:
            from cuphead_deep_scan import _resolve_il_operand
        scope = NS(table=NS(name="AssemblyRef"), row=NS(Name="UnityEngine.CoreModule"))
        parent = NS(row=NS(TypeNamespace="UnityEngine", TypeName="Component", ResolutionScope=scope),
                    table=NS(name="TypeRef"))
        member = NS(Class=parent, Name="GetComponent", Signature=NS(value=bytes.fromhex("3001001e00")))
        spec = NS(Method=NS(table=NS(name="MemberRef"), row=member), Instantiation=NS(value=bytes.fromhex("0a01120c")))
        pe = NS(net=NS(mdtables=NS(MethodSpec=NS(rows=[spec]))))
        data = _resolve_il_operand(pe, NS(table=43, rid=1))
        self.assertEqual(data["declaring_symbol"], "UnityEngine.Component::GetComponent")
        self.assertEqual(data["instantiation_hex"], "0a01120c")
        self.assertEqual(data["signature_hex"], "3001001e00")
        self.assertEqual(data["scope_assembly"], "UnityEngine.CoreModule")

    def test_inline_value_newobj_emits_no_heap_factory(self):
        src = emit_c(methods(), [DIRECTION_INIT], VALUE_FIELDS, value_types=VALUES)
        self.assertIn("sizeof(cup_v_02000031) == 8", src)
        self.assertNotIn("cup_rt_new(", src)
        with self.assertRaisesRegex(Unsupported, "bound direct System.Object constructor"):
            emit_c(methods(), [DIRECTION_INIT], VALUE_FIELDS)

    def test_closed_generic_member_keeps_typeref_identity(self):
        from types import SimpleNamespace as NS
        try:
            from .cuphead_deep_scan import _resolve_il_operand
        except ImportError:
            from cuphead_deep_scan import _resolve_il_operand
        assembly = NS(Name="mscorlib", PublicKey=NS(value=bytes.fromhex("b77a5c561934e089")))
        scope = NS(table=NS(name="AssemblyRef"), row=assembly)
        typeref = NS(TypeNamespace="System.Collections.Generic", TypeName="List`1", ResolutionScope=scope)
        typespec = NS(Signature=NS(value=bytes.fromhex("15120501120c")))
        member = NS(Class=NS(table=NS(name="TypeSpec"), row=typespec), Name=".ctor",
                    Signature=NS(value=bytes.fromhex("200001")))
        pe = NS(net=NS(mdtables=NS(MemberRef=NS(rows=[member]), TypeRef=NS(rows=[typeref]))))
        record = _resolve_il_operand(pe, NS(table=10, rid=1))
        self.assertEqual(record["declaring_symbol"], "System.Collections.Generic.List`1::.ctor")
        self.assertEqual(record["owner_type_spec_hex"], "15120501120c")
        self.assertEqual(record["scope_assembly"], "mscorlib")

    def test_vector_zero_checks_external_engine_identity(self):
        row = body("0000112d", (1, "call", {"kind": "metadata_token", "table": "MemberRef",
                   "symbol": "UnityEngine.Vector2::get_zero", "scope_assembly": "UnityEngine.CoreModule",
                   "signature_hex": "0000112d"}), (6, "ret"))
        token = "0x0100000b"
        out = emit_c({ROOT: row}, [ROOT], value_types={token: 8}, external_types={token: "UnityEngine.Vector2"})
        self.assertIn("(cup_v_0100000b){0}", out)
        row["instructions"][0]["operand"]["scope_assembly"] = "Other"
        with self.assertRaisesRegex(Unsupported, "same-module MethodDef"):
            emit_c({ROOT: row}, [ROOT], value_types={token: 8}, external_types={token: "UnityEngine.Vector2"})

    def test_real_decoded_cil_offsets(self):
        try:
            from dncil.cil.body.reader import read_method_body_from_bytes
        except ImportError:
            self.skipTest("optional dependency dncil")
        # Tiny CLR method body: argument ? 1 : 0.
        decoded = read_method_body_from_bytes(bytes.fromhex("1e022c02172a162a"))
        row = body("00010808")
        row["instructions"] = [instruction(x.offset, x.mnemonic, x.operand) for x in decoded.instructions]
        self.assertIn("if (!s_0) goto L4;", emit_c({ROOT: row}, [ROOT]))

    def test_array_requires_audited_element_type(self):
        exact = array_initializer(PAIR_ELEMENT)
        options = dict(fields=ARRAY_FIELDS, ref_types=REF_TYPES, arena_ref_writes=True,
                       value_types=VALUES, array_types=ARRAY_TYPES)
        source = emit_c({ARRAY_INIT: exact}, [ARRAY_INIT], **options)
        self.assertIn("cup_rt_new_array(0x02e00001u, s_1, 8u)", source)
        original = array_initializer({"kind": "metadata_token", "table": "TypeRef", "rid": 0x40,
                                      "symbol": "UnityEngine.RaycastHit2D"})
        with self.assertRaisesRegex(Unsupported, "newarr element 0x01000040 has no verified array ABI"):
            emit_c({ARRAY_INIT: original}, [ARRAY_INIT], **options)

    def test_command_line_arm11_execution(self):
        compiler = shlex.split(os.environ.get("ARM11_CC", "arm-none-eabi-gcc"))
        if "ARM11_CC" not in os.environ:
            self.skipTest("set ARM11_CC to run the ARM11 execution test")
        if not compiler or not shutil.which(compiler[0]):
            self.fail("ARM11_CC is configured but unavailable")
        from elftools.elf.elffile import ELFFile
        from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM
        from unicorn.arm_const import (UC_ARM_REG_FPEXC, UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP,
                                       UC_CPU_ARM_11MPCORE)

        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            rows = [dict(v, assembly="Assembly-CSharp.dll", metadata_token=hex(k)) for k, v in (methods() | {ARRAY_INIT: array_initializer(PAIR_ELEMENT)}).items()]
            (path / "methods.jsonl").write_text("".join(json.dumps(x)+"\n" for x in rows), encoding="utf-8")
            (path / "layout.json").write_text(json.dumps({"assembly": "Assembly-CSharp.dll", "fields": LAYOUT | NESTED_FIELDS | VALUE_FIELDS | ARRAY_FIELDS, "array_types": ARRAY_TYPES, "enum32": ENUM32, "ref_types": REF_TYPES, "method_owners": NESTED_OWNERS,
                                                          "object_sizes":{"0x02000003": 8}, "arena_ref_writes": True,
                                                          "base_prefixes":{"0x02000002":"0x02000003"}, "unity_registry": True, "value_types": VALUES}), encoding="utf-8")
            entries = [{"assembly": "Assembly-CSharp.dll", "metadata_token": k,
                        "base_type": "System.Object", "full_name": v} for k, v in REF_TYPES.items()]
            entries[0].update(base_type="State", base_type_token="0x02000003")
            entries.append({"assembly": "Assembly-CSharp.dll", "metadata_token": "0x02000022",
                            "base_type": "System.Enum", "field_metadata": [
                                {"name": "value__", "static": False, "runtime_special_name": True, "signature_hex": "0608"}]})
            for token, name in (("0x02000030", "Word"), ("0x02000031", "Pair")):
                entries.append({"assembly": "Assembly-CSharp.dll", "metadata_token": token, "full_name": name,
                                "base_type": "System.ValueType", "layout_kind": "sequential",
                                "field_metadata": [dict(f, metadata_token=k, static=False)
                                                   for k, f in VALUE_FIELDS.items() if f["owner_token"] == token]})
            audited_types = path / "types.json"
            audited_types.write_text(json.dumps({"classes": entries}), encoding="utf-8")
            obj, elf = path / "out.o", path / "out.elf"
            cli = Path(__file__).resolve().parents[1] / "builder_cli.py"
            subprocess.run([sys.executable, str(cli), "cuphead", "arm11-aot", str(path / "methods.jsonl"), "--layout", str(path / "layout.json"),
                            "--output", str(obj), "--cc", shlex.join(compiler), "--type-index", str(audited_types),
                            *[arg for root in (ROOT, GETTER, SETTER, SHIFT, FLOAT_ORD, FLOAT_UNORD, FLOAT_STORE, NESTED, NESTED_CALL, INIT, BASE_CALL, REF_CAST, LOOKUP, EQUAL_NULL, DIRECTION_INIT, ARRAY_INIT) for arg in ("--method", hex(root))]], check=True)
            with obj.open("rb") as stream:
                header = ELFFile(stream)
                self.assertEqual(header.header.e_machine, "EM_ARM")
                self.assertEqual(header.header.e_type, "ET_REL")
                self.assertTrue(header.little_endian)
            script = path / "test.ld"
            script.write_text("ENTRY(cup_aot_06000001)\nSECTIONS { . = 0x10000; .text : { KEEP(*(.text*)) } }\n", encoding="utf-8")
            subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                            "-nostdlib", "-ffreestanding", "-O2", "-fno-sanitize=all", "-T", str(script),
                            str(obj), str(Path(__file__).with_name("native") / "cuphead_object_arena.c"),
                            str(Path(__file__).with_name("native") / "cuphead_unity_objects.c"), "-o", str(elf)], check=True)
            uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
            uc.ctl_set_cpu_model(UC_CPU_ARM_11MPCORE)
            uc.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
            with elf.open("rb") as stream:
                image = ELFFile(stream)
                segments = list(image.iter_segments(type="PT_LOAD"))
                low = min(s["p_vaddr"] for s in segments) & ~4095
                high = (max(s["p_vaddr"] + s["p_memsz"] for s in segments) + 4095) & ~4095
                uc.mem_map(low, high-low)
                for s in segments:
                    uc.mem_write(s["p_vaddr"], s.data())
                symbols = {s.name: s["st_value"] for s in image.get_section_by_name(".symtab").iter_symbols()}
            uc.mem_map(0x400000, 0x2000)
            stop = 0x401000
            receiver = 0x400000

            def invoke(symbol, arg0, arg1=0, arg2=0):
                uc.reg_write(UC_ARM_REG_SP, 0x402000)
                uc.reg_write(UC_ARM_REG_LR, stop)
                uc.reg_write(UC_ARM_REG_R0, arg0)
                uc.reg_write(UC_ARM_REG_R1, arg1)
                uc.reg_write(UC_ARM_REG_R2, arg2)
                uc.emu_start(symbols[symbol], stop, count=4000)
                from unicorn.arm_const import UC_ARM_REG_PC
                self.assertEqual(uc.reg_read(UC_ARM_REG_PC), stop)
                return uc.reg_read(UC_ARM_REG_R0)

            def run(token, arg0, arg1=0):
                return invoke(f"cup_aot_{token:08x}", arg0, arg1)

            self.assertEqual(run(ROOT, 0), 0xffffffff)
            self.assertEqual(run(ROOT, 7), 21)
            self.assertEqual(run(ROOT, 0x80000000), 0x80000000)
            self.assertEqual(run(SHIFT, 0x80000000, 33), 0xc0000000)
            self.assertEqual(run(SHIFT, 0x80000000, 32), 0x80000000)
            uc.mem_write(receiver, b"head\x11\x22\x33\x44")
            self.assertEqual(run(GETTER, receiver), 0x44332211)
            run(SETTER, receiver, 0x89abcdef)
            self.assertEqual(bytes(uc.mem_read(receiver, 8)), b"head\xef\xcd\xab\x89")

            for f, expected, unordered in ((0.5, 1, 1), (1.0, 0, 0), (2.0, 0, 0),
                                          (float("nan"), 0, 1), (float("-inf"), 1, 1)):
                with self.subTest(timer=f):
                    uc.mem_write(receiver+4, struct.pack("<f", f))
                    self.assertEqual(run(FLOAT_ORD, receiver, 1), expected)
                    self.assertEqual(run(FLOAT_UNORD, receiver, 1), unordered)
                    self.assertEqual(run(FLOAT_ORD, receiver, 0), 0)
            run(FLOAT_STORE, receiver)
            self.assertEqual(bytes(uc.mem_read(receiver+4, 4)), b"\x00\x00\x00\x80")

            child = receiver + 0x80
            uc.mem_write(receiver, struct.pack("<I", child) + b"root")
            uc.mem_write(child, b"next" + struct.pack("<I", 0x11223344))
            self.assertEqual(run(NESTED, receiver), 0x11223344)
            self.assertEqual(run(NESTED_CALL, receiver), 0x11223344)
            uc.mem_write(receiver, b"\x00" * 4)
            with self.assertRaises(UcError):
                run(NESTED, receiver)

            live = receiver + 0x200
            uc.mem_write(receiver, b"\x00"*4 + b"root")
            self.assertEqual(invoke("cup_rt_bind_arena", live, 32), 1)
            run(INIT, receiver, 0x0708090a)
            self.assertEqual(bytes(uc.mem_read(receiver, 8)), struct.pack("<I", live+8) + b"root")
            self.assertEqual(run(NESTED_CALL, receiver), 0x0708090a)
            self.assertEqual(invoke("cup_rt_store_ref", receiver, live+8, 0x02000004), 0)
            self.assertEqual(run(NESTED_CALL, receiver), 0x0708090a)

            cast_arena = receiver + 0x300
            self.assertEqual(invoke("cup_rt_bind_arena", cast_arena, 96), 1)
            subtype = invoke("cup_rt_new", 0x02000002, 8)
            same_name = invoke("cup_rt_new", 0x02000004, 8)
            self.assertEqual(run(REF_CAST, subtype), subtype)
            self.assertEqual(run(REF_CAST, same_name), 0)
            self.assertEqual(run(REF_CAST, 0), 0)
            uc.mem_write(subtype+4, struct.pack("<I", 1234))
            self.assertEqual(run(BASE_CALL, subtype), 1234)

            arena = receiver + 0x100
            uc.mem_write(arena, b"q" * 40)
            self.assertEqual(invoke("cup_rt_bind_arena", arena + 1, 32), 0)
            self.assertEqual(invoke("cup_rt_bind_arena", arena, 32), 1)
            child = invoke("cup_new_0600000c", 0x03040506)
            other = invoke("cup_new_0600000c", 0xa1b2c3d4)
            self.assertEqual((child, other), (arena+8, arena+24))
            self.assertEqual(bytes(uc.mem_read(arena, 16)),
                             struct.pack("<4I", 0x02000003, 8, 0, 0x03040506))
            self.assertEqual(bytes(uc.mem_read(arena+32, 8)), b"q"*8)
            uc.mem_write(receiver, struct.pack("<I", child) + b"root")
            self.assertEqual(run(NESTED_CALL, receiver), 0x03040506)
            self.assertEqual(invoke("cup_rt_new", 0x02000003, 8), 0)
            self.assertEqual(invoke("cup_rt_new", 0x06000003, 8), 0)
            self.assertEqual(invoke("cup_rt_new", 0x02000003, 0xffffffff), 0)
            with self.assertRaises(UcError):
                invoke("cup_new_0600000c", 99)

            array_arena = receiver + 0x800
            self.assertEqual(invoke("cup_rt_bind_arena", array_arena, 256), 1)
            uc.mem_write(array_arena, b"?" * 256)
            uc.mem_write(receiver, b"?" * 4 + b"keep")
            run(ARRAY_INIT, receiver)
            array = array_arena + 8
            self.assertEqual(bytes(uc.mem_read(receiver, 8)), struct.pack("<I", array) + b"keep")
            self.assertEqual(bytes(uc.mem_read(array, 208)), struct.pack("<II", 25, 8) + bytes(200))
            self.assertEqual(invoke("cup_rt_array_element", array, ARRAY_TAG, 0), array + 8)
            self.assertEqual(invoke("cup_rt_array_element", array, ARRAY_TAG, 24), array + 8 + 24*8)
            self.assertEqual(invoke("cup_rt_array_element", array, ARRAY_TAG, 25), 0)
            self.assertEqual(invoke("cup_rt_array_element", array, ARRAY_TAG + 1, 0), 0)
            for length, size in ((0xffffffff, 8), (0x7fffffff, 8), (25, 0), (25, 3), (25, 8)):
                self.assertEqual(invoke("cup_rt_new_array", ARRAY_TAG, length, size), 0)
            empty = invoke("cup_rt_new_array", ARRAY_TAG, 0, 8)
            self.assertEqual(empty, array + 216)
            self.assertEqual(invoke("cup_rt_array_element", empty, ARRAY_TAG, 0), 0)

            direction_payload = receiver + 0x280
            uc.mem_write(direction_payload, b"prefix!!" + b"?"*8 + b"suffix!!")
            invoke(f"cup_aot_{DIRECTION_INIT:08x}", direction_payload, 0xffffffff, 0x12345678)
            self.assertEqual(bytes(uc.mem_read(direction_payload, 24)),
                             b"prefix!!" + struct.pack("<II", 0xffffffff, 0x12345678) + b"suffix!!")

            unity_arena = receiver + 0x400
            self.assertEqual(invoke("cup_rt_bind_arena", unity_arena, 176), 1)
            anchor = invoke("cup_rt_new", 0x02000004, 8)
            motor = invoke("cup_rt_new", 0x02000002, 8)
            controller = invoke("cup_rt_new", 0x02000003, 8)
            unrelated_anchor = invoke("cup_rt_new", 0x02000004, 8)
            other_controller = invoke("cup_rt_new", 0x02000003, 8)
            self.assertEqual(invoke("cup_u_register", anchor, anchor), 1)
            self.assertEqual(invoke("cup_u_register", unrelated_anchor, unrelated_anchor), 1)
            self.assertEqual(invoke("cup_u_register", other_controller, unrelated_anchor), 1)
            self.assertEqual(invoke("cup_u_register", motor, anchor), 1)
            # The requester is also an assignable component, so attachment order
            # determines which match is returned. A different owner never matches.
            self.assertEqual(run(LOOKUP, motor), motor)
            self.assertEqual(invoke("cup_u_register", controller, anchor), 1)
            self.assertEqual(run(EQUAL_NULL, controller), 0)
            self.assertEqual(invoke("cup_u_finalize_destroy", controller), 1)
            self.assertEqual(run(EQUAL_NULL, controller), 1)
            self.assertEqual(run(EQUAL_NULL, 0), 1)
            self.assertEqual(invoke("cup_u_equal", controller, other_controller), 0)
            self.assertEqual(invoke("cup_u_finalize_destroy", anchor), 1)
            self.assertEqual(run(EQUAL_NULL, motor), 1)
            with self.assertRaises(UcError):
                run(LOOKUP, motor)


if __name__ == "__main__":
    unittest.main()
