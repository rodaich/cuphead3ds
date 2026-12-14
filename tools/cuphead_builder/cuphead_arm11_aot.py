#!/usr/bin/env python3
"""Ahead-of-time compilation of a checked scalar CIL subset to ARMv6K objects.

Inputs are local CUPHEAD-MANAGED-METHODS.jsonl files. Unsupported methods fail
instead of entering a stub. No game data, runtime or console package is emitted.
"""
from __future__ import annotations

import argparse
from collections import deque
import json
import os
import re
from pathlib import Path
import shlex
import subprocess
import tempfile


class Unsupported(ValueError):
    pass


SCALAR = {0x02, 0x08, 0x09}
TOKEN_MAX = 0x06FFFFFF
BIN = {"add": "+", "sub": "-", "mul": "*", "and": "&", "or": "|", "xor": "^"}
COMPARE = {
    "ceq": ("==", False), "cgt": (">", True), "cgt.un": (">", False),
    "clt": ("<", True), "clt.un": ("<", False),
    "beq": ("==", False), "bne.un": ("!=", False),
    **{op: (cmp, True) for op, cmp in (("bge", ">="), ("bgt", ">"), ("ble", "<="), ("blt", "<"))},
    **{op + ".un": (cmp, False) for op, cmp in (("bge", ">="), ("bgt", ">"), ("ble", "<="), ("blt", "<"))},
}
BRANCH = {"br", "brfalse", "brtrue", "switch"} | {op for op in COMPARE if op.startswith("b")}


def require(ok, message):
    if not ok:
        raise Unsupported(message)


def method_id(value):
    token = int(value, 0) if isinstance(value, str) else value
    require(type(token) is int and 0x06000001 <= token <= TOKEN_MAX, "expected a MethodDef token")
    return token


def compressed_uint(blob, index):
    require(index < len(blob), "truncated compressed integer")
    first = blob[index]
    if first < 0x80:
        return first, index + 1
    if first < 0xc0:
        width, mask, minimum = 2, 0x3f, 0x80
    elif first < 0xe0:
        width, mask, minimum = 4, 0x1f, 0x4000
    else:
        raise Unsupported("invalid compressed integer")
    require(index + width <= len(blob), "truncated compressed integer")
    value = (first & mask) << (8 * (width - 1))
    value |= int.from_bytes(blob[index+1:index+width], "big")
    require(value >= minimum, "noncanonical compressed integer")
    return value, index + width


def scalar_type(blob, index, enum32, value_types=None):
    require(index < len(blob), "truncated signature")
    marker = blob[index]
    if marker in SCALAR | {1, 0x0c}:
        return marker, index + 1
    if marker == 0x11:  # ELEMENT_TYPE_VALUETYPE, TypeDefOrRefEncoded follows.
        coded, end = compressed_uint(blob, index + 1)
        rid = coded >> 2
        require(coded & 3 in (0, 1) and 0 < rid <= 0xffffff, "expected a local TypeDef or bound TypeRef")
        tag = 0x02000000 if coded & 3 == 0 else 0x01000000
        token = f"0x{tag | rid:08x}"
        if enum32.get(token) in {"08", "09"}:
            return int(enum32[token], 16), end
        if token in (value_types or {}):
            return "val:" + token, end
        raise Unsupported(f"no verified int32 enum binding or value-type layout for {token}")
    raise Unsupported("signature must use bool, int32, uint32, single, a bound int32 enum, or a void return")


def class_token_at(blob, index, allow_external=False):
    coded, end = compressed_uint(blob, index)
    rid = coded >> 2
    require((coded & 3 == 0 or (allow_external and coded & 3 == 1))
            and 0 < rid <= 0xffffff, "expected a local class TypeDef or bound TypeRef")
    tag = 0x02000000 if coded & 3 == 0 else 0x01000000
    return f"0x{tag | rid:08x}", end


def local_class_token(blob):
    token, end = class_token_at(blob, 2)
    require(end == len(blob), "trailing bytes in reference field signature")
    return token


def is_ref(kind):
    return isinstance(kind, str) and kind.startswith("ref:")


def string_ref_token(ref_types):
    tokens=[token for token,name in ref_types.items() if name=="System.String"]
    require(len(tokens)==1, "unbound or ambiguous System.String reference ABI")
    return tokens[0]


def signature(record, enum32=None, ref_types=None, value_types=None):
    blob = bytes.fromhex(record.get("signature_hex") or "")
    require(len(blob) >= 3 and blob[0] in {0, 0x20} and blob[1] <= 32,
            "requires a non-generic default signature")
    enum32 = enum32 or {}
    ref_types = ref_types or {}

    def abi_type(index):
        if index < len(blob) and blob[index] == 0x0e:
            return "ref:" + string_ref_token(ref_types), index+1
        if index < len(blob) and blob[index] == 0x12:
            token, end = class_token_at(blob, index + 1, allow_external=True)
            require(token in ref_types, f"unbound class signature TypeDef {token}")
            return "ref:" + token, end
        return scalar_type(blob, index, enum32, value_types)

    result, index = abi_type(2)
    args = []
    for _ in range(blob[1]):
        param, index = abi_type(index)
        require(param != 1, "void is not a parameter type")
        args.append(param)
    require(index == len(blob), "trailing bytes in method signature")
    return tuple(args), result, bool(blob[0] & 0x20)


def is_value(marker):
    return isinstance(marker, str) and marker.startswith("val:")


def value_kind(marker):
    if is_ref(marker) or is_value(marker):
        return marker
    return "float" if marker == 0x0c else "value"


def ctype(marker):
    if is_value(marker):
        return "cup_v_" + marker[6:]
    if is_ref(marker):
        return "unsigned char *"
    return "void" if marker == 1 else "float" if marker == 0x0c else "u32"


def export_name(token):
    return f"cup_aot_{token:08x}"


def declaration(token, sig):
    args, result, instance = sig
    params = (["unsigned char *self"] if instance else []) + [f"{ctype(marker)} arg{i}" for i, marker in enumerate(args)]
    params = ", ".join(params) or "void"
    return f"{ctype(result)} {export_name(token)}({params})"


def read_methods(path, assembly):
    methods = {}
    with Path(path).open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            record = json.loads(line)
            if record.get("assembly") != assembly:
                continue
            token = method_id(record["metadata_token"])
            require(token not in methods, f"ambiguous MethodDef {token:#010x} in {assembly}")
            methods[token] = record
    return methods


def enums_from_type_index(index, assembly):
    bindings = {}
    seen = set()
    require(isinstance(index, dict) and isinstance(index.get("classes"), list), "invalid managed type index")
    for record in index["classes"]:
        if record.get("assembly") != assembly:
            continue
        token = record.get("metadata_token")
        if token is None:
            continue  # Old reports predate TypeDef token export.
        require(isinstance(token, str) and re.fullmatch(r"0x02[0-9a-f]{6}", token) and token != "0x02000000",
                "invalid TypeDef token in managed type index")
        require(token not in seen, f"ambiguous TypeDef {token} in {assembly}")
        seen.add(token)
        if record.get("base_type") != "System.Enum":
            continue
        storage = [f for f in record.get("field_metadata", []) if f.get("static") is False]
        if len(storage) != 1:
            continue
        value = storage[0]
        if value.get("name") == "value__" and value.get("runtime_special_name") is True:
            sig = value.get("signature_hex")
            if sig in ("0608", "0609"):
                bindings[token] = sig[2:]
    return bindings


def reachable_base(child, base, prefixes):
    seen = set()
    while child is not None and child not in seen:
        if child == base:
            return True
        seen.add(child)
        child = prefixes.get(child)
    return False


def check_prefixes(prefixes, index, assembly, ref_types):
    classes = {x.get("metadata_token"): x for x in index["classes"] if x.get("assembly") == assembly}
    names = {}
    for tok, row in classes.items():
        names.setdefault(row.get("full_name"), []).append(tok)
    for child, base in prefixes.items():
        require(child in ref_types and base in ref_types and not reachable_base(base, child, prefixes),
                "invalid or cyclic class prefix relationship")
        row = classes[child]
        base_ids = ([row["base_type_token"]] if row.get("base_type_token")
                    else names.get(row.get("base_type"), []))
        require(base_ids == [base] and row.get("base_type") == classes[base]["full_name"],
                "class prefix relationship disagrees with audited base TypeDef")


def check_external_types(externals, index, assembly):
    refs = {x["metadata_token"]: x for x in index.get("type_references", []) if x["assembly"] == assembly}
    for token, name in externals.items():
        require(name in ("UnityEngine.Vector2", "UnityEngine.GameObject", "UnityEngine.Transform", "UnityEngine.Collider2D", "UnityEngine.BoxCollider2D")
                and token in refs and refs[token].get("full_name") == name
                and refs[token].get("scope_assembly") == ("UnityEngine.Physics2DModule" if name in {"UnityEngine.Collider2D", "UnityEngine.BoxCollider2D"} else "UnityEngine.CoreModule"),
                "external TypeRef is not an audited supported UnityCore type")


def check_value_types(bindings, index, assembly, enum32, fields, externals=None):
    classes = {x.get("metadata_token"): x for x in index["classes"] if x.get("assembly") == assembly}
    for token, size in bindings.items():
        if token.startswith("0x01"):
            require((externals or {}).get(token) == "UnityEngine.Vector2" and size == 8,
                    "only a verified 8-byte Unity Vector2 is supported externally")
            continue
        row = classes.get(token)
        require(row is not None and row.get("base_type") == "System.ValueType"
                and row.get("layout_kind") == "sequential",
                f"{token} is not an audited sequential value type")
        offset = 0
        for f in row.get("field_metadata", []):
            if f.get("static") is True:
                continue
            require(f.get("static") is False, "missing audited value-type field flags")
            blob = bytes.fromhex(f["signature_hex"])
            require(blob[:1] == b"\x06", "invalid audited value-type field signature")
            marker, end = scalar_type(blob, 1, enum32, bindings)
            require(end == len(blob) and (marker in (0x08, 0x09) or is_value(marker)),
                    "value-type fields must be word-sized integers or bound aggregates")
            if is_value(marker):
                child = marker[4:]
                require(child != token and bindings[child] < size,
                        "recursive or oversized value-type child")
                width = bindings[child]
            else:
                width = 4
            field = fields.get(f["metadata_token"])
            if field is not None:
                require(field.get("owner_token") == token and field.get("offset") == offset
                        and field.get("object_size") == size and field.get("signature_hex") == f["signature_hex"],
                        "value-type field binding disagrees with audited sequential layout")
            offset += width
        require(offset == size, "value-type size disagrees with audited fields")


def normalize(op):
    if op.endswith(".s") and op[:-2] in BRANCH - {"switch"}:
        return op[:-2]
    if op in {"ldarg.s", "starg.s"}:
        return op[:-2]
    return op


def load_arg(index, operand):
    # Old dumps stringify dncil.Argument as “argument(0x0000)”.
    if isinstance(operand, str) and operand.startswith("argument(") and operand.endswith(")"):
        try:
            operand = int(operand[9:-1], 0)
        except ValueError as exc:
            raise Unsupported("invalid argument index") from exc
    require(type(operand) is int and 0 <= operand < index, "invalid argument index")
    return operand


def compare_float(op, lhs, rhs):
    relation = COMPARE[op][0]
    inverse = {">": "<=", ">=": "<", "<": ">=", "<=": ">"}
    # Ordered relations in C are false for NaN. CIL *.un comparisons accept
    # unordered operands as well; invert the opposite *ordered* predicate.
    if op.endswith(".un") and relation in inverse:
        return f"!({lhs} {inverse[relation]} {rhs})"
    return f"({lhs} {relation} {rhs})"


def compare(op, lhs, rhs):
    cmp, signed = COMPARE[op]
    if signed:
        # Bias unsigned values so comparison has CIL's signed ordering,
        # without implementation-defined casts of out-of-range integers.
        lhs, rhs = f"({lhs} ^ 0x80000000u)", f"({rhs} ^ 0x80000000u)"
    return f"{lhs} {cmp} {rhs}"


def declaring_type(token, record, method_owners):
    audited = record.get("declaring_type_token")
    supplied = method_owners.get(f"0x{token:08x}")
    require(not audited or not supplied or audited == supplied,
            "method owner token disagrees with managed metadata")
    return audited or supplied


def verified_method_flag(record, key, flag, expected):
    flags = record.get("method_flags") or ""
    if not isinstance(flags, str):
        return False
    legacy = re.findall(rf"^\s*{flag}[ \t]+(True|False)[ \t]*$", flags, re.MULTILINE)
    value = record.get(key)
    if value is not None:
        return value is expected and (not legacy or legacy == [str(expected)])
    return legacy == [str(expected)]


def nonvirtual_instance(record):
    """Only a proven nonvirtual instance MethodDef may lower directly."""
    return (verified_method_flag(record, "is_virtual", "mdVirtual", False)
            and verified_method_flag(record, "is_static", "mdStatic", False))


def final_virtual_instance(record):
    """A final virtual class MethodDef cannot be overridden in its slot."""
    return (verified_method_flag(record, "is_virtual", "mdVirtual", True)
            and verified_method_flag(record, "is_final", "mdFinal", True)
            and verified_method_flag(record, "is_static", "mdStatic", False))


def locals_signature(token, record, enum32, overrides, ref_types=None):
    audited = record.get("local_signature_hex")
    supplied = overrides.get(f"0x{token:08x}")
    require(audited is None or supplied is None or audited == supplied,
            "local signature conflicts with managed metadata")
    data = audited if audited is not None else supplied
    if not data:
        return ()
    blob = bytes.fromhex(data)
    require(blob and blob[0] == 7, "expected a CLI local signature")
    count, index = compressed_uint(blob, 1)
    require(count <= 256, "too many local slots for this backend")
    slots = []
    for _ in range(count):
        if index < len(blob) and blob[index] == 0x0e:
            marker = "ref:" + string_ref_token(ref_types or {})
            index += 1
        elif index < len(blob) and blob[index] == 0x12:
            class_token, index = class_token_at(blob, index + 1, allow_external=True)
            require(class_token in (ref_types or {}), f"unbound local reference type {class_token}")
            marker = "ref:" + class_token
        else:
            marker, index = scalar_type(blob, index, enum32)
            require(marker in {0x08, 0x09, 0x0c}, "requires int32, enum32, single, or a bound class local")
        slots.append(marker)
    require(index == len(blob), "trailing bytes in local signature")
    return tuple(slots)


def verify_local_reads(edges, reads, writes, count, initialized):
    """Reject uninitialized loads, including loads on just one branch."""
    if not reads or initialized:
        return
    incoming = {i: (1 << count) - 1 for i in edges}
    incoming[0] = 0
    todo = deque([0])
    visited = set()
    while todo:
        i = todo.popleft()
        visited.add(i)
        assigned = incoming[i] | ((1 << writes[i]) if i in writes else 0)
        for j in edges[i]:
            known = incoming[j] & assigned
            if known != incoming[j] or j not in visited:
                incoming[j] = known
                todo.append(j)
    require(all(incoming[i] & (1 << slot) for i, slot in reads.items()),
            "load of a local that is not definitely initialized")


def verified_object_base_call(operand):
    return (isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "MemberRef"
            and operand.get("symbol") == "System.Object::.ctor"
            and operand.get("signature_hex") == "200001"
            and operand.get("scope_assembly") == "mscorlib"
            and operand.get("scope_public_key_token") == "b77a5c561934e089")


def ctor_declaration(token, sig):
    args = sig[0]
    params = ", ".join(f"{ctype(marker)} arg{i}" for i, marker in enumerate(args)) or "void"
    return f"unsigned char *cup_new_{token:08x}({params})"


def ctor_factory(token, record, sig, fields, ref_types, method_owners, object_sizes):
    args, result, instance = sig
    owner = declaring_type(token, record, method_owners)
    require(record.get("name") == ".ctor" and result == 1 and instance
            and nonvirtual_instance(record), "factory requires a nonvirtual instance .ctor")
    require(owner in ref_types and ref_types[owner] == record.get("type") and owner in object_sizes,
            "factory requires a bound class TypeDef and payload size")
    size = object_sizes[owner]
    require(type(size) is int and 0 < size <= 0x7fffffff, "invalid native payload size")
    for bound in fields.values():
        if bound.get("owner_token") == owner or (bound.get("owner_token") is None and bound.get("owner") == record.get("type")):
            require(bound.get("object_size") == size, "field binding and factory payload size disagree")
    instructions = record.get("instructions") or []
    base_calls = [i for i, op in enumerate(instructions)
                  if op["opcode"] == "call" and verified_object_base_call(op.get("operand"))]
    require(len(instructions) >= 3 and instructions[-1]["opcode"] == "ret"
            and len(base_calls) == 1 and base_calls[0] > 0
            and instructions[base_calls[0]-1]["opcode"] == "ldarg.0"
            and all(normalize(i["opcode"]) not in BRANCH | {"ret"} for i in instructions[:-1]),
            "factory requires a straight-line constructor with a verified System.Object base call")
    arguments = "".join(f", arg{i}" for i in range(len(args)))
    return "\n".join([ctor_declaration(token, sig) + " {",
        f"    unsigned char *obj = cup_rt_new({owner}u, {size}u);",
        "    if (!obj) __builtin_trap();",
        f"    {export_name(token)}(obj{arguments});", "    return obj;", "}"])



def unity_equality(operand):
    return (isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "MemberRef" and operand.get("symbol") == "UnityEngine.Object::op_Equality"
            and operand.get("scope_assembly") == "UnityEngine.CoreModule"
            and operand.get("signature_hex") == "000202128205128205")


def unity_public_member(operand, symbol, sig=None):
    return (isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "MemberRef"
            and operand.get("symbol") == symbol
            and operand.get("scope_assembly") in ("UnityEngine.CoreModule", "UnityEngine")
            and (sig is None or operand.get("signature_hex") == sig))


def core_interface_member(operand, symbol, sig):
    return (isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "MemberRef" and operand.get("symbol") == symbol
            and operand.get("scope_assembly") == "mscorlib"
            and operand.get("scope_public_key_token") == "b77a5c561934e089"
            and operand.get("signature_hex") == sig)


def unity_coroutine_types(operand, externals):
    if not unity_public_member(operand, "UnityEngine.MonoBehaviour::StartCoroutine"):
        return None
    blob = bytes.fromhex(operand.get("signature_hex") or "")
    require(blob[:3] == b"\x20\x01\x12", "unexpected StartCoroutine signature")
    result, at = class_token_at(blob, 3, allow_external=True)
    require(at < len(blob) and blob[at] == 0x12, "StartCoroutine needs an iterator reference")
    iterator, end = class_token_at(blob, at + 1, allow_external=True)
    require(end == len(blob) and externals.get(result) == "UnityEngine.Coroutine"
            and externals.get(iterator) == "System.Collections.IEnumerator",
            "unverified coroutine reference ABI")
    return result, iterator


def unity_game_object_type(operand, externals):
    if not unity_public_member(operand, "UnityEngine.Component::get_gameObject"):
        return None
    blob = bytes.fromhex(operand.get("signature_hex") or "")
    require(blob[:3] == b"\x20\x00\x12", "unexpected Component.gameObject signature")
    token, end = class_token_at(blob, 3, allow_external=True)
    require(end == len(blob) and externals.get(token) == "UnityEngine.GameObject",
            "unverified GameObject reference ABI")
    return token


def unity_transform_type(operand, externals):
    if not (isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "MemberRef"
            and operand.get("symbol") == "UnityEngine.Component::get_transform"
            and operand.get("scope_assembly") == "UnityEngine.CoreModule"):
        return None
    blob = bytes.fromhex(operand.get("signature_hex") or "")
    require(blob[:3] == b"\x20\x00\x12", "unexpected Component.get_transform signature")
    token, end = class_token_at(blob, 3, allow_external=True)
    require(end == len(blob) and externals.get(token) == "UnityEngine.Transform",
            "unverified Transform reference ABI")
    return token


def unity_component_type(operand, ref_types, externals=None):
    if not (isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "MethodSpec"
            and operand.get("declaring_symbol") == "UnityEngine.Component::GetComponent"
            and operand.get("scope_assembly") == "UnityEngine.CoreModule"
            and operand.get("signature_hex") == "3001001e00"):
        return None
    signature = bytes.fromhex(operand.get("instantiation_hex") or "")
    require(signature[:3] == b"\x0a\x01\x12", "GetComponent requires one local class argument")
    token, end = class_token_at(signature, 3, allow_external=True)
    require(end == len(signature) and token in ref_types, f"unbound GetComponent class TypeDef {token}")
    require(not token.startswith("0x01") or (externals or {}).get(token) in {"UnityEngine.Transform", "UnityEngine.Collider2D"},
            "unsupported external GetComponent type")
    return token

def unity_resource_type(operand, ref_types, resource_types):
    """Lower only the audited generic Resources.Load(string) signature."""
    if not (isinstance(operand,dict) and operand.get("kind")=="metadata_token"
            and operand.get("table")=="MethodSpec"
            and operand.get("declaring_symbol")=="UnityEngine.Resources::Load"
            and operand.get("scope_assembly")=="UnityEngine.CoreModule"
            and operand.get("signature_hex")=="1001011e000e"):
        return None
    blob=bytes.fromhex(operand.get("instantiation_hex") or "")
    require(blob[:3]==b"\x0a\x01\x12","Resources.Load requires one class type argument")
    token,end=class_token_at(blob,3,allow_external=True)
    require(end==len(blob) and token in ref_types and token in resource_types,
            "Resources.Load requires an audited resource reference type")
    return token

def unity_instantiate_type(operand, ref_types, instantiate_types):
    """Only lower the exact generic one-argument overload and registered factories."""
    if not (isinstance(operand,dict) and operand.get("kind")=="metadata_token"
            and operand.get("table")=="MethodSpec"
            and operand.get("declaring_symbol")=="UnityEngine.Object::Instantiate"
            and operand.get("scope_assembly")=="UnityEngine.CoreModule"
            and operand.get("signature_hex")=="1001011e001e00"):
        return None
    blob=bytes.fromhex(operand.get("instantiation_hex") or "")
    require(blob[:3]==b"\x0a\x01\x12","Instantiate requires one class type argument")
    token,end=class_token_at(blob,3,allow_external=False)
    require(end==len(blob) and token in ref_types and token in instantiate_types,
            "Instantiate requires a registered typed factory")
    return token

def list_element(type_spec):
    blob = bytes.fromhex(type_spec)
    require(blob[:2] == b"\x15\x12", "expected a closed generic class")
    ref, at = compressed_uint(blob, 2)
    count, at = compressed_uint(blob, at)
    require(ref & 3 == 1 and ref >> 2 > 0 and count == 1 and at < len(blob) and blob[at] == 0x12,
            "requires a generic TypeRef with one class argument")
    token, at = class_token_at(blob, at + 1, allow_external=True)
    require(at == len(blob), "trailing closed reference list signature data")
    return token


def closed_list_ctor(operand, lists):
    if not (isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "MemberRef"
            and operand.get("declaring_symbol") == "System.Collections.Generic.List`1::.ctor"
            and operand.get("scope_assembly") == "mscorlib"
            and operand.get("scope_public_key_token") == "b77a5c561934e089"
            and operand.get("signature_hex") == "200001"):
        return None
    spec = operand.get("owner_type_spec_hex")
    require(spec in lists, "closed list is not bound in the native layout")
    return lists[spec]


def unity_vector2_zero(operand, externals, value_types):
    if not (isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "MemberRef" and operand.get("symbol") == "UnityEngine.Vector2::get_zero"
            and operand.get("scope_assembly") == "UnityEngine.CoreModule"):
        return None
    blob = bytes.fromhex(operand.get("signature_hex") or "")
    require(blob[:3] == b"\x00\x00\x11", "unexpected UnityEngine.Vector2::get_zero signature")
    token, end = class_token_at(blob, 3, allow_external=True)
    require(end == len(blob) and externals.get(token) == "UnityEngine.Vector2" and value_types.get(token) == 8,
            "unverified external Unity Vector2 ABI")
    return token

def lower_method(token, record, get_sig, methods, fields, enum32, ref_types, method_owners,
                 local_signatures, factories, object_sizes, arena_ref_writes, base_prefixes, test_types,
                 unity_registry, lookup_types, store_types, value_types, closed_lists, externals, array_types, virtual_dispatch=None, static_fields=None, resource_types=None, interface_returns=None, instantiate_types=None):
    static_fields = static_fields or {}
    resource_types = resource_types or set()
    instantiate_types = instantiate_types or set()
    interface_returns = interface_returns or set()
    virtual_dispatch = virtual_dispatch or {}
    require(record.get("body_status") == "decoded", "method body was not decoded")
    require(record.get("exception_handlers") == [], "exception handlers or unknown exception metadata")
    markers, result, instance = get_sig(token)
    nargs, returns = len(markers), result != 1
    items = record.get("instructions") or []
    require(bool(items), "missing method body")
    offsets = [i["offset"] for i in items]
    require(all(type(x) is int and x >= 0 for x in offsets)
            and all(a < b for a, b in zip(offsets, offsets[1:])), "invalid instruction offsets")
    positions = {offset: i for i, offset in enumerate(offsets)}
    locals_ = locals_signature(token, record, enum32, local_signatures, ref_types)
    edges, reads, writes = {}, {}, {}
    states = {0: ()}
    pending = deque([0])
    code = {}
    max_height = 0
    float_slots = set()
    ref_slots = set()
    value_slots = set()
    own_token = declaring_type(token, record, method_owners)
    dependencies = set()

    while pending:
        i = pending.popleft()
        ins = items[i]
        raw = ins["opcode"]
        op = normalize(raw)
        operand = ins.get("operand")
        types = states[i]
        height = len(types)
        drops = adds = 0
        required = None
        pushed = None
        statement = ""
        successors = [i + 1]

        def stack(depth, kind="value"):
            if kind == "null":
                return "0"
            if kind == "self":
                return "self"
            if is_value(kind):
                return f"v_{kind[6:]}_{height-depth}"
            prefix = "p" if is_ref(kind) else "f" if kind == "float" else "s"
            return f"{prefix}_{height - depth}"

        def predicate():
            require(height >= 2, "evaluation stack underflow")
            left, right = types[-2:]
            def object_reference(kind):
                return kind in {"null", "self"} or is_ref(kind)
            if object_reference(left) and object_reference(right):
                require(op in {"ceq", "beq", "bne.un"}, "unsupported ordered reference comparison")
                return (left, right), compare(op, stack(2, left), stack(1, right))
            require(left == right and right in {"value", "float"},
                    "unsupported operand types for comparison")
            return (right, right), (compare_float if right == "float" else compare)(op, stack(2, right), stack(1, right))

        def target():
            require(type(operand) is int and operand in positions, "invalid branch target")
            return positions[operand]

        try:
            if op == "nop":
                pass
            elif op == "ldarg" or op in {f"ldarg.{k}" for k in range(4)}:
                index = load_arg(nargs + int(instance), operand if op == "ldarg" else int(op[-1]))
                adds = 1
                if instance and index == 0:
                    pushed = ("self",)
                else:
                    param = index - int(instance)
                    kind = value_kind(markers[param])
                    pushed = (kind,)
                    statement = f"{stack(0, kind)} = arg{param};"
            elif op == "starg":
                index = load_arg(nargs + int(instance), operand)
                require(not instance or index != 0, "starg cannot replace the receiver in this backend")
                require(height >= 1, "evaluation stack underflow")
                param = index - int(instance)
                marker = markers[param]
                require(marker != 0x02, "boolean argument stores require explicit storage-width semantics")
                kind = value_kind(marker)
                drops, required = 1, (kind,)
                statement = f"arg{param} = {stack(1, types[-1])};"
            elif op in {"ldc.i4", "ldc.i4.s", "ldc.i4.m1", *(f"ldc.i4.{k}" for k in range(9))}:
                if op.endswith(".m1"):
                    number = -1
                elif op in {"ldc.i4", "ldc.i4.s"}:
                    number = operand
                else:
                    number = int(op[-1])
                low, high = (-128, 127) if op.endswith(".s") else (-(1 << 31), (1 << 31) - 1)
                require(type(number) is int and low <= number <= high, "invalid int32 literal")
                adds, statement = 1, f"{stack(0)} = 0x{number & 0xffffffff:08x}u;"
            elif re.fullmatch(r"(?:ldloc|stloc)(?:\.[0-3s])?", op):
                require(locals_, "local operation requires the method's CLR local signature")
                if op.endswith((".0", ".1", ".2", ".3")):
                    index = int(op[-1])
                elif isinstance(operand, str) and re.fullmatch(r"local\(0x[0-9a-fA-F]+\)", operand):
                    index = int(operand[6:-1], 16)
                else:
                    index = operand
                require(type(index) is int and 0 <= index < len(locals_), "invalid local index")
                kind = value_kind(locals_[index])
                if op.startswith("ldloc"):
                    reads[i] = index
                    adds, pushed = 1, (kind,)
                    statement = f"{stack(0, kind)} = local_{index};"
                else:
                    writes[i] = index
                    require(height >= 1, "evaluation stack underflow")
                    drops, required = 1, (kind,)
                    statement = f"local_{index} = {stack(1, types[-1])};"
            elif op == "ldc.r4":
                encoded = bytes.fromhex(ins.get("bytes") or "")
                require(len(encoded) == 5 and encoded[0] == 0x22, "ldc.r4 requires the original binary32 literal")
                bits = int.from_bytes(encoded[1:], "little")
                adds, pushed = 1, ("float",)
                statement = f"{stack(0, 'float')} = cup_f32(0x{bits:08x}u);"
            elif op == "ldstr":
                require(isinstance(operand,dict) and operand.get("kind")=="metadata_token"
                        and operand.get("table")=="UserString", "ldstr requires a user-string metadata token")
                rid=operand.get("rid")
                require(type(rid) is int and 0<rid<=0xffffff, "invalid user-string token")
                kind="ref:"+string_ref_token(ref_types)
                adds, pushed=1,(kind,)
                dest=stack(0,kind)
                statement=f"{dest} = cup_rt_get_string(0x{0x70000000|rid:08x}u); if (!{dest}) __builtin_trap();"
            elif op == "ldnull":
                adds, pushed = 1, ("null",)
            elif op == "dup":
                require(height >= 1, "evaluation stack underflow")
                drops, adds = 1, 2
                required, pushed = (types[-1],), (types[-1], types[-1])
                if types[-1] not in {"self", "null"}:
                    statement = f"{stack(0, types[-1])} = {stack(1, types[-1])};"
            elif op == "pop":
                require(height >= 1, "evaluation stack underflow")
                drops, required = 1, (types[-1],)
            elif op in {"ldsfld", "stsfld"}:
                field_token, owner, marker = static_field_type(operand, static_fields, enum32, ref_types)
                kind = value_kind(marker)
                args = f"{owner}u, {field_token}u"
                if is_ref(kind):
                    args += f", {kind[4:]}u"
                suffix = "ref" if is_ref(kind) else "u32"
                if op == "ldsfld":
                    adds, pushed = 1, (kind,)
                    expr = f"cup_rt_load_static_{suffix}({args})"
                    if marker == 2: expr = f"({expr} != 0)"
                    if kind == "float": expr = f"cup_f32({expr})"
                    statement = f"{stack(0,kind)} = {expr};"
                else:
                    require(not static_fields[field_token].get("init_only") or
                            (record.get("name")==".cctor" and own_token==owner),
                            "readonly static field store outside its type initializer")
                    require(height >= 1, "static store requires a value")
                    drops, required = 1, (kind,)
                    expr = stack(1,types[-1])
                    if marker == 2: expr = f"({expr} != 0)"
                    if kind == "float": expr = f"cup_u32({expr})"
                    statement = f"cup_rt_store_static_{suffix}({args}, {expr});"
            elif op in {"ldfld", "stfld"}:
                obj_depth = 1 if op == "ldfld" else 2
                require(height >= obj_depth, "evaluation stack underflow")
                objkind = types[-obj_depth]
                require(objkind == "self" or is_ref(objkind), "field access requires a typed object receiver")
                owner_token = own_token if objkind == "self" else objkind[4:]
                owner_name = record.get("type") if objkind == "self" else ref_types[owner_token]
                offset, width, marker = field_layout(owner_name, owner_token, operand, fields, enum32, ref_types, is_ref(objkind), value_types, closed_lists, externals, array_types)
                kind = marker if is_ref(marker) else value_kind(marker)
                obj = "self" if objkind == "self" else stack(obj_depth, objkind)
                guard = "" if objkind == "self" else f"if (!{obj}) __builtin_trap();\n    "
                slot = f"({obj} + {offset}u)"
                if op == "ldfld":
                    drops, adds, required, pushed = 1, 1, (objkind,), (kind,)
                    expr = f"({slot}[0] != 0)" if width == 1 else " | ".join(
                        f"((u32){slot}[{byte}] << {8*byte})" for byte in range(4))
                    if is_value(kind):
                        words = [" | ".join(f"((u32){slot}[{word*4+byte}] << {8*byte})" for byte in range(4))
                                 for word in range(width // 4)]
                        statement = guard + " ".join(f"{stack(1, kind)}.w[{n}] = {x};" for n, x in enumerate(words))
                    else:
                        if kind == "float":
                            expr = f"cup_f32({expr})"
                        elif is_ref(kind):
                            expr = f"cup_ref({expr})"
                        statement = f"{guard}{stack(1, kind)} = {expr};"
                else:
                    drops, required = 2, (objkind, kind)
                    if is_ref(kind) and externals.get(kind[4:]) in {"UnityEngine.Transform", "UnityEngine.Collider2D"}:
                        require(arena_ref_writes and unity_registry, "Transform stores require native runtime")
                        ref_expr = stack(1, types[-1])
                        tag = "0x02fffffdu" if externals.get(kind[4:]) == "UnityEngine.Collider2D" else "0x02fffffeu"
                        statement = f"{guard}if (!cup_rt_store_ref({slot}, {ref_expr}, {tag})) __builtin_trap();"
                    elif is_ref(kind) and kind[4:].startswith("0x01"):
                        require(externals.get(kind[4:]) == "UnityEngine.GameObject" and height >= 2,
                                "only nullable opaque GameObject fields are supported")
                        expr = stack(1, types[-1])
                        guard += f"if ({expr}) {{ __builtin_trap(); }} "
                        statement = guard + " ".join(f"{slot}[{i}] = 0;" for i in range(4))
                    elif is_ref(kind):
                        require(arena_ref_writes, "managed reference stores require the runtime write barrier")
                        require(height >= 2, "reference store requires its value")
                        ref_expr = stack(1, types[-1])
                        if base_prefixes:
                            store_types.add(kind[4:])
                            statement = f"{guard}cup_store_{kind[6:]}({slot}, {ref_expr});"
                        else:
                            statement = f"{guard}if (!cup_rt_store_ref({slot}, {ref_expr}, {kind[4:]}u)) __builtin_trap();"
                    elif is_value(kind):
                        statement = guard + " ".join(
                            f"{slot}[{byte}] = (unsigned char)({stack(1,kind)}.w[{byte//4}] >> {8*(byte%4)});"
                            for byte in range(width))
                    elif width == 1:
                        statement = f"{guard}{slot}[0] = ({stack(1)} != 0);"
                    else:
                        source = stack(1, kind)
                        if kind == "float":
                            source = f"cup_u32({source})"
                        statement = guard + " ".join(f"{slot}[{byte}] = (unsigned char)({source} >> {8*byte});"
                                                     for byte in range(4))
            elif op in BIN:
                require(height >= 2, "evaluation stack underflow")
                kind = types[-1]
                require(kind == "value" or (kind == "float" and op in {"add", "sub", "mul"}),
                        "unsupported arithmetic operand type")
                drops, adds = 2, 1
                required, pushed = (kind, kind), (kind,)
                statement = f"{stack(2, kind)} = {stack(2, kind)} {BIN[op]} {stack(1, kind)};"
            elif op in {"add.ovf", "sub.ovf", "mul.ovf", "add.ovf.un", "sub.ovf.un", "mul.ovf.un"}:
                require(height >= 2 and types[-2:] == ("value", "value"),
                        "checked integer arithmetic requires two int32 operands")
                drops, adds = 2, 1
                helper = "cup_checked_" + op.replace(".", "_")
                statement = f"{stack(2)} = {helper}({stack(2)}, {stack(1)});"
            elif op in {"neg", "not"}:
                require(height >= 1, "evaluation stack underflow")
                kind = types[-1]
                require(kind == "value" or (kind == "float" and op == "neg"),
                        "unsupported unary arithmetic operand type")
                drops = adds = 1
                required = pushed = (kind,)
                prefix = "-" if kind == "float" else "0u - " if op == "neg" else "~"
                statement = f"{stack(1, kind)} = {prefix}{stack(1, kind)};"
            elif op == "conv.r4":
                require(height >= 1 and types[-1] in {"value", "float"},
                        "conv.r4 requires an int32 or binary32 operand")
                kind = types[-1]
                drops = adds = 1
                required, pushed = (kind,), ("float",)
                if kind == "value":
                    slot = stack(1)
                    statement = (f"{stack(1, 'float')} = ({slot} >> 31) ? "
                                 f"-(float)(0u - {slot}) : (float){slot};")
            elif op in {"conv.i4", "conv.u4"} and height >= 1 and types[-1] == "float":
                drops = adds = 1
                required, pushed = ("float",), ("value",)
                source = stack(1, "float")
                if op == "conv.i4":
                    lower, upper, cast = "-2147483648.0f", "2147483648.0f", "(u32)(int)"
                    guard = f"{source} >= {lower} && {source} < {upper}"
                else:
                    # C truncates toward zero: (-1, 0) is representable.
                    lower, upper, cast = "-1.0f", "4294967296.0f", "(u32)"
                    guard = f"{source} > {lower} && {source} < {upper}"
                # Out-of-range and NaN conversions are not portable; this
                # restricted backend traps rather than invoking undefined C.
                statement = (f"if (!({guard})) {{ __builtin_trap(); }} "
                             f"{stack(1)} = {cast}{source};")
            elif op in {"conv.i1", "conv.u1", "conv.i2", "conv.u2", "conv.i4", "conv.u4"}:
                require(height >= 1 and types[-1] == "value", "integer conversion requires an int32 operand")
                drops = adds = 1
                width = 8 * int(op[-1])
                slot = stack(1)
                if width < 32:
                    mask, sign = (1 << width) - 1, 1 << (width - 1)
                    narrowed = f"({slot} & 0x{mask:x}u)"
                    if op.startswith("conv.i"):
                        narrowed = f"(({narrowed} ^ 0x{sign:x}u) - 0x{sign:x}u)"
                    statement = f"{slot} = {narrowed};"
            elif op in {"div", "div.un", "rem", "rem.un"}:
                require(height >= 2 and types[-2:] == ("value", "value"),
                        "integer division requires two int32 operands")
                drops, adds = 2, 1
                left, right = stack(2), stack(1)
                if op.endswith(".un"):
                    operator = "/" if op == "div.un" else "%"
                    statement = f"if (!{right}) {{ __builtin_trap(); }} {left} = {left} {operator} {right};"
                else:
                    statement = f"{left} = cup_signed_{op}({left}, {right});"
            elif op in {"shl", "shr.un", "shr"}:
                drops, adds = 2, 1
                shift, value = f"({stack(1)} & 31u)", stack(2)
                if op == "shr":
                    expr = f"({value} >> {shift}) | ((0u - ({value} >> 31)) & ~(0xffffffffu >> {shift}))"
                else:
                    expr = f"{value} {'<<' if op == 'shl' else '>>'} {shift}"
                statement = f"{value} = {expr};"
            elif op in COMPARE and op not in BRANCH:
                drops, adds = 2, 1
                required, expr = predicate()
                statement = f"{stack(2)} = {expr};"
            elif op == "switch":
                require(height >= 1 and types[-1] == "value",
                        "switch requires an int32 selector")
                require(isinstance(operand, list) and len(operand) <= 4096 and
                        all(type(offset) is int and offset in positions for offset in operand),
                        "invalid switch target table")
                drops = 1
                destinations = [positions[offset] for offset in operand]
                successors = list(dict.fromkeys([i + 1, *destinations]))
                cases = " ".join(f"case {case}u: goto L{dest};"
                                 for case, dest in enumerate(destinations))
                statement = f"switch ({stack(1)}) {{ {cases} default: break; }}"
            elif op in BRANCH:
                dest = target()
                if op == "br":
                    successors = [dest]
                    statement = f"goto L{dest};"
                else:
                    successors = [i + 1, dest]
                    if op in {"brtrue", "brfalse"}:
                        require(height >= 1, "evaluation stack underflow")
                        kind = types[-1]
                        require(kind in {"value", "null", "self"} or is_ref(kind),
                                "conditional branch requires an integer or object reference")
                        drops, required = 1, (kind,)
                        expr = f"{'!' if op == 'brfalse' else ''}{stack(1, kind)}"
                    else:
                        drops = 2
                        required, expr = predicate()
                    statement = f"if ({expr}) goto L{dest};"
            elif op in {"isinst", "castclass"}:
                require(height and (types[-1] in {"self", "null"} or is_ref(types[-1])), f"{op} requires an object")
                require(isinstance(operand, dict) and operand.get("kind") == "metadata_token"
                        and operand.get("table") in {"TypeDef", "TypeRef"}, f"{op} requires an audited class token")
                require(op != "castclass" or operand["table"] == "TypeDef",
                        "castclass requires an audited local class")
                rid = operand.get("rid")
                require(type(rid) is int and 0 < rid <= 0xffffff, "invalid isinst TypeDef RID")
                target_type = f"0x{(0x02000000 if operand['table'] == 'TypeDef' else 0x01000000) | rid:08x}"
                require(target_type in ref_types and ref_types[target_type] == operand.get("symbol"),
                        "unbound isinst class TypeDef")
                old, kind = types[-1], "ref:" + target_type
                obj = "self" if old == "self" else stack(1, old)
                drops = adds = 1
                required, pushed = (old,), (kind,)
                if operand["table"] == "TypeRef":
                    tag = {"UnityEngine.Transform": "0x02fffffeu", "UnityEngine.Collider2D": "0x02fffffdu", "UnityEngine.BoxCollider2D": "0x02fffffcu"}.get(externals.get(target_type))
                    require(tag is not None, "unsupported external isinst class")
                    statement = f"{stack(1, kind)} = ({obj} && cup_rt_typeof({obj}) == {tag}) ? {obj} : 0;"
                else:
                    test_types.add(target_type)
                    checked = f"cup_is_{target_type[2:]}({obj})"
                    if op == "castclass":
                        # This backend does not implement managed exception
                        # unwinding. Fail closed on an invalid non-null cast.
                        statement = (f"if ({obj} && !{checked}) {{ __builtin_trap(); }} "
                                     f"{stack(1, kind)} = {obj};")
                    else:
                        statement = f"{stack(1, kind)} = {checked};"
            elif op == "newarr":
                require(isinstance(operand, dict) and operand.get("kind") == "metadata_token"
                        and operand.get("table") in ("TypeDef", "TypeRef"), "newarr requires an audited value-type token")
                rid = operand.get("rid")
                require(type(rid) is int and 0 < rid <= 0xffffff, "invalid newarr element RID")
                table = 0x02000000 if operand["table"] == "TypeDef" else 0x01000000
                element = f"0x{table | rid:08x}"
                binding = array_types.get(element)
                require(binding is not None and binding["name"] == operand.get("symbol"),
                        f"newarr element {element} has no verified array ABI")
                tag = binding["tag"]
                kind = "ref:" + tag
                drops = adds = 1
                required, pushed = ("value",), (kind,)
                dest = stack(1, kind)
                if "reference_offset" in binding:
                    alloc = (f"cup_rt_new_mapped_array({tag}u, {stack(1)}, {binding['stride']}u, "
                             f"{binding['reference_offset']}u)")
                else:
                    alloc = f"cup_rt_new_array({tag}u, {stack(1)}, {value_types[element]}u)"
                statement = f"{dest} = {alloc}; if (!{dest}) {{ __builtin_trap(); }}"
            elif op == "newobj" and (list_binding := closed_list_ctor(operand, closed_lists)):
                token_ = list_binding["tag"]
                kind = "ref:" + token_
                adds, pushed = 1, (kind,)
                slot = stack(0, kind)
                statement = (f"{slot} = cup_ref_list_create({token_}u, {list_binding['capacity']}u); "
                             f"if (!{slot}) {{ __builtin_trap(); }}")
            elif op == "newobj":
                require(isinstance(operand, dict) and operand.get("kind") == "metadata_token"
                        and operand.get("table") == "MethodDef", "newobj requires a same-module constructor")
                rid = operand.get("rid")
                require(type(rid) is int and 0 < rid <= 0xffffff, "invalid constructor RID")
                ctor = 0x06000000 | rid
                ctor_params, ctor_result, instance_ctor = get_sig(ctor)
                callee = methods[ctor]
                ctype_token = declaring_type(ctor, callee, method_owners)
                require(callee.get("name") == ".ctor" and instance_ctor and ctor_result == 1,
                        "newobj requires an instance constructor")
                drops, adds = len(ctor_params), 1
                required = tuple(map(value_kind, ctor_params))
                require(height >= drops, "evaluation stack underflow")
                args = [stack(drops-i, k) for i, k in enumerate(types[height-drops:])]
                if ctype_token in value_types:
                    require(nonvirtual_instance(callee), "value-type constructor must be nonvirtual")
                    kind = "val:" + ctype_token
                    slot = stack(drops, kind)
                    valargs = [f"(unsigned char *)&{slot}", *args]
                    statement = f"{slot} = ({ctype(kind)}){{0}}; {export_name(ctor)}({', '.join(valargs)});"
                else:
                    require(ctype_token in ref_types and ctype_token in object_sizes,
                            "newobj requires a bound direct System.Object constructor")
                    kind = "ref:" + ctype_token
                    statement = f"{stack(drops, kind)} = cup_new_{ctor:08x}({', '.join(args)});"
                    factories.add(ctor)
                pushed = (kind,)
                dependencies.add(ctor)
            elif op == "call" and (zero_type := unity_vector2_zero(operand, externals, value_types)):
                kind = "val:" + zero_type
                adds, pushed = 1, (kind,)
                statement = f"{stack(0, kind)} = ({ctype(kind)}){{0}};"
            elif unity_registry and op == "call" and unity_public_member(operand, "UnityEngine.Application::set_targetFrameRate", "00010108"):
                require(height >= 1 and types[-1] == "value", "targetFrameRate requires Int32")
                drops, required = 1, ("value",)
                statement = f"cup_u_set_target_frame_rate({stack(1)});"
            elif unity_registry and op == "call" and (resource_type := unity_resource_type(operand, ref_types, resource_types)):
                require(height and types[-1]=="ref:"+string_ref_token(ref_types),
                        "Resources.Load requires a typed string argument")
                required=(types[-1],)
                result_kind="ref:"+resource_type
                drops=adds=1
                pushed=(result_kind,)
                statement=f"{stack(1,result_kind)} = cup_rt_resource_load({resource_type}u, {stack(1,types[-1])});"
            elif unity_registry and op == "call" and (clone_type := unity_instantiate_type(operand, ref_types, instantiate_types)):
                kind = "ref:" + clone_type
                require(height and types[-1] == kind,
                        "Instantiate requires an exact typed prototype reference")
                drops = adds = 1
                required = pushed = (kind,)
                dest = stack(1, kind)
                statement = f"{dest} = cup_rt_instantiate({clone_type}u, {dest}); if (!{dest}) __builtin_trap();"
            elif unity_registry and op in {"call", "callvirt"} and (game_type := unity_game_object_type(operand, externals)):
                require(height and (types[-1] == "self" or is_ref(types[-1])), "gameObject requires a registered component")
                required = (types[-1],)
                result_kind = "ref:" + game_type
                drops = adds = 1
                pushed = (result_kind,)
                statement = f"{stack(1, result_kind)} = cup_u_get_game_object({stack(1, types[-1])});"
            elif unity_registry and op in {"call", "callvirt"} and unity_public_member(operand, "UnityEngine.GameObject::SetActive", "20010102"):
                require(height >= 2 and is_ref(types[-2]) and externals.get(types[-2][4:]) == "UnityEngine.GameObject" and types[-1] == "value",
                        "SetActive requires a typed GameObject and Boolean")
                required = types[-2:]
                drops = 2
                statement = f"cup_u_set_active({stack(2, types[-2])}, {stack(1)});"
            elif unity_registry and op in {"call", "callvirt"} and (coroutine := unity_coroutine_types(operand, externals)):
                result_type, iterator_type = coroutine
                require(height >= 2 and (types[-2] == "self" or is_ref(types[-2]))
                        and types[-1] == "ref:" + iterator_type,
                        "StartCoroutine requires a registered receiver and typed IEnumerator")
                required = types[-2:]
                result_kind = "ref:" + result_type
                drops, adds, pushed = 2, 1, (result_kind,)
                statement = f"{stack(2, result_kind)} = cup_u_start_coroutine({stack(2, types[-2])}, {stack(1, types[-1])});"
            elif unity_registry and op == "callvirt" and core_interface_member(operand, "System.Collections.IEnumerator::MoveNext", "200002"):
                require(height and is_ref(types[-1]) and externals.get(types[-1][4:]) == "System.Collections.IEnumerator",
                        "MoveNext requires a typed IEnumerator receiver")
                required = (types[-1],)
                drops = adds = 1
                statement = f"{stack(1)} = cup_rt_iter_move({stack(1, types[-1])});"
            elif unity_registry and op == "callvirt" and core_interface_member(operand, "System.IDisposable::Dispose", "200001"):
                require(height and is_ref(types[-1]) and externals.get(types[-1][4:]) == "System.IDisposable",
                        "Dispose requires a typed IDisposable receiver")
                required = (types[-1],)
                drops = 1
                statement = f"cup_rt_iter_dispose({stack(1, types[-1])});"
            elif unity_registry and op == "call" and unity_equality(operand):
                require(height >= 2 and all(is_ref(x) or x in ("self", "null") for x in types[-2:]),
                        "Unity Object equality requires two references")
                required = types[-2:]
                drops, adds = 2, 1
                statement = f"{stack(2)} = cup_u_equal({stack(2, required[0])}, {stack(1, required[1])});"
            elif unity_registry and op in {"call", "callvirt"} and (transform_type := unity_transform_type(operand, externals)):
                require(height and (types[-1] == "self" or is_ref(types[-1])), "get_transform requires an object")
                required = (types[-1],)
                result_kind = "ref:" + transform_type
                drops = adds = 1
                pushed = (result_kind,)
                statement = f"{stack(1, result_kind)} = cup_u_get_transform({stack(1, types[-1])}, 0x02fffffeu);"
            elif unity_registry and op in {"call", "callvirt"} and (component_type := unity_component_type(operand, ref_types, externals)):
                require(height and (types[-1] == "self" or is_ref(types[-1])), "GetComponent requires an object")
                required = (types[-1],)
                result_kind = "ref:" + component_type
                drops = adds = 1
                pushed = (result_kind,)
                if externals.get(component_type) == "UnityEngine.Collider2D":
                    statement = f"{stack(1, result_kind)} = cup_u_get_component({stack(1, types[-1])}, cup_match_collider2d);"
                elif externals.get(component_type) == "UnityEngine.Transform":
                    statement = f"{stack(1, result_kind)} = cup_u_get_transform({stack(1, types[-1])}, 0x02fffffeu);"
                else:
                    lookup_types.add(component_type)
                    statement = f"{stack(1, result_kind)} = cup_u_get_component({stack(1, types[-1])}, cup_match_{component_type[2:]});"
            elif op == "call" and verified_object_base_call(operand):
                require(instance and record.get("name") == ".ctor", "base Object constructor requires a .ctor receiver")
                drops, required = 1, ("self",)
            elif op in {"call", "callvirt"}:
                require(isinstance(operand, dict) and operand.get("kind") == "metadata_token"
                        and operand.get("table") == "MethodDef", f"call requires a same-module MethodDef (symbol={operand.get('symbol') if isinstance(operand, dict) else None}, table={operand.get('table') if isinstance(operand, dict) else None})")
                rid = operand.get("rid")
                require(type(rid) is int and 0 < rid <= 0xffffff, "invalid call RID")
                callee = 0x06000000 | rid
                callee_params, callee_result, receiver = get_sig(callee)
                callee_args = len(callee_params)
                callee_kinds = tuple(map(value_kind, callee_params))
                callee_return = value_kind(callee_result)
                drops = callee_args + int(receiver)
                require(height >= drops, "evaluation stack underflow")
                receivers = ()
                native_args = []
                guard = ""
                dispatch = None
                if op == "callvirt":
                    direct = nonvirtual_instance(methods[callee]) or final_virtual_instance(methods[callee])
                    dispatch = None if direct else virtual_dispatch.get(callee)
                    require(receiver and (direct or (
                            isinstance(dispatch, dict) and bool(dispatch)
                            and verified_method_flag(methods[callee], "is_virtual", "mdVirtual", True)
                            and verified_method_flag(methods[callee], "is_static", "mdStatic", False))),
                            "callvirt requires a verified nonvirtual or final virtual instance MethodDef, or explicit dispatch binding")
                    kind = types[-drops]
                    require(kind == "self" or is_ref(kind), "callvirt requires a typed object receiver")
                    obj_type = own_token if kind == "self" else kind[4:]
                    target_type = declaring_type(callee, methods[callee], method_owners)
                    obj_name = record.get("type") if kind == "self" else ref_types.get(obj_type)
                    require(obj_type is not None and target_type is not None
                            and reachable_base(obj_type, target_type, base_prefixes)
                            and obj_name == ref_types.get(obj_type)
                            and ref_types.get(target_type) == methods[callee].get("type"),
                            f"callvirt declaring TypeDef does not match receiver (receiver={obj_type!r}, target={target_type!r}, callee={callee:#x}, receiver_bound={obj_type in ref_types}, target_bound={target_type in ref_types})")
                    obj = "self" if kind == "self" else stack(drops, kind)
                    receivers, native_args = (kind,), [obj]
                    if kind != "self":
                        guard = f"if (!{obj}) __builtin_trap();\n    "
                elif receiver:
                    target_type = declaring_type(callee, methods[callee], method_owners)
                    exact = record.get("type") == methods[callee].get("type") and own_token == target_type
                    prefix = (own_token is not None and target_type is not None
                              and reachable_base(own_token, target_type, base_prefixes)
                              and ref_types.get(own_token) == record.get("type")
                              and ref_types.get(target_type) == methods[callee].get("type"))
                    require(instance and (exact or prefix), "instance calls require the same receiver or an audited base prefix")
                    receivers, native_args = ("self",), ["self"]
                required = receivers + callee_kinds
                adds = int(callee_result != 1)
                pushed = (callee_return,) if adds else ()
                native_args += [stack(callee_args-i, kind)
                                for i, kind in enumerate(types[height-callee_args:])]
                assignment = stack(drops, callee_return) + " = " if adds else ""
                if dispatch is None:
                    dependencies.add(callee)
                    statement = f"{guard}{assignment}{export_name(callee)}({', '.join(native_args)});"
                else:
                    # The caller supplies the resolved closed-world method slot table.
                    # Verify ownership, type hierarchy, signature, and virtual method
                    # metadata before emitting any native target; do not infer overrides.
                    cases = []
                    require(isinstance(methods[callee].get("name"), str) and methods[callee]["name"],
                            "virtual dispatch declaration requires a method name")
                    for runtime_type, implementation in dispatch.items():
                        require(isinstance(runtime_type, str)
                                and re.fullmatch(r"0x02[0-9a-f]{6}", runtime_type)
                                and runtime_type in ref_types
                                and reachable_base(runtime_type, target_type, base_prefixes),
                                "virtual dispatch has an invalid runtime type")
                        require(type(implementation) is int and implementation in methods,
                                "virtual dispatch has an unknown implementation")
                        target = methods[implementation]
                        owner = declaring_type(implementation, target, method_owners)
                        require(owner in ref_types and ref_types[owner] == target.get("type")
                                and reachable_base(owner, target_type, base_prefixes)
                                and reachable_base(runtime_type, owner, base_prefixes)
                                and get_sig(implementation) == get_sig(callee)
                                and target.get("name") == methods[callee]["name"]
                                and target.get("body_status") == "decoded"
                                and verified_method_flag(target, "is_virtual", "mdVirtual", True)
                                and verified_method_flag(target, "is_static", "mdStatic", False),
                                "virtual dispatch implementation does not match the declared slot")
                        if reachable_base(runtime_type, obj_type, base_prefixes):
                            dependencies.add(implementation)
                            cases.append(f"case {runtime_type}u: {assignment}{export_name(implementation)}({', '.join(native_args)}); break;")
                    require(bool(cases), "virtual dispatch has no implementation for the receiver")
                    statement = f"{guard}switch (cup_rt_typeof({obj})) {{ {' '.join(cases)} default: __builtin_trap(); }}"
            elif op == "ret":
                drops = int(returns)
                require(height == drops, "incorrect stack height at return")
                successors = []
                required = (value_kind(result),) if returns else ()
                statement = f"return {stack(1, types[-1])};" if returns else "return;"
            else:
                raise Unsupported("opcode not implemented")
            require(height >= drops, "evaluation stack underflow")
            required = required if required is not None else ("value",) * drops
            def compatible(actual, expected):
                if actual == expected:
                    return True
                if not is_ref(expected):
                    return False
                if actual == "null":
                    return True
                token = own_token if actual == "self" else actual[4:] if is_ref(actual) else None
                if reachable_base(token, expected[4:], base_prefixes):
                    return True
                # Interface assignability does not promise a inherited field layout
                # or a dispatch slot. Only pointer-preserving returns use this proof.
                return op == "ret" and (token,expected[4:]) in interface_returns

            require(all(compatible(x, y) for x, y in zip(types[height-drops:], required))
                    and len(required) == drops, "evaluation stack type mismatch")
            next_types = types[:height-drops] + (pushed if pushed is not None else ("value",) * adds)
            require(len(next_types) <= 1024, "evaluation stack exceeds supported bound")
            max_height = max(max_height, len(next_types))
            float_slots.update(i for i, kind in enumerate(next_types) if kind == "float")
            ref_slots.update(i for i, kind in enumerate(next_types) if is_ref(kind))
            value_slots.update((i, kind) for i, kind in enumerate(next_types) if is_value(kind))
            for dest in successors:
                require(0 <= dest < len(items), "control falls off method body")
                previous = states.get(dest, next_types)
                require(len(previous) == len(next_types), "inconsistent stack height at merge")
                require(previous == next_types, "inconsistent stack type at merge")
                if dest not in states:
                    states[dest] = next_types
                    pending.append(dest)
        except Unsupported as exc:
            raise Unsupported(f"IL_{offsets[i]:04x} {raw}: {exc}") from exc
        code[i] = statement
        edges[i] = successors

    verify_local_reads(edges, reads, writes, len(locals_), record.get("init_locals") is True)
    require(len(code) == len(items), "unreachable instructions are not supported")
    labels = set()
    for item in items:
        opcode = normalize(item["opcode"])
        if opcode == "switch":
            labels.update(positions[offset] for offset in item["operand"])
        elif opcode in BRANCH:
            labels.add(positions[item["operand"]])
    lines = [declaration(token, get_sig(token)) + " {"]
    if instance:
        lines.append("    if (!self) __builtin_trap();")
    lines.extend(f"    (void)arg{i};" for i in range(nargs))
    lines.extend(f"    {ctype(m)} local_{i} = 0; (void)local_{i};" for i, m in enumerate(locals_))
    lines.extend(f"    u32 s_{i} = 0; (void)s_{i};" for i in range(max_height))
    lines.extend(f"    float f_{i} = 0; (void)f_{i};" for i in sorted(float_slots))
    lines.extend(f"    unsigned char *p_{i} = 0; (void)p_{i};" for i in sorted(ref_slots))
    lines.extend(f"    {ctype(k)} v_{k[6:]}_{i} = {{0}}; (void)v_{k[6:]}_{i};"
                 for i, k in sorted(value_slots))
    for i, statement in sorted(code.items()):
        if i in labels:
            lines.append(f"L{i}: ;")
        if statement:
            lines.append(f"    {statement}")
    return "\n".join([*lines, "}"]), dependencies


def field_layout(owner_name, owner_token, operand, fields, enum32, ref_types, through_reference, value_types, closed_lists, externals, array_types):
    """Validate explicit byte layout and the identity of the field's receiver."""
    require(isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "Field", "requires a local FieldDef")
    rid = operand.get("rid")
    require(type(rid) is int and 0 < rid <= 0xffffff, "invalid FieldDef RID")
    binding = fields.get(f"0x{0x04000000 | rid:08x}")
    require(isinstance(binding, dict), "no runtime binding for this field")
    require(binding.get("owner") == owner_name and
            binding.get("symbol") == operand.get("symbol") and
            isinstance(binding.get("owner"), str) and
            isinstance(binding.get("symbol"), str) and
            binding["symbol"].startswith(binding["owner"] + "::") and
            isinstance(binding.get("signature_hex"), str),
            "field identity or representation mismatch")
    blob = bytes.fromhex(binding["signature_hex"])
    require(len(blob) >= 2 and blob[0] == 0x06, "invalid field signature")
    field_owner = binding.get("owner_token")
    metadata_owner = operand.get("declaring_type_token")
    if through_reference or blob[1] in (0x12, 0x1d) or field_owner is not None:
        require(owner_token is not None and field_owner == owner_token,
                "field declaring TypeDef does not match receiver")
    if metadata_owner is not None:
        require(metadata_owner == owner_token, "field owner token disagrees with managed metadata")
    if blob[1:3] == b"\x1d\x11":  # SZARRAY VALUETYPE
        coded, end = compressed_uint(blob, 3)
        table = {0: 0x02000000, 1: 0x01000000}.get(coded & 3)
        require(table is not None and 0 < coded >> 2 <= 0xffffff and end == len(blob),
                "invalid single-dimensional value-array field signature")
        elem = f"0x{table | (coded >> 2):08x}"
        require(elem in array_types, f"array field element {elem} has no verified array ABI")
        require(owner_token in ref_types and ref_types[owner_token] == owner_name, "unbound array field receiver")
        marker = "ref:" + array_types[elem]["tag"]
    elif blob[1] == 0x15:  # GENERICINST, closed verified reference-list binding only.
        spec = blob[1:].hex()
        require(spec in closed_lists, "unbound closed generic field")
        marker = "ref:" + closed_lists[spec]["tag"]
    elif blob[1] == 0x12:  # ELEMENT_TYPE_CLASS
        target, end = class_token_at(blob, 2, allow_external=True)
        require(end == len(blob), "trailing reference field signature")
        require(not target.startswith("0x01") or externals.get(target) in {"UnityEngine.GameObject", "UnityEngine.Transform", "UnityEngine.Collider2D", "UnityEngine.BoxCollider2D"},
                "unsupported external reference field type")
        require(owner_token in ref_types and ref_types[owner_token] == owner_name,
                "unbound declaring TypeDef for reference field")
        require(target in ref_types, "unbound referenced class TypeDef")
        marker = "ref:" + target
    else:
        marker, end = scalar_type(blob, 1, enum32, value_types)
        require(end == len(blob) and marker != 1, "invalid field type")
    offset, size = binding.get("offset"), binding.get("object_size")
    width = value_types[marker[4:]] if is_value(marker) else 1 if marker == 0x02 else 4
    if owner_token in value_types:
        require(size == value_types[owner_token], "value-type field size conflicts with its receiver layout")
    require(type(offset) is int and type(size) is int and 0 <= offset <= size - width
            and offset % min(4, width) == 0 and size <= 0x7fffffff, "field is outside the supplied layout or unaligned")
    return offset, width, marker


def static_field_type(operand, bindings, enum32, ref_types):
    """Accept only an explicitly audited local static field; runtime owns initialization."""
    require(isinstance(operand,dict) and operand.get("kind")=="metadata_token"
            and operand.get("table")=="Field", "static access requires a local FieldDef")
    rid=operand.get("rid")
    require(type(rid) is int and 0<rid<=0xffffff, "invalid static FieldDef RID")
    token=f"0x{0x04000000|rid:08x}"
    binding=bindings.get(token)
    require(isinstance(binding,dict) and binding.get("static") is True
            and isinstance(binding.get("symbol"),str) and binding.get("symbol")==operand.get("symbol"), "no verified static field binding")
    owner=binding.get("owner_token")
    require(owner==operand.get("declaring_type_token") and owner in ref_types
            and owner.startswith("0x02") and binding["symbol"].startswith(ref_types[owner]+"::"),
            "static field owner identity mismatch")
    blob=bytes.fromhex(binding.get("signature_hex",""))
    require(len(blob)>=2 and blob[0]==6,"invalid static field signature")
    if blob[1]==14:
        marker,end="ref:"+string_ref_token(ref_types),2
    elif blob[1]==18:
        target,end=class_token_at(blob,2,allow_external=True)
        require(target in ref_types,"unbound static reference type")
        marker="ref:"+target
    else:
        marker,end=scalar_type(blob,1,enum32)
    require(end==len(blob) and marker!=1,"invalid static field type")
    return token,owner,marker

def emit_c(methods, roots, fields=None, enum32=None, ref_types=None, method_owners=None, local_signatures=None, factories=(), object_sizes=None, arena_ref_writes=False, base_prefixes=None, unity_registry=False, value_types=None, closed_lists=None, external_types=None, array_types=None, proven_collision_arrays=None, virtual_dispatch=None, static_fields=None, resource_types=None, interface_returns=None, instantiate_types=None):
    """Lower selected methods and their same-module call closure."""
    signatures = {}
    definitions = {}
    enum32 = enum32 or {}
    ref_types, method_owners = ref_types or {}, method_owners or {}
    local_signatures = local_signatures or {}
    base_prefixes = base_prefixes or {}
    value_types = value_types or {}
    closed_lists = closed_lists or {}
    externals = external_types or {}
    array_types = array_types or {}
    virtual_dispatch = {} if virtual_dispatch is None else virtual_dispatch
    require(isinstance(virtual_dispatch, dict), "virtual dispatch bindings must be a mapping")
    instantiate_types = set() if instantiate_types is None else instantiate_types
    require(isinstance(instantiate_types, (set, frozenset)) and all(
        isinstance(token,str) and re.fullmatch(r"0x02[0-9a-f]{6}",token) and token in ref_types
        and 0x02000000 < int(token,16) <= 0x02cfffff
        and token not in value_types and token not in enum32 for token in instantiate_types),
        "invalid typed factory bindings")
    interface_returns = set() if interface_returns is None else interface_returns
    require(isinstance(interface_returns, (set, frozenset)) and all(
        isinstance(pair,tuple) and len(pair)==2 and pair[0] in ref_types and pair[1] in ref_types
        and pair[0].startswith("0x02") and pair[0] not in value_types and pair[0]!=pair[1]
        for pair in interface_returns), "invalid audited interface return bindings")
    for element, binding in array_types.items():
        require(re.fullmatch(r"0x02[0-9a-f]{6}", element) and element in value_types
                and isinstance(binding, dict) and set(binding) == {"name", "tag"}
                and isinstance(binding.get("name"), str)
                and isinstance(binding.get("tag"), str) and re.fullmatch(r"0x02e[0-9a-f]{5}", binding["tag"])
                and binding["tag"] not in ref_types and binding["tag"] not in value_types,
                f"array element {element} has no verified array ABI")
    # This binding is only supplied by the direct original-DLL proof, never a
    # user-supplied layout file or a fabricated size for a Unity TypeRef.
    proven_collision_arrays = proven_collision_arrays or {}
    require(len(proven_collision_arrays) <= 1, "expected one proven collision buffer")
    for element, binding in proven_collision_arrays.items():
        require(re.fullmatch(r"0x01[0-9a-f]{6}", element) and element != "0x01000000"
                and isinstance(binding, dict) and binding.get("name") == "UnityEngine.RaycastHit2D"
                and binding.get("tag") == "0x02d00001" and binding["tag"] not in ref_types
                and binding["tag"] not in value_types
                and type(binding.get("stride")) is int and type(binding.get("reference_offset")) is int
                and 4 <= binding["stride"] < 4096 and not binding["stride"] % 4
                and 0 <= binding["reference_offset"] <= binding["stride"] - 4
                and not binding["reference_offset"] % 4, "invalid proven collision-array ABI")
    array_types = array_types | proven_collision_arrays
    require(len({v["tag"] for v in array_types.values()}) == len(array_types), "duplicate native array tags")
    require(all(token.startswith("0x01") and name in ("UnityEngine.GameObject", "UnityEngine.Vector2", "UnityEngine.Transform", "UnityEngine.Collider2D", "UnityEngine.BoxCollider2D", "UnityEngine.Coroutine", "System.Collections.IEnumerator", "System.IDisposable", "System.String")
                for token,name in externals.items()), "unsupported Unity external type")
    require(all(not token.startswith("0x01") or externals.get(token) == "UnityEngine.Vector2"
                for token in value_types), "unverified external value type")
    require(all(not token.startswith("0x01") or externals.get(token) in ("UnityEngine.GameObject", "UnityEngine.Transform", "UnityEngine.Collider2D", "UnityEngine.BoxCollider2D", "UnityEngine.Coroutine", "System.Collections.IEnumerator", "System.IDisposable", "System.String")
                for token in ref_types), "unverified external reference type")
    for spec, bound in closed_lists.items():
        element = list_element(spec)
        require(isinstance(bound, dict) and element in ref_types
                and (not element.startswith("0x01") or externals.get(element) == "UnityEngine.Transform")
                and isinstance(bound.get("tag"), str) and re.fullmatch(r"0x02f[0-9a-f]{5}", bound["tag"])
                and bound["tag"] not in ref_types and type(bound.get("capacity")) is int
                and 0 < bound["capacity"] <= 1024, "invalid closed list binding")
    require(len({v["tag"] for v in closed_lists.values()}) == len(closed_lists), "duplicate native list tags")

    def get_sig(token):
        require(token in methods, f"unresolved MethodDef {token:#010x}")
        if token not in signatures:
            try:
                signatures[token] = signature(methods[token], enum32, ref_types, value_types)
            except ValueError as exc:
                raise Unsupported(f"MethodDef {token:#010x}: {exc}") from exc
        return signatures[token]

    all_factories = set(factories)
    test_types, lookup_types, store_types = set(), set(), set()
    pending = deque([*roots, *sorted(all_factories)])
    while pending:
        token = pending.popleft()
        if token in definitions:
            continue
        try:
            get_sig(token)
            definitions[token], deps = lower_method(token, methods[token], get_sig, methods, fields or {}, enum32,
                                                      ref_types, method_owners, local_signatures, all_factories,
                                                      object_sizes or {}, arena_ref_writes, base_prefixes, test_types, unity_registry, lookup_types, store_types, value_types, closed_lists, externals, array_types, virtual_dispatch, static_fields, resource_types, interface_returns, instantiate_types)
        except Unsupported as exc:
            record = methods.get(token, {})
            raise Unsupported(f"{token:#010x} {record.get('type', '')}::{record.get('name', '')}: {exc}") from exc
        pending.extend(sorted(deps))
    require(bool(definitions), "select at least one root method")
    header = ["/* Generated from local managed CIL. */", "typedef unsigned int u32;",
              '_Static_assert(sizeof(u32) == 4, "32-bit stack slots required");']
    bodies = [definitions[t] for t in sorted(definitions)]
    if any("float " in x or "cup_f32(" in x or "cup_u32(" in x for x in bodies):
        header += ['_Static_assert(sizeof(float) == 4 && __FLT_RADIX__ == 2 && __FLT_MANT_DIG__ == 24 && __FLT_MAX_EXP__ == 128, "IEEE binary32 required");']
    if any("cup_f32(" in x for x in bodies):
        header += ["static inline float cup_f32(u32 b) { union { u32 bits; float f; } v = { .bits = b }; return v.f; }"]
    if any("cup_u32(" in x for x in bodies):
        header += ["static inline u32 cup_u32(float f) { union { u32 bits; float f; } v = { .f = f }; return v.bits; }"]
    for op, operator, sign in (("div", "/", "(a ^ b)"), ("rem", "%", "a")):
        if any(f"cup_signed_{op}(" in body for body in bodies):
            # Perform signed arithmetic through unsigned magnitudes; avoid
            # implementation-defined casts and signed overflow in generated C.
            header.append(f"static inline u32 cup_signed_{op}(u32 a, u32 b) {{ "
                          "if (!b || (a == 0x80000000u && b == 0xffffffffu)) __builtin_trap(); "
                          "u32 x = (a >> 31) ? 0u - a : a; "
                          "u32 y = (b >> 31) ? 0u - b : b; "
                          f"u32 r = x {operator} y; return ({sign} >> 31) ? 0u - r : r; }}")
    # Compute checked Int32/UInt32 operations entirely through unsigned
    # magnitudes and bit patterns; never evaluate signed C overflow.
    checked = {
        "add_ovf": "u32 r = a + b; if ((~(a ^ b) & (a ^ r)) >> 31) __builtin_trap(); return r;",
        "sub_ovf": "u32 r = a - b; if (((a ^ b) & (a ^ r)) >> 31) __builtin_trap(); return r;",
        "mul_ovf": ("u32 neg = (a ^ b) >> 31; u32 x = (a >> 31) ? 0u-a : a; "
                    "u32 y = (b >> 31) ? 0u-b : b; u32 limit = neg ? 0x80000000u : 0x7fffffffu; "
                    "if (y && x > limit/y) __builtin_trap(); u32 r = x*y; return neg ? 0u-r : r;"),
        "add_ovf_un": "if (a > 0xffffffffu-b) __builtin_trap(); return a+b;",
        "sub_ovf_un": "if (a < b) __builtin_trap(); return a-b;",
        "mul_ovf_un": "if (b && a > 0xffffffffu/b) __builtin_trap(); return a*b;",
    }
    for op, body in checked.items():
        if any(f"cup_checked_{op}(" in code for code in bodies):
            header.append(f"static inline u32 cup_checked_{op}(u32 a, u32 b) {{ {body} }}")
    if any("cup_ref(" in x for x in bodies):
        header += ['_Static_assert(sizeof(void *) == 4, "32-bit native object references required");',
                   "static inline unsigned char *cup_ref(u32 v) { return (unsigned char *)(__UINTPTR_TYPE__)v; }"]
    wrappers = [ctor_factory(t, methods[t], get_sig(t), fields or {}, ref_types, method_owners, object_sizes or {})
                for t in sorted(all_factories)]
    for token, size in sorted(value_types.items()):
        require(size in (4, 8), "value-type payload must be one or two words")
        label = "cup_v_" + token[2:]
        header += [f"typedef struct {{ u32 w[{size // 4}]; }} {label};",
                   f'_Static_assert(sizeof({label}) == {size}, "value-type ABI");']
    if any("cup_ref_list_create(" in x for x in bodies):
        header.append("extern unsigned char *cup_ref_list_create(u32 native_type, u32 capacity);")
    if any("cup_rt_new_array(" in x for x in bodies):
        header.append("extern unsigned char *cup_rt_new_array(u32 type_token, u32 count, u32 element_bytes);")
    if any("cup_rt_new_mapped_array(" in x for x in bodies):
        header.append("extern unsigned char *cup_rt_new_mapped_array(u32 type_token, u32 count, u32 stride, u32 ref_offset);")
    if wrappers:
        header += ["extern unsigned char *cup_rt_new(u32 type_token, u32 payload_bytes);"]
    if store_types or any("cup_rt_store_ref(" in x for x in bodies):
        header += ["extern int cup_rt_store_ref(unsigned char *slot, unsigned char *object, u32 type_token);"]
    if test_types or store_types or any("cup_rt_typeof(" in body for body in bodies):
        header.append("extern u32 cup_rt_typeof(const unsigned char *object);")
    if any("cup_u_set_target_frame_rate(" in x for x in bodies):
        header.append("extern void cup_u_set_target_frame_rate(u32 rate);")
    if any("cup_u_get_game_object(" in x for x in bodies):
        header.append("extern unsigned char *cup_u_get_game_object(unsigned char *component);")
    if any("cup_u_set_active(" in x for x in bodies):
        header.append("extern void cup_u_set_active(unsigned char *object, u32 active);")
    if any("cup_u_start_coroutine(" in x for x in bodies):
        header.append("extern unsigned char *cup_u_start_coroutine(unsigned char *component, unsigned char *iterator);")
    if any("cup_rt_iter_move(" in x for x in bodies):
        header.append("extern u32 cup_rt_iter_move(unsigned char *iterator);")
    if any("cup_rt_iter_dispose(" in x for x in bodies):
        header.append("extern void cup_rt_iter_dispose(unsigned char *iterator);")
    for symbol, prototype in (
        ("cup_rt_load_static_u32","extern u32 cup_rt_load_static_u32(u32 owner, u32 field);"),
        ("cup_rt_store_static_u32","extern void cup_rt_store_static_u32(u32 owner, u32 field, u32 value);"),
        ("cup_rt_load_static_ref","extern unsigned char *cup_rt_load_static_ref(u32 owner, u32 field, u32 type);"),
        ("cup_rt_store_static_ref","extern void cup_rt_store_static_ref(u32 owner, u32 field, u32 type, unsigned char *value);"),
    ):
        if any(symbol+"(" in x for x in bodies): header.append(prototype)
    if any("cup_rt_resource_load(" in x for x in bodies):
        header.append("extern unsigned char *cup_rt_resource_load(u32 type_token, unsigned char *path);")
    if any("cup_rt_instantiate(" in x for x in bodies):
        header.append("extern unsigned char *cup_rt_instantiate(u32 type_token, unsigned char *prototype);")
    if any("cup_rt_get_string(" in x for x in bodies):
        header.append("extern unsigned char *cup_rt_get_string(u32 token);")
    if any("cup_u_equal(" in x for x in bodies):
        header.append("extern u32 cup_u_equal(unsigned char *left, unsigned char *right);")
    if any("cup_match_collider2d" in x for x in bodies):
        header.append("static int cup_match_collider2d(u32 tag) { return tag == 0x02fffffdu || tag == 0x02fffffcu; }")
        header.append("extern unsigned char *cup_u_get_component(unsigned char *self, int (*accept)(u32));")
    if any("cup_u_get_transform(" in x for x in bodies):
        header.append("extern unsigned char *cup_u_get_transform(unsigned char *self, u32 transform_type);")
    if lookup_types:
        header.append("extern unsigned char *cup_u_get_component(unsigned char *self, int (*accept)(u32));")
    for k in sorted(test_types | lookup_types | store_types):
        accepted = [p for p in sorted(set(ref_types) | {v["tag"] for v in closed_lists.values()} | {v["tag"] for v in array_types.values()}) if reachable_base(p, k, base_prefixes)]
        condition = " || ".join(f"tag == {p}u" for p in accepted)
        header.append(f"static inline int cup_match_{k[2:]}(u32 tag) {{ return {condition}; }}")
        if k in test_types:
            header.append(f"static unsigned char *cup_is_{k[2:]}(unsigned char *obj) {{ "
                          f"if (!obj) {{ return 0; }} u32 tag = cup_rt_typeof(obj); "
                          f"if (!tag) {{ __builtin_trap(); }} return cup_match_{k[2:]}(tag) ? obj : 0; }}")
        if k in store_types:
            header.append(f"static void cup_store_{k[2:]}(unsigned char *slot, unsigned char *obj) {{ "
                          f"u32 tag = obj ? cup_rt_typeof(obj) : {k}u; "
                          f"if (!cup_match_{k[2:]}(tag) || !cup_rt_store_ref(slot, obj, tag)) {{ __builtin_trap(); }} }}")
    decls = [declaration(t, get_sig(t)) + ";" for t in sorted(definitions)]
    decls += [ctor_declaration(t, get_sig(t)) + ";" for t in sorted(all_factories)]
    return "\n\n".join(["\n".join(header + decls), *(definitions[t] for t in sorted(definitions)), *wrappers]) + "\n"


def compile_object(source, output, compiler):
    output = Path(output)
    require(bool(compiler), "compiler command is empty")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        c = Path(tmp) / "managed.c"
        obj = Path(tmp) / "managed.o"
        c.write_text(source, encoding="utf-8")
        subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard",
                        "-mfpu=vfp", "-ffreestanding", "-fno-stack-protector",
                        "-fno-unwind-tables", "-fno-asynchronous-unwind-tables", "-O2", "-fno-fast-math",
                        "-std=c11", "-Wall", "-Wextra", "-Werror", "-c", str(c),
                        "-o", str(obj)], check=True)
        obj.replace(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("methods_jsonl")
    parser.add_argument("--assembly", default="Assembly-CSharp.dll")
    parser.add_argument("--method", type=method_id, action="append", default=[])
    parser.add_argument("--factory", type=method_id, action="append", default=[],
                        help="emit a native factory for an audited, bound class constructor")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--layout", type=Path, help="optional field binding JSON for the selected assembly")
    parser.add_argument("--type-index", type=Path, help="managed type index from a fresh local audit")
    parser.add_argument("--cc", default=os.environ.get("ARM11_CC", "arm-none-eabi-gcc"))
    args = parser.parse_args(argv)
    try:
        fields = None
        enum32 = None
        ref_types, method_owners, local_signatures, object_sizes = {}, {}, {}, {}
        arena_ref_writes = False
        base_prefixes = {}
        unity_registry = False
        value_types = {}
        closed_lists = {}
        externals = {}
        array_types = {}
        if args.layout:
            layout = json.loads(args.layout.read_text(encoding="utf-8"))
            require(isinstance(layout, dict) and layout.get("assembly") == args.assembly
                    and isinstance(layout.get("fields"), dict), "layout does not match selected assembly")
            fields = layout["fields"]
            enum32 = layout.get("enum32", {})
            require(isinstance(enum32, dict) and all(v in ("08", "09") for v in enum32.values()),
                    "enum32 must map local TypeDef tokens to verified int32/uint32 element types")
            ref_types = layout.get("ref_types", {})
            externals = layout.get("external_types", {})
            require(isinstance(externals, dict), "external_types must be a TypeRef map")
            array_types = layout.get("array_types", {})
            require(isinstance(array_types, dict), "array_types must be a TypeDef map")
            closed_lists = layout.get("closed_lists", {})
            require(isinstance(closed_lists, dict), "closed_lists must be a TypeSpec map")
            value_types = layout.get("value_types", {})
            require(isinstance(value_types, dict) and all(re.fullmatch(r"0x0[12][0-9a-f]{6}", k)
                    and k != "0x02000000" and type(n) is int and n in (4, 8)
                    for k, n in value_types.items()), "invalid value_types binding")
            unity_registry = layout.get("unity_registry", False)
            require(type(unity_registry) is bool, "unity_registry must be Boolean")
            base_prefixes = layout.get("base_prefixes", {})
            require(isinstance(base_prefixes, dict) and all(k in ref_types and isinstance(v, str) and v in ref_types
                    for k, v in base_prefixes.items()), "invalid base_prefixes binding")
            arena_ref_writes = layout.get("arena_ref_writes", False)
            require(type(arena_ref_writes) is bool, "arena_ref_writes must be Boolean")
            object_sizes = layout.get("object_sizes", {})
            require(isinstance(object_sizes, dict) and all(k in ref_types and type(n) is int and
                    0 < n <= 0x7fffffff for k, n in object_sizes.items()), "invalid object_sizes binding")
            local_signatures = layout.get("local_signatures", {})
            require(isinstance(local_signatures, dict) and all(method_id(k) and isinstance(v, str)
                    for k, v in local_signatures.items()), "local_signatures must map MethodDef tokens to CLI signatures")
            method_owners = layout.get("method_owners", {})
            require(isinstance(ref_types, dict) and all(re.fullmatch(r"0x0[12][0-9a-f]{6}", k)
                    and k not in ("0x02000000", "0x01000000") and isinstance(n, str) and n for k, n in ref_types.items()),
                    "ref_types must bind local class TypeDef tokens to their names")
            require(isinstance(method_owners, dict) and all(method_id(k) and v in ref_types for k, v in method_owners.items()),
                    "method_owners must map MethodDef tokens to bound class TypeDefs")
        if args.type_index:
            index = json.loads(args.type_index.read_text(encoding="utf-8"))
            verified = enums_from_type_index(index, args.assembly)
            reference_classes = {x.get("metadata_token"): x.get("full_name") for x in index["classes"]
                if x.get("assembly") == args.assembly and x.get("base_type") not in (None, "System.ValueType", "System.Enum")}
            check_external_types(externals, index, args.assembly)
            require(all((externals.get(k) if k.startswith("0x01") else reference_classes.get(k)) == n
                        for k, n in ref_types.items()),
                    "reference bindings disagree with the managed type index")
            require(all(verified.get(k) == v for k, v in (enum32 or {}).items()),
                    "explicit enum bindings disagree with the managed type index")
            check_prefixes(base_prefixes, index, args.assembly, ref_types)
            check_value_types(value_types, index, args.assembly, verified, fields or {}, externals)
            type_defs = {c.get("metadata_token") for c in index["classes"] if c["assembly"] == args.assembly}
            require(all(isinstance(v, dict) and v.get("tag") not in type_defs for v in closed_lists.values()),
                    "native list tag collides with an audited TypeDef")
            audited_names = {c.get("metadata_token"): c.get("full_name") for c in index["classes"]
                             if c["assembly"] == args.assembly}
            require(all(isinstance(v, dict) and k in value_types and audited_names.get(k) == v.get("name")
                        and isinstance(v.get("tag"), str) and v["tag"] not in type_defs
                        for k, v in array_types.items()), "array binding disagrees with audited value type or collides with a TypeDef")
            plain = {x.get("metadata_token") for x in index["classes"]
                     if x.get("assembly") == args.assembly and x.get("base_type") == "System.Object"}
            require(object_sizes.keys() <= plain, "only audited direct System.Object subclasses support factories")
            enum32 = verified
        require(not (args.factory or object_sizes or arena_ref_writes or base_prefixes or unity_registry or value_types or closed_lists or externals or array_types) or args.type_index is not None,
                "allocation or inheritance requires a fresh audited type index")
        source = emit_c(read_methods(args.methods_jsonl, args.assembly), args.method, fields, enum32, ref_types,
                        method_owners, local_signatures, args.factory, object_sizes, arena_ref_writes, base_prefixes, unity_registry, value_types, closed_lists, externals, array_types)
        compile_object(source, args.output, shlex.split(args.cc))
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"ARM11 AOT: {exc}\n")


if __name__ == "__main__":
    main()
