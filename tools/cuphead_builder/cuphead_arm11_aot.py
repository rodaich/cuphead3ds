#!/usr/bin/env python3
"""Ahead-of-time compilation of a checked scalar CIL subset to ARMv6K objects.

Inputs are local CUPHEAD-MANAGED-METHODS.jsonl files. Unsupported methods fail
instead of entering a stub. No game data, runtime or console package is emitted.
"""
from __future__ import annotations

import argparse
from collections import deque
from hashlib import sha256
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
# These are native Unity registry type tags, not managed TypeRef tokens.
UNITY_COMPONENT_TAGS = {
    "UnityEngine.Transform": "0x02fffffeu",
    "UnityEngine.SpriteRenderer": "0x02fffff6u",
    "UnityEngine.Collider2D": "0x02fffffdu",
    "UnityEngine.BoxCollider2D": "0x02fffffcu",
    "UnityEngine.Rigidbody2D": "0x02fffff7u",
}
REWIRED_PLAYER_TAG = 0x02fffffb
MANAGED_STRING_TAG = "0x02fffffa"
NULLABLE_F32_BLOB = bytes.fromhex("15118271010c")
NULLABLE_F32_TAG = "0x02fffff7"  # Compiler-only label, never an arena reference.
NULLABLE_F32_MEMBERS = {".ctor": (0x180, "2001011300"), "get_HasValue": (0x3ba, "200002"),
                        "get_Value": (0x3bb, "20001300")}


def nullable_f32_member(operand):
    if (not isinstance(operand, dict) or operand.get("kind") != "metadata_token"
            or operand.get("table") != "MemberRef" or operand.get("scope_assembly") != "mscorlib"
            or operand.get("scope_public_key_token") != "b77a5c561934e089"
            or operand.get("owner_type_spec_hex") != NULLABLE_F32_BLOB.hex()):
        return None
    for name, (rid, signature_hex) in NULLABLE_F32_MEMBERS.items():
        if (operand.get("declaring_symbol") == "System.Nullable`1::" + name
                and operand.get("rid") == rid and operand.get("signature_hex") == signature_hex):
            return name
    return None


TRANSFORM_HELPERS = {0x06000a11: "ResetScale", 0x06000a13: "ResetLocalPosition",
                     0x06000a15: "ResetLocalRotation", 0x06000a17: "ResetLocalTransforms",
                     0x06000a1a: "SetEulerAngles"}
TRANSFORM_WRITES = {
    "set_eulerAngles": "cup_u_set_transform_euler_angles",
    "set_localPosition": "cup_u_set_transform_local_position",
    "set_localEulerAngles": "cup_u_set_transform_local_euler_angles",
    "set_localScale": "cup_u_set_transform_local_scale",
}


LEVEL_PARENT_CALLERS = {0x060012cb: ("CreateColliders", "200001"),
                        0x060012cc: ("SetupCollider", "2001120d119254")}


def unity_transform_parent_setter(operand, externals):
    if (not isinstance(operand, dict) or operand.get("kind") != "metadata_token"
            or operand.get("table") != "MemberRef" or operand.get("symbol") != "UnityEngine.Transform::set_parent"
            or operand.get("scope_assembly") != "UnityEngine.CoreModule"
            or operand.get("scope_public_key_token") != "" or operand.get("rid") != 0x279
            or operand.get("signature_hex") != "200101120d"):
        return None
    token = "0x01000003"
    return token if externals.get(token) == "UnityEngine.Transform" else None


def nullable_world_position_member(operand):
    if (not isinstance(operand, dict) or operand.get("kind") != "metadata_token"
            or operand.get("table") != "MemberRef" or operand.get("scope_assembly") != "UnityEngine.CoreModule"
            or operand.get("scope_public_key_token") != ""):
        return None
    exact = {"UnityEngine.Transform::get_position": (0x170, "20001121", "get_position"),
             "UnityEngine.Transform::set_position": (0x17c, "2001011121", "set_position"),
             "UnityEngine.Transform::get_eulerAngles": (0x496, "20001121", "get_eulerAngles"),
             "UnityEngine.Transform::set_eulerAngles": (0x493, "2001011121", "set_eulerAngles"),
             "UnityEngine.Transform::set_localPosition": (0x362, "2001011121", "set_localPosition"),
             "UnityEngine.Transform::set_localEulerAngles": (0x494, "2001011121", "set_localEulerAngles"),
             "UnityEngine.Transform::set_localScale": (0x1b1, "2001011121", "set_localScale"),
             "UnityEngine.Vector3::get_zero": (0x174, "00001121", "zero"),
             "UnityEngine.Vector3::get_one": (0x492, "00001121", "one"),
             **{f"UnityEngine.Vector3::{name}": (rid, "060c", f"field_{i}")
                for i, (name, rid) in enumerate((("x", 0x19b), ("y", 0x1a7), ("z", 0x495)))}}
    match = exact.get(operand.get("symbol"))
    return match[2] if match and match[:2] == (operand.get("rid"), operand.get("signature_hex")) else None


BOUNDS_ABI = dict(owner="0x02000494", rect="0x0100003f", box="0x0100000a",
                  vec2="0x0100000b", vec3="0x01000008", transform="0x01000003",
                  spec="151225021192541229", tag="0x02fffff8")
BOUNDS_FIELDS = {"left": (0x1c34, "0608"), "right": (0x1c35, "0608"),
                 "top": (0x1c36, "0608"), "bottom": (0x1c37, "0608"),
                 "colliders": (0x1c3c, "06" + BOUNDS_ABI["spec"])}
BOUNDS_INIT_FIELDS = BOUNDS_FIELDS | {
    name + "Enabled": (rid, "0602")
    for rid, name in enumerate(("top", "bottom", "left", "right"), 0x1c38)
}
BOUNDS_CTORS = {0x06001310: "200001", 0x06001311: "20040108080808"}
BOUNDS_ACCESSORS = {0x06001313: ("GetValue", "200108119254"),
                    0x06001314: ("SetValue", "20020111925408"),
                    0x06001315: ("GetEnabled", "200102119254"),
                    0x06001316: ("SetEnabled", "20020111925402")}
BOUNDS_RECT_METHODS = {"set_xMin": 0x4fe, "set_xMax": 0x4ff, "set_yMin": 0x500, "set_yMax": 0x501,
                       "get_center": 0x4ae}
BOUNDS_DICT_METHODS = {"ContainsKey": (0x7d9, "2001021300"), "get_Item": (0x7da, "200113011300"), ".ctor": (0x7d8, "200001"), "Add": (0x7d2, "20020113001301")}


def bounds_member(operand):
    if not isinstance(operand, dict) or operand.get("kind") != "metadata_token" or operand.get("table") != "MemberRef":
        return None
    symbol, rid, sig, scope, key = (operand.get(k) for k in
        ("symbol", "rid", "signature_hex", "scope_assembly", "scope_public_key_token"))
    if scope == "UnityEngine.CoreModule" and key == "":
        if symbol in {f"UnityEngine.Rect::{n}" for n in BOUNDS_RECT_METHODS}:
            name = symbol.split("::")[1]
            if rid == BOUNDS_RECT_METHODS[name] and sig == ("2000112d" if name == "get_center" else "2001010c"):
                return name
        if (symbol, rid, sig) == ("UnityEngine.Vector2::op_Implicit", 0x1f6, "00011121112d"):
            return "extend"
        if (symbol, rid, sig) == ("UnityEngine.Transform::set_position", 0x17c, "2001011121"):
            return "position"
    if scope == "mscorlib" and key == "b77a5c561934e089" and operand.get("owner_type_spec_hex") == BOUNDS_ABI["spec"]:
        for name, expected in BOUNDS_DICT_METHODS.items():
            if operand.get("declaring_symbol") == "System.Collections.Generic.Dictionary`2::" + name and (rid, sig) == expected:
                return name
    return None


EXTERNAL_SCOPES = {
    "UnityEngine.Rect": "UnityEngine.CoreModule",
    "UnityEngine.Color": "UnityEngine.CoreModule",
    "UnityEngine.Vector2": "UnityEngine.CoreModule",
    "UnityEngine.Vector3": "UnityEngine.CoreModule",
    "UnityEngine.Quaternion": "UnityEngine.CoreModule",
    "UnityEngine.GameObject": "UnityEngine.CoreModule",
    "UnityEngine.Transform": "UnityEngine.CoreModule",
    "UnityEngine.SpriteRenderer": "UnityEngine.CoreModule",
    "UnityEngine.Material": "UnityEngine.CoreModule",
    "UnityEngine.Collider2D": "UnityEngine.Physics2DModule",
    "UnityEngine.BoxCollider2D": "UnityEngine.Physics2DModule",
    "UnityEngine.Rigidbody2D": "UnityEngine.Physics2DModule",
    "Rewired.Player": "Rewired_Core",
    "System.Action": "mscorlib",
}
CAMERA_VALUE_FIELDS = {"UnityEngine.Vector3": ("x", "y", "z"),
                       "UnityEngine.Quaternion": ("x", "y", "z", "w")}
EXTERNAL_REF_NAMES = set(EXTERNAL_SCOPES) - {"UnityEngine.Rect", "UnityEngine.Vector2", "UnityEngine.Color", *CAMERA_VALUE_FIELDS}
BIN = {"add": "+", "sub": "-", "mul": "*", "and": "&", "or": "|", "xor": "^"}
COMPARE = {
    "ceq": ("==", False), "cgt": (">", True), "cgt.un": (">", False),
    "clt": ("<", True), "clt.un": ("<", False),
    "beq": ("==", False), "bne.un": ("!=", False),
    **{op: (cmp, True) for op, cmp in (("bge", ">="), ("bgt", ">"), ("ble", "<="), ("blt", "<"))},
    **{op + ".un": (cmp, False) for op, cmp in (("bge", ">="), ("bgt", ">"), ("ble", "<="), ("blt", "<"))},
}
BRANCH = {"br", "brfalse", "brtrue"} | {op for op in COMPARE if op.startswith("b")}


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
    if marker == 0x15 and NULLABLE_F32_TAG in (value_types or {}):
        require(blob[index:index+len(NULLABLE_F32_BLOB)] == NULLABLE_F32_BLOB,
                "unsupported closed value type; expected scoped Nullable<Single>")
        return "val:" + NULLABLE_F32_TAG, index + len(NULLABLE_F32_BLOB)
    if marker == 0x11:  # ELEMENT_TYPE_VALUETYPE, TypeDefOrRefEncoded follows.
        coded, end = compressed_uint(blob, index + 1)
        rid = coded >> 2
        require(coded & 3 in (0, 1) and 0 < rid <= 0xffffff, "expected a local TypeDef or bound TypeRef")
        tag = 0x02000000 if coded & 3 == 0 else 0x01000000
        token = f"0x{tag | rid:08x}"
        if enum32.get(token) in {"08", "09"}:
            return int(enum32[token], 16), end
        if token in (value_types or {}) and token != NULLABLE_F32_TAG:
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


def signature(record, enum32=None, ref_types=None, value_types=None):
    blob = bytes.fromhex(record.get("signature_hex") or "")
    require(len(blob) >= 3 and blob[0] in {0, 0x20} and blob[1] <= 32,
            "requires a non-generic default signature")
    enum32 = enum32 or {}
    ref_types = ref_types or {}

    def abi_type(index):
        if index < len(blob) and blob[index] == 0x0e:
            require(ref_types.get(MANAGED_STRING_TAG) == "System.String",
                    "System.String signature requires the checked native string ABI")
            return "ref:" + MANAGED_STRING_TAG, index + 1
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
        require(name in EXTERNAL_SCOPES and token in refs and refs[token].get("full_name") == name
                and refs[token].get("scope_assembly") == EXTERNAL_SCOPES[name],
                "external TypeRef is not an audited supported scoped type")


def check_value_types(bindings, index, assembly, enum32, fields, externals=None, camera_values=None, bounds_positions=False, nullable_float=False):
    classes = {x.get("metadata_token"): x for x in index["classes"] if x.get("assembly") == assembly}
    for token, size in bindings.items():
        if token.startswith("0x01"):
            name = (externals or {}).get(token)
            if name == "UnityEngine.Rect" or (name == "UnityEngine.Vector3" and (bounds_positions or nullable_float)):
                require((bounds_positions and (token, size) == (BOUNDS_ABI["rect"], 16))
                        or (name == "UnityEngine.Vector3" and (token, size) == (BOUNDS_ABI["vec3"], 12)),
                        "external Rect requires the exact audited Bounds ABI")
            elif name in CAMERA_VALUE_FIELDS:
                require((camera_values or {}).get(name) == token and size == 4 * len(CAMERA_VALUE_FIELDS[name]),
                        "external camera value requires an audited aggregate binding")
            else:
                require(name == "UnityEngine.Vector2" and size == 8,
                        "only a verified 8-byte Unity Vector2 is supported externally")
            continue
        require(size in (4, 8), "larger values require an audited external camera ABI")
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
    if op.endswith(".s") and op[:-2] in BRANCH:
        return op[:-2]
    if op == "ldarg.s":
        return "ldarg"
    return op


def load_arg(index, operand):
    # Old dumps stringify dncil.Argument as “argument(0x0000)”.
    if isinstance(operand, str) and operand.startswith("argument(") and operand.endswith(")"):
        operand = int(operand[9:-1], 0)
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


PLAYER_FIND_ELEMENT="0x020009d2"
PLAYER_FIND_ARRAY="0x02d00002"
PLAYER_BOOL_ARRAY="0x02c00002"
GROUND_ACTION_TAG="0x02f002a0"
TRANSFORM_LIST_SPEC="15120501120d"
GROWING_TRANSFORM_LIST="0x02b00001"
PLAYERDATA_ZONE_LIST="0x02b00003"
PLAYERDATA_INT32_LIST="0x02b00004"
PLAYERDATA_ZONE_LIST_SPEC="1512050111a4cc"
PLAYERDATA_INT32_LIST_SPEC="1512050108"
PLAYERDATA_INT32_LIST_LOCALS="0704151205010815120501080808"
WEAPON_LEVELINIT=0x06003e6d
WEAPON_LEVELINIT_LOCALS="070212903c1d08"
CURSE_WEAPON_ARRAY="0x02e0000d"
CURSE_WEAPON_SITES=(0x222b51,0x222b5b,0x222b5d,0x222b62)
WEAPON_PREFABS_LOCALS="0703118d5c1d118d5c08"
WEAPON_ENUM_ARRAY="0x02e0000e"
WEAPON_DICTIONARY="0x02b0001d"
WEAPON_PREFABS_METHODS={
    0x06003e93:("Init","20020112a8e4120d","238ba2359c247aa998c1d52f7074e8f38d982bd247ef1588f8e8606ae516873f"),
    0x06003e94:("GetWeapon","200112a974118d5c","1d22af388bbb8a01f0309d000e138aeae3a1886307a030ff8cfe1ad05e05f4c7"),
    0x06003e95:("InitWeapon","200101118d5c","1c52fd6018d9f11dd27d6b7045380dbb364676ad6502095bbd9061e6c23d0362"),
}
WEAPON_DICT_SITES={0x223baf:"newobj",0x223bb4:"stfld",0x223c07:"ldfld",0x223c0d:"get",0x223d84:"ldfld",0x223d8b:"set"}


PLAYERDATA_LIST_CTORS={
    0x06000e82:(0x92525,0x67c,"737c06000a",PLAYERDATA_ZONE_LIST_SPEC,PLAYERDATA_ZONE_LIST,"zone",".ctor"),
    0x06000e89:(0x926ac,0x183,"738301000a",PLAYERDATA_INT32_LIST_SPEC,PLAYERDATA_INT32_LIST,"int32","CreateCursePuzzleVariables"),
}


def playerdata_list_ctor_site(token, record, ins, operand):
    site, member, code, spec, tag, helper, name = PLAYERDATA_LIST_CTORS[token]
    require((record.get("assembly"),record.get("declaring_type_token"),record.get("type"),
             record.get("name"),record.get("signature_hex"),record.get("is_static")) ==
            ("Assembly-CSharp.dll","0x0200040b","PlayerData",name,"200001",False)
            and ins.get("offset")==site and ins.get("opcode")=="newobj" and ins.get("bytes")==code
            and isinstance(operand,dict)
            and (operand.get("kind"),operand.get("table"),operand.get("rid"),operand.get("signature_hex")) ==
            ("metadata_token","MemberRef",member,"200001")
            and operand.get("symbol") in ("::.ctor","System.Collections.Generic.List`1::.ctor"),
            "unverified PlayerData closed List constructor site")
    # The startup probe proves the raw MemberRef before attaching a receipt.
    # Legacy sidecar rows omit these owner fields; if present, they must agree.
    keys=("declaring_symbol","scope_assembly","scope_public_key_token","owner_type_spec_hex")
    require(not any(k in operand for k in keys) or tuple(operand.get(k) for k in keys)==
            ("System.Collections.Generic.List`1::.ctor","mscorlib","b77a5c561934e089",spec),
            "unverified PlayerData closed List constructor scope")
    return tag,helper


INVENTORY_CTOR=0x06000ef0
INVENTORIES_CTOR=0x06000eee
INVENTORY_LISTS=(
    (0x944fa,0x686,0x02000357,"15120501118d5c",0x1805,"_weapons",8,"0x02b00005","weapon"),
    (0x94505,0x687,0x02000358,"15120501118d60",0x1806,"_supers",12,"0x02b00006","super"),
    (0x94510,0x688,0x02000359,"15120501118d64",0x1807,"_charms",16,"0x02b00007","charm"),
)
INVENTORY_LIST_CTORS={row[0]:row for row in INVENTORY_LISTS}
INVENTORY_LIST_FIELDS={row[0]+5:row for row in INVENTORY_LISTS}
INVENTORY_ADD_SITES=(0x94525,0x94535)


def inventory_member_site(ins, operand, opcode, rid, name, signature, spec):
    instruction=(b"\x73" if opcode=="newobj" else b"\x6f")+(0x0a000000|rid).to_bytes(4,"little")
    method="System.Collections.Generic.List`1::"+name
    require(ins.get("opcode")==opcode and ins.get("bytes")==instruction.hex() and isinstance(operand,dict)
            and tuple(operand.get(x) for x in ("kind","table","rid","signature_hex"))==
            ("metadata_token","MemberRef",rid,signature)
            and operand.get("symbol") in ("::"+name,method),
            "unverified original inventory closed list member")
    keys=("declaring_symbol","scope_assembly","scope_public_key_token","owner_type_spec_hex")
    # Only the raw linked receipt admits missing legacy sidecar scope. Any
    # supplied scope must match the signed TypeSpec exactly in all fields.
    require(not any(k in operand for k in keys) or tuple(operand.get(k) for k in keys)==
            (method,"mscorlib","b77a5c561934e089",spec),
            "unverified original inventory closed list scope")


COIN_PARENT_CTOR=0x06000e82
COIN_PROGRESS_CTOR=0x06000ef7
COIN_PARENT_SITES={0x9254d:(0x92552,0x17e3,"coinManager"),
                   0x92558:(0x9255d,0x17e4,"levelCoinManager")}
COIN_PROGRESS_OWNER="0x02000412"
COIN_PARENT_OWNER="0x0200040b"


def coin_body_digest(record):
    """Tie the narrow binding to exactly the audited metadata and IL sidecar."""
    keys=("assembly","type","declaring_type_token","name","signature_hex","rva","is_static","is_virtual",
          "body_status","local_signature_hex","exception_handlers","instructions")
    return sha256(json.dumps([record.get(k) for k in keys],sort_keys=True,separators=(",",":")).encode()).hexdigest()


def coin_progress_site(record, ins, position, fields):
    items=record.get("instructions") or []
    offset=ins.get("offset")
    require(offset in COIN_PARENT_SITES and position>0 and len(items)>position+1,
            "unverified original coin manager creation site")
    store_offset, field, symbol=COIN_PARENT_SITES[offset]
    base,store=items[position-1],items[position+1]
    operand=ins.get("operand")
    f=store.get("operand")
    require(base.get("offset")==offset-1 and base.get("opcode")=="ldarg.0" and base.get("bytes")=="02"
            and ins.get("opcode")=="newobj" and ins.get("bytes")=="73f70e0006" and isinstance(operand,dict)
            and tuple(operand.get(k) for k in ("kind","table","rid","symbol"))==
            ("metadata_token","MethodDef",0xef7,"PlayerCoinManager::.ctor")
            and store.get("offset")==store_offset and store.get("opcode")=="stfld"
            and store.get("bytes")=="7d"+(0x04000000|field).to_bytes(4,"little").hex()
            and isinstance(f,dict) and tuple(f.get(k) for k in ("kind","table","rid","declaring_type_token","symbol"))==
            ("metadata_token","Field",field,COIN_PARENT_OWNER,"PlayerData::"+symbol)
            and (fields or {}).get(f"0x{0x04000000|field:08x}",{}).get("signature_hex")=="06129048",
            "unverified original coin manager creation site or corresponding store")


def validate_coin_progress_binding(proof, methods, fields, object_sizes, ref_types):
    parent=methods.get(COIN_PARENT_CTOR,{})
    callee=methods.get(COIN_PROGRESS_CTOR,{})
    require(isinstance(proof,dict) and proof.get("verified_private_coin_native_source") is True
            and proof.get("parent_digest")==coin_body_digest(parent)
            and proof.get("callee_digest")==coin_body_digest(callee)
            and proof.get("type")==COIN_PROGRESS_OWNER and proof.get("payload_bytes")==16
            and (object_sizes or {}).get(COIN_PROGRESS_OWNER)==16
            and (object_sizes or {}).get(COIN_PARENT_OWNER)==104
            and ref_types.get(COIN_PROGRESS_OWNER)=="PlayerCoinManager" and ref_types.get(COIN_PARENT_OWNER)=="PlayerData",
            "invalid original private coin manager registration")
    require(tuple(parent.get(k) for k in ("assembly","type","declaring_type_token","name","signature_hex","is_static","body_status"))==
            ("Assembly-CSharp.dll","PlayerData",COIN_PARENT_OWNER,".ctor","200001",False,"decoded")
            and parent.get("exception_handlers")==[]
            and tuple(callee.get(k) for k in ("assembly","type","declaring_type_token","name","signature_hex","is_static","body_status"))==
            ("Assembly-CSharp.dll","PlayerCoinManager",COIN_PROGRESS_OWNER,".ctor","200001",False,"decoded")
            and callee.get("exception_handlers")==[{"handler_type":"2","try_start":60,"try_end":118,
                                                     "handler_start":118,"handler_end":138}],
            "invalid original private coin ctor/caller scope")
    offsets=proof.get("parent_store_offsets",{})
    require(offsets=={0x17e3:72,0x17e4:76},
            "invalid original private coin manager parent layout")
    seen=set()
    for i, ins in enumerate(parent.get("instructions") or []):
        if ins.get("offset") in COIN_PARENT_SITES:
            coin_progress_site(parent,ins,i,fields)
            _,rid,symbol=COIN_PARENT_SITES[ins["offset"]]
            require((fields or {}).get(f"0x{0x04000000|rid:08x}")=={
                        "owner":"PlayerData","owner_token":COIN_PARENT_OWNER,"symbol":"PlayerData::"+symbol,
                        "signature_hex":"06129048","offset":offsets[rid],"object_size":104},
                    "invalid original private coin manager parent field binding")
            seen.add(ins["offset"])
    require(seen==set(COIN_PARENT_SITES),"missing original private coin manager site")


LEVEL_PROGRESS_CTOR=0x06000f10
LEVEL_PROGRESS_OWNER="0x02000418"
LEVEL_PARENT_SITE=0x9256e
LEVEL_PARENT_STORE=0x040017ec
LEVEL_PARENT_SYMBOL="PlayerData::levelDataManager"
LEVEL_PARENT_LAYOUT={"owner":"PlayerData","owner_token":COIN_PARENT_OWNER,"symbol":LEVEL_PARENT_SYMBOL,
                     "signature_hex":"06129060","offset":96,"object_size":104}


def level_progress_site(record, ins, position, fields):
    items=record.get("instructions") or []
    require(ins.get("offset")==LEVEL_PARENT_SITE and position>0 and len(items)>position+1,
            "unverified original level manager creation site")
    base,store=items[position-1],items[position+1]
    operand=ins.get("operand")
    f=store.get("operand")
    require(base.get("offset")==LEVEL_PARENT_SITE-1 and base.get("opcode")=="ldarg.0" and base.get("bytes")=="02"
            and ins.get("opcode")=="newobj" and ins.get("bytes")=="73100f0006" and isinstance(operand,dict)
            and tuple(operand.get(k) for k in ("kind","table","rid","symbol"))==
            ("metadata_token","MethodDef",0xf10,"PlayerLevelDataManager::.ctor")
            and store.get("offset")==LEVEL_PARENT_SITE+5 and store.get("opcode")=="stfld"
            and store.get("bytes")=="7dec170004" and isinstance(f,dict)
            and tuple(f.get(k) for k in ("kind","table","rid","declaring_type_token","symbol"))==
            ("metadata_token","Field",LEVEL_PARENT_STORE&0xffffff,COIN_PARENT_OWNER,LEVEL_PARENT_SYMBOL)
            and (fields or {}).get(f"0x{LEVEL_PARENT_STORE:08x}")==LEVEL_PARENT_LAYOUT,
            "unverified original level manager creation site or corresponding store")


def validate_level_progress_binding(proof, methods, fields, object_sizes, ref_types):
    parent=methods.get(COIN_PARENT_CTOR,{})
    callee=methods.get(LEVEL_PROGRESS_CTOR,{})
    require(isinstance(proof,dict) and proof.get("verified_private_level_native_source") is True
            and proof.get("parent_digest")==coin_body_digest(parent)
            and proof.get("callee_digest")==coin_body_digest(callee)
            and proof.get("type")==LEVEL_PROGRESS_OWNER and proof.get("payload_bytes")==8
            and proof.get("parent_store_offset")==96
            and (object_sizes or {}).get(LEVEL_PROGRESS_OWNER)==8
            and (object_sizes or {}).get(COIN_PARENT_OWNER)==104
            and ref_types.get(LEVEL_PROGRESS_OWNER)=="PlayerLevelDataManager"
            and ref_types.get(COIN_PARENT_OWNER)=="PlayerData",
            "invalid original private level manager registration")
    for record,name,owner,locals_hex in ((parent,"PlayerData",COIN_PARENT_OWNER,None),
                                        (callee,"PlayerLevelDataManager",LEVEL_PROGRESS_OWNER,
                                         "0704118bb81d118bb808129064")):
        require(tuple(record.get(k) for k in ("assembly","type","declaring_type_token","name","signature_hex",
                                              "is_static","body_status","exception_handlers"))==
                ("Assembly-CSharp.dll",name,owner,".ctor","200001",False,"decoded",[])
                and (locals_hex is None or record.get("local_signature_hex")==locals_hex),
                "invalid original private level ctor/caller scope")
    sites=[(i,ins) for i,ins in enumerate(parent.get("instructions") or []) if ins.get("offset")==LEVEL_PARENT_SITE]
    require(len(sites)==1,"missing or repeated original private level manager site")
    i,ins=sites[0]
    level_progress_site(parent,ins,i,fields)


MAP_PROGRESS_CTOR=0x06000f0d
MAP_PROGRESS_OWNER="0x02000417"
MAP_PROGRESS_LIST_TAG="0x02b0000a"
MAP_PROGRESS_ARRAY_TAG="0x02d0000a"
MAP_PROGRESS_LIST_SPEC="15120501129054"
MAP_PROGRESS_CODE=(
    (0x94e37,"ldarg.0","02"), (0x94e38,"ldc.i4.3","19"), (0x94e39,"stfld","7d21180004"),
    (0x94e3e,"ldarg.0","02"), (0x94e3f,"call","288c01000a"), (0x94e44,"ldarg.0","02"),
    (0x94e45,"newobj","739306000a"), (0x94e4a,"stfld","7d22180004"), (0x94e4f,"ret","2a"),
)


def validate_map_progress_proof(proof, methods, fields, object_sizes, ref_types,
                                closed_lists, array_types, value_types):
    require(isinstance(proof,dict) and proof.get("proves_runtime_enumeration") is False
            and proof.get("list_sites",{}).get((MAP_PROGRESS_CTOR,0x94e45))==(0x0a000693,0x04001822),
            "invalid original map progression source receipt")
    layouts=proof.get("layouts",{})
    require(isinstance(layouts,dict) and layouts.get("object_sizes",{}).get(MAP_PROGRESS_OWNER)==8
            and layouts.get("closed_list_slots",{}).get("0x04001822")==
            {"spec":MAP_PROGRESS_LIST_SPEC,"element":"0x02000415"}
            and ref_types.get(MAP_PROGRESS_OWNER)=="MapDataManager"
            and (object_sizes or {}).get(MAP_PROGRESS_OWNER)==8,
            "invalid original map progression layout")
    for f,symbol,sig,offset in (("0x04001821","currentMap","06118be0",0),
                                ("0x04001822","mapData","06"+MAP_PROGRESS_LIST_SPEC,4)):
        expect={"owner":"MapDataManager","owner_token":MAP_PROGRESS_OWNER,"symbol":"MapDataManager::"+symbol,
                "signature_hex":sig,"offset":offset,"object_size":8}
        require((fields or {}).get(f)==expect and layouts.get("fields",{}).get(f)==expect,
                "invalid original map progression field layout")
    rec=methods.get(MAP_PROGRESS_CTOR,{})
    require(tuple(rec.get(k) for k in ("assembly","type","declaring_type_token","name","signature_hex",
                                      "is_static","body_status","exception_handlers"))==
            ("Assembly-CSharp.dll","MapDataManager",MAP_PROGRESS_OWNER,".ctor","200001",False,"decoded",[])
            and not rec.get("local_signature_hex")
            and tuple((x.get("offset"),x.get("opcode"),x.get("bytes"))
                      for x in rec.get("instructions",()))==MAP_PROGRESS_CODE,
            "invalid original map progression constructor body")
    require(not ({MAP_PROGRESS_LIST_TAG,MAP_PROGRESS_ARRAY_TAG}&(set(ref_types)|set(value_types or {})
                 |{v.get("tag") for v in closed_lists.values()}|{v.get("tag") for v in (array_types or {}).values()})),
            "map progression type tags collide with unrelated binding")


def validate_player_inventory_proof(proof, methods, fields, object_sizes, ref_types,
                                    closed_lists, array_types, value_types):
    list_fields={0x04000000|rid:(offset,sig) for _,_,_,sig,rid,_,offset,_,_ in INVENTORY_LISTS}
    layouts={0x02000410:{"payload_size":12,"fields":{0x040017ff:(0,"i4"),0x04001800:(4,0x02000411),
                                                   0x04001801:(8,0x02000411)}},
             0x02000411:{"payload_size":20,"fields":{0x04001803:(0,"i4"),0x04001804:(4,"bool"),**list_fields}}}
    require(proof=={"layouts":layouts,
                    "closed_list_ctors":{row[0]:(0x0a000000|row[1],row[2],row[3]) for row in INVENTORY_LISTS},
                    "weapon_add_sites":INVENTORY_ADD_SITES,"weapon_initial_growth_capacity":4,
                    "supports_general_runtime_list":False},
            "invalid original inventory closed list proof")
    for k,name,size,expected in (
            (INVENTORIES_CTOR,"PlayerInventories",12,((0x17ff,"dummy","0608",0),
               (0x1800,"playerOne","06129044",4),(0x1801,"playerTwo","06129044",8))),
            (INVENTORY_CTOR,"PlayerInventory",20,((0x1803,"money","0608",0),(0x1804,"newPurchase","0602",4),
               *((row[4],row[5],"06"+row[3],row[6]) for row in INVENTORY_LISTS)))):
        owner="0x02000410" if k==INVENTORIES_CTOR else "0x02000411"
        record=methods.get(k,{})
        require(tuple(record.get(x) for x in ("assembly","declaring_type_token","type","name","signature_hex"))==
                ("Assembly-CSharp.dll",owner,name,".ctor","200001") and nonvirtual_instance(record)
                and ref_types.get(owner)==name and (object_sizes or {}).get(owner)==size,
                "invalid original inventory exact constructor or layout")
        for rid,label,sig,offset in expected:
            field=(fields or {}).get(f"0x{0x04000000|rid:08x}",{})
            require(tuple(field.get(x) for x in ("owner","owner_token","symbol","signature_hex","object_size","offset"))==
                    (name,owner,name+"::"+label,sig,size,offset),
                    "invalid original inventory exact field layout")
    inventory_tags={row[7] for row in INVENTORY_LISTS}|{"0x02e00009","0x02e0000a","0x02e0000b"}
    require(not (inventory_tags & (set(ref_types)|set(value_types or {})
             |{a.get("tag") for a in (array_types or {}).values()}|{v.get("tag") for v in closed_lists.values()})),
            "inventory list runtime tag collides with an unrelated binding")


PLAYERDATA_PUZZLE_LIST_CALLS = {
    **{site: ("add",0x184,"Add","2001011300",2,False)
       for site in (0x926b4,0x926bb,0x926c2,0x926c9,0x926d0,0x926d7,0x926de,0x926e5)},
    0x92703:("count",0x185,"get_Count","200008",1,True),
    0x92717:("item",0x186,"get_Item","2001130008",2,True),
    0x92720:("item",0x186,"get_Item","2001130008",2,True),
    0x92725:("remove",0x24f,"Remove","2001021300",2,True),
}


PAUSE_STATE_READS={0x06003d64:(0x21d157,),0x06004105:(0x233a73,),0x06003ae9:(0x2109bc,),
                   0x06003aea:(0x210a48,),0x06003aeb:(0x210ac1,)}
PAUSE_STATE_WRITES={0x06003ae6:(0x21098c,0),0x06003ae9:(0x2109c9,1),0x06003aea:(0x210a54,0)}
PAUSE_STATE_READERS={0x06003d64:("0x02000a1d","LevelPlayerController","OnDeath"),
                     0x06004105:("0x02000a99","PlanePlayerController","OnDeath"),
                     0x06003ae6:("0x020009ca","PauseManager","Reset"),
                     0x06003ae9:("0x020009ca","PauseManager","Pause"),
                     0x06003aea:("0x020009ca","PauseManager","Unpause"),
                     0x06003aeb:("0x020009ca","PauseManager","Toggle")}
PAUSE_STATE_BODY_SHA={
    0x06003d64:"f9a447cef068b192244bfd372a7ef3ff7a6759af2e17ef9b901132c07e645355",
    0x06004105:"a57cdee9c5b9f330c245e64605b2dabe592b93fa077f4f56b790974e67b7cd2f",
    0x06003ae6:"542d691aff826c8b802d6a36ef8a0c005fcc623219a8b545ebca7fa1487c621d",
    0x06003ae9:"325af095c6feac18d52fc5b07fb4c1f4e306ade406f4351e889602bcd6f2c571",
    0x06003aea:"6b3cef0b7c753dbcf52ca1628077575e5a92740a12491892911adbd86a354d93",
    0x06003aeb:"c5bcb3e428ceda7f7a69b12d26d9c4044741911a25b9742df5327aad62c6b4cb",
}
PLAYER_REVIVE_SITES={0x06003b37:(0x21d25d,0x21d263,0x21d268),0x06003b3a:(0x21d270,0x21d276,0x21d27b)}
PLAYER_REVIVE_NAMES={0x06003b37:"OnPreRevive",0x06003b3a:"OnRevive"}
PLAYER_REVIVE_POSITION={
    0x06003b37:(0x21226c,"06f0756358ede20b8ddbe0ff8f55c7cca18ad89243df34d92c8e2fa2a64c36b6"),
    0x06003b3a:(0x212343,"c5c795f2193c7eb389f0b05989e6a166be40cad6364819151674b2117fbcd658"),
}

PLAYER_REVIVE_EVENTS={0x06003b37:0x06003cad,0x06003b3a:0x06003caf}
PLAYER_REVIVE_AT={site:(slot,j) for slot,sites in PLAYER_REVIVE_SITES.items() for j,site in enumerate(sites[:2])}
PLANE_STARTDEAD=0x06004107
PLANE_STARTDEAD_DELTA=0x168c4
PLAYER_REVIVE_ACCESSORS={
    0x06003cad:('add_OnPreReviveEvent', 'add', 100678455, 'fc92f93dfe85d8049a9760d06cb482b99acd72e824bd7cc6f2b5d2607ec955ff'),
    0x06003cae:('remove_OnPreReviveEvent', 'remove', 100678455, '931ea96498689be3bc6d6bddeb060db025629abc2197657c9c150812441dac0d'),
    0x06003caf:('add_OnReviveEvent', 'add', 100678458, '3d3813c4eaf60a327b19913e2fe13fd6965cb11fa51f0700bc9154afc54bcb60'),
    0x06003cb0:('remove_OnReviveEvent', 'remove', 100678458, '756fb77f45a450367c4a5873c7f90fa425a0dbbde3b0e94115e0c551d74de831'),
}
PLAYER_REVIVE_DISPATCH={
    0x06003cb7:('OnParrySwitch', 67126284, 1871763, 1871774, 1871790, 1871795, None, 'c8358a620545fc4833dbc0cb49f23b112255ca1776e2f2799d6823037a48f766'),
    0x06003cb8:('OnReviveParryAnimComplete', 67126285, 1871881, 1871892, 1871908, 1871913, 1871915, '0b2be4a51cd8b03d2cf2a0c48ebb0d40b19d1588331145694d4117d1b083ff94'),
    0x06003cb9:('ReviveOutOfFrame', 67126284, 1872131, 1872142, 1872153, 1872158, None, '1d774e8775a9c9468bad722cb9ab83fd3525c096ee81d2e31932cf3825d98d67'),
    0x06003cba:('OnReviveStealAnimComplete', 67126285, 1872214, 1872225, 1872241, 1872246, 1872248, '9d397653686cbda7bdf85d2ce480588ee16d813594bf481ad727a2532e988a4b'),
}
PLAYER_DEATH_ACCESSORS={
    0x060042bd: ("add_OnPlayerDeathEvent","add","1847aa875d79a2c0c95bd50a5dcd3e76ff63f01ac6123b9ec578db6567d44c9f"),
    0x060042be: ("remove_OnPlayerDeathEvent","remove","22a7185bf7f02d81c42caab2d9df61396e8bb0dfc9bd7b058c96ea57564ef6d8"),
}
PLAYER_DEATH_READS=(0x23d648,0x23d653)
PLAYER_STATS_ACTION_SITES={
    0x060042c8:((0x23c876,0x060042cd,0x060012dc,1),(0x23c88c,0x060042ce,0x060012e0,1)),
    0x060042c9:((0x23cb80,0x060042cd,0x060012dd,0),(0x23cb96,0x060042ce,0x060012e1,0)),
}
PLAYER_STATS_ACTION="ref:0x02f002a1"

PLAYER_DEATH_FIELD_ACCESSES={
    0x060042bd:((0x23c52d,"ldfld"),(0x23c536,"ldflda")),
    0x060042be:((0x23c565,"ldfld"),(0x23c56e,"ldflda")),
    0x060042e3:tuple((site,"ldfld") for site in PLAYER_DEATH_READS),
}

PLAYER_MUGMAN_READS={
    0x06003d0a: (0x21b088,0x21b0a2),
    0x060040b8: (0x2313ff,0x231445),
    0x06003a10: (0x20e6f1,),
}
PLAYER_MUGMAN_WRITE=(0x06003a10,0x20e6e1)
PLAYER_MUGMAN_CALLERS={
    0x06003d0a: ("0x02000a11","LevelPlayerAnimationController","LevelInit","200001"),
    0x060040b8: ("0x02000a91","PlanePlayerAnimationController","LevelInit","200001"),
    0x06003a10: ("0x020009aa","SlotSelectScreen","EnterGame","200001"),
}

PLAYER_MANAGER_DICT_TAG="0x02b0000d"
PLAYER_MANAGER_DICT_SPEC="151225020812a748"
PLAYER_MANAGER_DICT_READS={
    0x06004255:(0x23aad0,0x23aadc), 0x06004270:(0x23bd4b,),
    0x06004271:(0x23bd59,), 0x06004272:(0x23bd6d,0x23bd79),
    0x06004273:(0x23bd87,),
}
PLAYER_MANAGER_DICT_CALLS={
    (0x06004255,0x23aac6):("newobj",0xb18,".ctor","200001","new"),
    (0x06004255,0x23aad7):("callvirt",0xb19,"Add","20020113001301","add"),
    (0x06004255,0x23aae3):("callvirt",0xb19,"Add","20020113001301","add"),
    (0x06004270,0x23bd52):("callvirt",0xb2e,"set_Item","20020113001301","set"),
    (0x06004271,0x23bd60):("callvirt",0xb2e,"set_Item","20020113001301","set"),
    (0x06004272,0x23bd74):("callvirt",0xb2e,"set_Item","20020113001301","set"),
    (0x06004272,0x23bd80):("callvirt",0xb2e,"set_Item","20020113001301","set"),
    (0x06004273,0x23bd8d):("callvirt",0xb2f,"get_Item","200113011300","get"),
}


def player_manager_dictionary_member(ins,operand,expected):
    op,rid,name,sig,_=expected
    symbol="System.Collections.Generic.Dictionary`2::"+name
    require(ins["opcode"]==op and ins.get("bytes")==(
            bytes([0x73 if op=="newobj" else 0x6f])+(0x0a000000|rid).to_bytes(4,"little")).hex()
            and isinstance(operand,dict) and
            tuple(operand.get(k) for k in ("kind","table","rid","signature_hex"))==
            ("metadata_token","MemberRef",rid,sig) and operand.get("symbol") in ("::"+name,symbol),
            "original PlayerManager dictionary member changed")
    keys=("declaring_symbol","scope_assembly","scope_public_key_token","owner_type_spec_hex")
    require(not any(k in operand for k in keys) or tuple(operand.get(k) for k in keys)==
            (symbol,"mscorlib","b77a5c561934e089",PLAYER_MANAGER_DICT_SPEC),
            "original PlayerManager dictionary scope changed")


PLAYERDATA_PUZZLE_ARRAY = {
    0x926f0:("newarr","8d90000001"), 0x926f5:("stfld","7dcf170004"),
    0x9270f:("ldfld","7bcf170004"), 0x9271c:("stelem.i4","9e"),
    0x92731:("ldfld","7bcf170004"), 0x92736:("ldlen","8e"),
}


def playerdata_puzzle_call(proof,ins,operand):
    site=ins["offset"]
    operation,rid,name,sig,depth,result=PLAYERDATA_PUZZLE_LIST_CALLS[site]
    require(proof.get("puzzle_native_prefix")=={
        "closed_spec":PLAYERDATA_INT32_LIST_SPEC,"first_capacity":4,"second_capacity":8,
        "mono_tokens":(0x06000d1d,0x06000d5b,0x06000d5c),
        "managed_exception_dispatch":False,"remove_authenticated":False}
        and site in proof["puzzle_int32_sites"].get(operation,()),
        "unverified original PlayerData Int32 list call")
    if operation=="remove":
        require(proof.get("puzzle_native_remove")=={"closed_spec":PLAYERDATA_INT32_LIST_SPEC,
                "remove_method":0x06000d4c,"first_match":True,"clears_tail":True,
                "managed_exception_dispatch":False},"unverified original PlayerData Int32 list Remove")
    inventory_member_site(ins,operand,"callvirt",rid,name,sig,PLAYERDATA_INT32_LIST_SPEC)
    return ("get_item" if operation=="item" else operation),depth,result


def validate_playerdata_list_proof(proof, fields, object_sizes, ref_types, closed_lists, array_types, value_types):
    owner="0x0200040b"
    zone_field=(fields or {}).get("0x040017d2",{})
    native_tags={PLAYERDATA_ZONE_LIST,PLAYERDATA_INT32_LIST,"0x02e00008"}
    require(isinstance(proof,dict) and proof.get("original_playerdata_lists_verified") is True
            and tuple(proof.get(k) for k in ("zone_ctor_method","zone_ctor_site","zone_ctor_member","zone_element_type",
                "zone_store_field","puzzle_init_method","mono_ctor","mono_cctor","mono_get_count","element_width",
                "initial_count","initial_capacity","initial_version")) ==
            (0x06000e82,0x92525,0x0a00067c,0x02000933,0x040017d2,0x06000e89,0x06000d09,0x06000d0d,0x06000d5b,4,0,0,0)
            and isinstance(proof.get("puzzle_int32_sites"),dict) and proof["puzzle_int32_sites"].get("ctor")== (0x926ac,)
            and proof.get("element_has_references") is False and proof.get("covers_mutator_runtime") is False
            and ref_types.get(owner)=="PlayerData" and (object_sizes or {}).get(owner)==104
            and tuple(zone_field.get(k) for k in ("owner","owner_token","symbol","signature_hex","object_size","offset"))==
            ("PlayerData",owner,"PlayerData::usedChessBossZones","06"+PLAYERDATA_ZONE_LIST_SPEC,104,28)
            and not (native_tags & (set(ref_types)|set(value_types or {})
                |{a["tag"] for a in (array_types or {}).values()}|{v.get("tag") for v in closed_lists.values()})),
            "invalid original PlayerData closed value-list proof or layout")



def declaring_type(token, record, method_owners):
    audited = record.get("declaring_type_token")
    supplied = method_owners.get(f"0x{token:08x}")
    require(not audited or not supplied or audited == supplied,
            "method owner token disagrees with managed metadata")
    return audited or supplied


def nonvirtual_instance(record):
    """Only a proven nonvirtual instance MethodDef may lower callvirt directly."""
    flags = record.get("method_flags") or ""
    if not isinstance(flags, str):
        return False
    for key, flag in (("is_virtual", "mdVirtual"), ("is_static", "mdStatic")):
        value = record.get(key)
        legacy = re.findall(rf"^\s*{flag}[ \t]+(True|False)[ \t]*$", flags, re.MULTILINE)
        if value is not None:
            if value is not False or (legacy and legacy != ["False"]):
                return False
        elif legacy != ["False"]:
            return False
    return True


def locals_signature(token, record, enum32, overrides, ref_types=None, value_types=None, player_find_array=False, playerdata_list_locals=False, weapon_levelinit=False, weapon_prefabs=False):
    audited = record.get("local_signature_hex")
    supplied = overrides.get(f"0x{token:08x}")
    require(audited is None or supplied is None or audited == supplied,
            "local signature conflicts with managed metadata")
    data = audited if audited is not None else supplied
    if weapon_prefabs:
        require(token==0x06003e93 and audited==WEAPON_PREFABS_LOCALS and enum32.get("0x02000357")=="08",
                "invalid original WeaponPrefabs local storage proof")
        return (0x08,"ref:"+WEAPON_ENUM_ARRAY,0x08)
    if weapon_levelinit:
        require(token==WEAPON_LEVELINIT and audited==WEAPON_LEVELINIT_LOCALS and
                (ref_types or {}).get("0x0200040f")=="PlayerLoadout",
                "invalid original WeaponManager local storage proof")
        return ("ref:0x0200040f","ref:"+CURSE_WEAPON_ARRAY)
    if playerdata_list_locals:
        require(token==0x06000e89 and audited==PLAYERDATA_INT32_LIST_LOCALS,
                "unverified original PlayerData Int32 list locals")
        return ("ref:"+PLAYERDATA_INT32_LIST,"ref:"+PLAYERDATA_INT32_LIST,0x08,0x08)
    if not data:
        return ()
    blob = bytes.fromhex(data)
    require(blob and blob[0] == 7, "expected a CLI local signature")
    count, index = compressed_uint(blob, 1)
    require(count <= 256, "too many local slots for this backend")
    slots = []
    for _ in range(count):
        if index < len(blob) and blob[index] == 0x0e:
            require((ref_types or {}).get(MANAGED_STRING_TAG) == "System.String",
                    "System.String local requires the checked native string ABI")
            marker = "ref:" + MANAGED_STRING_TAG
            index += 1
        elif index < len(blob) and blob[index]==0x1d and player_find_array:
            require(index+1<len(blob) and blob[index+1]==0x12,"original player array needs a class element")
            element,index=class_token_at(blob,index+2)
            require(element==PLAYER_FIND_ELEMENT and element in (ref_types or {}),
                    "original player array element is not the exact controller TypeDef")
            marker="ref:"+PLAYER_FIND_ARRAY
        elif index < len(blob) and blob[index] == 0x12:
            class_token, index = class_token_at(blob, index + 1, allow_external=True)
            require(class_token in (ref_types or {}), f"unbound local reference type {class_token}")
            marker = "ref:" + class_token
        else:
            marker, index = scalar_type(blob, index, enum32, value_types)
            require(marker in {0x02, 0x08, 0x09, 0x0c} or is_value(marker),
                    "requires int32, enum32, single, or a bound class/value local")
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


def ctor_factory(token, record, sig, fields, ref_types, method_owners, object_sizes,
                 *, original_playerdata=False):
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
    branches = [i for i,ins in enumerate(instructions[:-1])
                if normalize(ins["opcode"]) in BRANCH | {"ret"}]
    if original_playerdata:
        # Exact raw-authenticated constructor has a single forward branch
        # AFTER System.Object::.ctor. Every normal return still traverses it.
        require(token==0x06000e82 and owner=="0x0200040b" and size==104 and
                record.get("assembly")=="Assembly-CSharp.dll" and
                record.get("type")=="PlayerData" and record.get("signature_hex")=="200001" and
                record.get("exception_handlers")==[] and
                len(branches)==len(base_calls)==1 and base_calls[0]<branches[0] and
                instructions[base_calls[0]]["offset"]==0x92584 and
                (instructions[branches[0]]["offset"],instructions[branches[0]]["opcode"],
                 instructions[branches[0]].get("operand"))==(0x92593,"brfalse",0x925a7) and
                any(ins["offset"]==0x925a7 for ins in instructions[branches[0]+1:]),
                "factory PlayerData dialogue branch is not the authenticated forward branch")
    else:
        require(not branches,"factory requires a straight-line constructor with a verified System.Object base call")
    require(len(instructions) >= 3 and instructions[-1]["opcode"] == "ret"
            and len(base_calls) == 1 and base_calls[0] > 0
            and instructions[base_calls[0]-1]["opcode"] == "ldarg.0",
            "factory requires a verified System.Object base call")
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


def unity_inequality(operand):
    return (isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "MemberRef" and operand.get("symbol") == "UnityEngine.Object::op_Inequality"
            and operand.get("scope_assembly") == "UnityEngine.CoreModule"
            and operand.get("scope_public_key_token") == ""
            and operand.get("signature_hex") == "000202128205128205")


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

RAYCAST_GEOMETRY = {0x06003d47:"get_DefaultWidth",0x06003d48:"get_DefaultHeight",0x06003d4c:"get_DefaultCenter"}
RAYCAST_DIRECTIONS = {"up":(0x646,0x060016f6,0x7ff), "down":(0x647,0x060016f7,0x800),
                      "left":(0x980,0x060016f8,0x801), "right":(0x97f,0x060016f9,0x802)}
RAYCAST_COLLIDER_PROPS = "0x02000a1b"
RAYCAST_MOTOR_HIT = "0x02000a2e"


def raycast_vector2_direction(operand):
    if not isinstance(operand,dict) or operand.get("kind") != "metadata_token" or operand.get("table") != "MemberRef":
        return None
    if (operand.get("scope_assembly") != "UnityEngine.CoreModule" or operand.get("scope_public_key_token") != ""
            or operand.get("signature_hex") != "0000112d"):
        return None
    for name,(rid,_,_) in RAYCAST_DIRECTIONS.items():
        if operand.get("symbol") == "UnityEngine.Vector2::get_"+name and operand.get("rid") == rid:
            return name
    return None


def raycast_vector2_addition(operand):
    return unity_layer_member(operand,"UnityEngine.Vector2::op_Addition","0002112d112d112d") and operand.get("rid") == 0x484


def audit_raycast_directions(index, core, vector2):
    """Extract exact scoped CoreModule static binary32 vector literals."""
    owner = "0x02000200"
    rows = [r for r in index["classes"] if r.get("assembly") == "UnityEngine.CoreModule.dll"
            and r.get("metadata_token") == owner and r.get("full_name") == "UnityEngine.Vector2"]
    require(vector2 == "0x0100000b" and len(rows) == 1 and rows[0].get("layout_kind") == "sequential",
            "raycast directions need the original scoped Vector2 ABI")
    def body(token,name,sig):
        r = core.get(token,{})
        require(r.get("assembly") == "UnityEngine.CoreModule.dll" and r.get("declaring_type_token") == owner
                and r.get("type") == "UnityEngine.Vector2" and r.get("name") == name and r.get("signature_hex") == sig
                and r.get("body_status") == "decoded" and r.get("exception_handlers") == [],
                "missing exact original Vector2::"+name)
        return [ins for ins in r["instructions"] if ins["opcode"]!="nop"]
    def field(i,op,rid,name):
        o = i.get("operand")
        return (i["opcode"] == op and isinstance(o,dict) and o.get("kind")=="metadata_token"
                and o.get("table") == "Field" and o.get("declaring_type_token") == owner
                and o.get("rid") == rid and o.get("symbol") == "UnityEngine.Vector2::"+name)
    ctor = body(0x060016ce,".ctor","2002010c0c")
    require([i["opcode"] for i in ctor] == ["ldarg.0","ldarg.1","stfld","ldarg.0","ldarg.2","stfld","ret"]
            and field(ctor[2],"stfld",0x7fb,"x") and field(ctor[5],"stfld",0x7fc,"y"),
            "unverified exact original Vector2 constructor")
    addition = body(0x060016ea,"op_Addition","0002118800118800118800")
    expected = (("ldarga.s","ldfld","ldarga.s","ldfld","add")*2
                 + ("newobj","stloc.0","br","ldloc.0","ret"))
    require(tuple(x["opcode"] for x in addition)==expected and
            all(load_arg(2,addition[base+i]["operand"])==index
                for base in (0,5) for i,index in ((0,0),(2,1)))
            and all(field(addition[base+n],"ldfld",rid,name)
                    for base,rid,name in ((0,0x7fb,"x"),(5,0x7fc,"y")) for n in (1,3))
            and isinstance(addition[10].get("operand"),dict) and addition[10]["operand"].get("table")=="MethodDef"
            and addition[10]["operand"].get("rid")==0x16ce and addition[12]["operand"]==addition[13]["offset"],
            "unverified exact original Vector2 addition body")
    init = body(0x060016fc,".cctor","000001")
    result = {"addition":(0,1)}
    for name,(_,token,rid) in RAYCAST_DIRECTIONS.items():
        metadata = [f for f in rows[0].get("field_metadata",[]) if f.get("metadata_token")==f"0x04{rid:06x}"]
        require(len(metadata)==1 and metadata[0].get("name")==name+"Vector"
                and metadata[0].get("static") is True and metadata[0].get("signature_hex")=="06118800",
                "invalid native raycast static direction field")
        getter = body(token,"get_"+name,"0000118800")
        require([i["opcode"] for i in getter] == ["ldsfld","stloc.0","br","ldloc.0","ret"]
                and field(getter[0],"ldsfld",rid,name+"Vector") and getter[2]["operand"]==getter[3]["offset"],
                "unverified exact original Vector2 direction getter")
        stores = [i for i,x in enumerate(init) if field(x,"stsfld",rid,name+"Vector")]
        require(len(stores)==1 and stores[0]>=3, "missing unique original Vector2 static direction store")
        ins = init[stores[0]-3:stores[0]]
        require([i["opcode"] for i in ins] == ["ldc.r4","ldc.r4","newobj"]
                and isinstance(ins[2].get("operand"),dict) and ins[2]["operand"].get("table")=="MethodDef"
                and ins[2]["operand"].get("rid")==0x16ce,
                "unverified actual original Vector2 direction initializer")
        raw = [bytes.fromhex(i.get("bytes") or "") for i in ins[:2]]
        require(all(len(x)==5 and x[0]==0x22 for x in raw), "missing original binary32 direction bits")
        result[name] = tuple(int.from_bytes(x[1:],"little") for x in raw)
    return result


def audit_fixed_time(index, assembly):
    require(assembly == "Assembly-CSharp.dll", "fixed time binding requires the original game assembly")
    owners = [row for row in index["classes"]
              if row.get("assembly") == assembly and row.get("full_name") == "CupheadTime"]
    require(len(owners) == 1, "expected one audited CupheadTime TypeDef")
    owner = owners[0]
    fields = [field for field in owner.get("field_metadata", []) if field.get("name") == "globalSpeed"]
    require(len(fields) == 1 and fields[0].get("static") is True and fields[0].get("signature_hex") == "060c",
            "CupheadTime.globalSpeed must be an audited static float32")
    token, field = owner.get("metadata_token"), fields[0].get("metadata_token")
    require(isinstance(token, str) and re.fullmatch(r"0x02[0-9a-f]{6}", token) and token != "0x02000000"
            and isinstance(field, str) and re.fullmatch(r"0x04[0-9a-f]{6}", field) and field != "0x04000000",
            "invalid audited fixed-time owner or field token")
    return token, field


def unity_fixed_delta_time(operand):
    return (isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "MemberRef" and operand.get("scope_assembly") == "UnityEngine.CoreModule"
            and operand.get("scope_public_key_token") == ""
            and operand.get("symbol") == "UnityEngine.Time::get_fixedDeltaTime"
            and operand.get("signature_hex") == "00000c")


def rewired_get_axis(operand):
    return (isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "MemberRef"
            and operand.get("symbol") == "Rewired.Player::GetAxis"
            and operand.get("signature_hex") == "20010c08"
            and operand.get("scope_assembly") == "Rewired_Core"
            and operand.get("scope_public_key_token") == "")


REWIRED_BUTTON_QUERIES = {
    "Rewired.Player::GetButton": 0,     # held
    "Rewired.Player::GetButtonDown": 1, # pressed this tick
    "Rewired.Player::GetButtonUp": 2,   # released this tick
}


def rewired_button_query(operand):
    if (isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "MemberRef" and operand.get("signature_hex") == "20010208"
            and operand.get("scope_assembly") == "Rewired_Core"
            and operand.get("scope_public_key_token") == ""):
        return REWIRED_BUTTON_QUERIES.get(operand.get("symbol"))
    return None


def audit_vector2_math(index, externals, value_types):
    tokens = [token for token, name in externals.items() if name == "UnityEngine.Vector2"]
    require(len(tokens) == 1 and value_types.get(tokens[0]) == 8,
            "Vector2 math requires one bound 8-byte Unity Vector2 TypeRef")
    records = [row for row in index["classes"]
               if row.get("assembly") == "UnityEngine.CoreModule.dll"
               and row.get("full_name") == "UnityEngine.Vector2"]
    require(len(records) == 1 and records[0].get("base_type") == "System.ValueType"
            and records[0].get("layout_kind") == "sequential",
            "Vector2 math requires exact audited Unity CoreModule sequential layout")
    fields = records[0].get("field_metadata", [])
    require(all(type(f.get("static")) is bool for f in fields)
            and [(f.get("name"), f.get("signature_hex")) for f in fields if not f["static"]]
            == [("x", "060c"), ("y", "060c")],
            "Vector2 math requires exactly the audited x/y binary32 fields")
    return tokens[0]


def audit_camera_values(index, externals, value_types):
    bindings = {}
    for name, field_names in CAMERA_VALUE_FIELDS.items():
        tokens = [token for token, n in externals.items() if n == name]
        require(len(tokens) == 1 and value_types.get(tokens[0]) == 4 * len(field_names),
                f"{name} requires one correctly sized scoped TypeRef")
        records = [row for row in index["classes"]
                   if row.get("assembly") == "UnityEngine.CoreModule.dll" and row.get("full_name") == name]
        require(len(records) == 1 and records[0].get("base_type") == "System.ValueType"
                and records[0].get("layout_kind") == "sequential",
                f"{name} requires audited CoreModule sequential layout")
        fields = records[0].get("field_metadata", [])
        require(all(type(f.get("static")) is bool for f in fields)
                and [(f.get("name"), f.get("signature_hex")) for f in fields if not f["static"]]
                == [(field, "060c") for field in field_names],
                f"{name} fields disagree with the exact ordered binary32 payload")
        bindings[name] = tokens[0]
    return bindings


def unity_camera_member(operand, camera_values, vector2, value_types):
    if not camera_values or not (isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "MemberRef" and operand.get("scope_assembly") == "UnityEngine.CoreModule"
            and operand.get("scope_public_key_token") == ""):
        return None
    owner, sep, member = (operand.get("symbol") or "").partition("::")
    if not sep:
        return None
    sig = operand.get("signature_hex")
    if owner in CAMERA_VALUE_FIELDS:
        names = CAMERA_VALUE_FIELDS[owner]
        if member in names and sig == "060c":
            return ("component", camera_values[owner], names.index(member))
        if member == ".ctor" and sig == f"20{len(names):02x}01" + "0c" * len(names):
            return ("ctor", camera_values[owner], len(names))
    if owner == "UnityEngine.Quaternion" and member == "get_eulerAngles":
        try:
            args, result, instance = signature(operand, {}, {}, value_types)
        except ValueError:
            return None
        vec = "val:" + camera_values["UnityEngine.Vector3"]
        if instance and not args and result == vec:
            return ("euler", camera_values["UnityEngine.Quaternion"], vec)
    if owner == "UnityEngine.Quaternion" and member == "op_Multiply":
        try:
            args, result, instance = signature(operand, {}, {}, value_types)
        except ValueError:
            return None
        quat = "val:" + camera_values["UnityEngine.Quaternion"]
        vec = "val:" + camera_values["UnityEngine.Vector3"]
        if not instance and args == (quat, vec) and result == vec:
            return ("rotate", quat, vec)
    if owner == "UnityEngine.Vector2" and member == "op_Implicit":
        try:
            args, result, instance = signature(operand, {}, {}, value_types)
        except ValueError:
            return None
        two = "val:" + vector2
        three = "val:" + camera_values["UnityEngine.Vector3"]
        if not instance and ((args, result) == ((two,), three) or (args, result) == ((three,), two)):
            return ("convert", args[0], result)
    return None


UNITY_VECTOR2_MEMBERS = {
    "UnityEngine.Vector2::.ctor": "2002010c0c",
    "UnityEngine.Vector2::get_magnitude": "20000c",
    "UnityEngine.Vector2::x": "060c",
    "UnityEngine.Vector2::y": "060c",
    "UnityEngine.Mathf::Abs": "00010c0c",
    "UnityEngine.Mathf::Sqrt": "00010c0c",
}


def unity_vector2_member(operand):
    if (isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "MemberRef"
            and operand.get("scope_assembly") == "UnityEngine.CoreModule"
            and operand.get("scope_public_key_token") == ""):
        name = operand.get("symbol")
        if name in UNITY_VECTOR2_MEMBERS and operand.get("signature_hex") == UNITY_VECTOR2_MEMBERS[name]:
            return name
    return None


SETUP_COLLIDER = 0x060012cc
LAYER_ENUM = "0x020002f7"
LAYER_ENUM_FIELD_SIGNATURE = bytes.fromhex("06118bdc")


def setup_layer_sites(record):
    """Identify the exact straight-line enum-name calls in the original method."""
    require(record.get("assembly") == "Assembly-CSharp.dll" and record.get("metadata_token") == "0x060012cc"
            and record.get("declaring_type_token") == "0x02000491" and record.get("type") == "Level"
            and record.get("name") == "SetupCollider" and record.get("signature_hex") == "2001120d119254",
            "enum names are restricted to original Level.SetupCollider")
    ops = record.get("instructions") or []
    sites = {}
    for i, current in enumerate(ops):
        if current["opcode"] != "constrained.":
            continue
        require(i >= 3 and i+2 < len(ops), "incomplete Layers.ToString operation")
        const, store, address, method, lookup = ops[i-3], ops[i-2], ops[i-1], ops[i+1], ops[i+2]
        kinds = (const["opcode"], store["opcode"], address["opcode"], method["opcode"], lookup["opcode"])
        require(kinds == ("ldc.i4.s", "stloc.s", "ldloca.s", "callvirt", "call")
                and store.get("operand") == address.get("operand"), "Layers.ToString no longer borrows one assigned local")
        raw = current.get("operand")
        target = method.get("operand")
        require(isinstance(raw, dict) and raw.get("kind") == "metadata_token" and raw.get("table") == "TypeDef"
                and raw.get("rid") == (int(LAYER_ENUM, 16) & 0xffffff) and raw.get("symbol") == "Layers"
                and scoped_mscorlib_member(target, "System.Object::ToString", "20000e")
                and target.get("rid") == 0x427
                and unity_layer_member(lookup.get("operand"), "UnityEngine.LayerMask::NameToLayer", "0001080e")
                and lookup["operand"].get("rid") == 0x3e5,
                "unverified constrained Layers.ToString/NameToLayer dispatch")
        slot = address.get("operand")
        if isinstance(slot, str) and re.fullmatch(r"local\(0x[0-9a-fA-F]+\)", slot):
            slot = int(slot[6:-1], 16)
        value = const.get("operand")
        require(type(slot) is int and type(value) is int and -128 <= value <= 127 and slot not in sites,
                "invalid or repeated scoped Layers local")
        sites[slot] = (i-1, value)
    require(len(sites) == 4, "expected four original Level layer-name lookups")
    return sites


def setup_activation_site(record):
    """Verify that the one original SetActive consumes Bounds.GetEnabled(Side)."""
    require(record.get("assembly") == "Assembly-CSharp.dll" and record.get("metadata_token") == "0x060012cc"
            and record.get("declaring_type_token") == "0x02000491" and record.get("type") == "Level"
            and record.get("name") == "SetupCollider" and record.get("signature_hex") == "2001120d119254",
            "world activation is restricted to original Level.SetupCollider")
    ops = record.get("instructions") or []
    sites = [i for i, ins in enumerate(ops) if ins.get("opcode") == "callvirt"
             and unity_layer_member(ins.get("operand"), "UnityEngine.GameObject::SetActive", "20010102")
             and ins["operand"].get("rid") == 0x15d]
    require(len(sites) == 1 and sites[0] >= 5, "missing exact original CoreModule GameObject.SetActive call")
    i = sites[0]
    require([ins.get("opcode") for ins in ops[i-5:i]] == ["ldloc.s","ldarg.0","ldfld","ldarg.1","callvirt"]
            and (ops[i-5].get("operand") == 9 or str(ops[i-5].get("operand")).lower() == "local(0x0009)"),
            "original activation no longer consumes GameObject and original Bounds enabled value")
    field, getter = ops[i-3].get("operand"), ops[i-1].get("operand")
    require(isinstance(field,dict) and field.get("kind") == "metadata_token"
            and (field.get("table"),field.get("rid"),field.get("symbol"),field.get("declaring_type_token"))
            == ("Field",0x1c00,"Level::bounds","0x02000491")
            and isinstance(getter,dict) and getter.get("kind") == "metadata_token"
            and (getter.get("table"),getter.get("rid"),getter.get("symbol"))
            == ("MethodDef",0x1315,"Bounds::GetEnabled"), "unverified original activation field or bool producer")
    return i


def audit_gameobject_activation(index, methods):
    """Require the exact CoreModule opaque internal activation call, not a managed flag."""
    core = "UnityEngine.CoreModule.dll"
    owners = [c for c in index["classes"] if c.get("assembly") == core and c.get("metadata_token") == "0x0200003c"]
    method = methods.get(0x06000489,{})
    require(len(owners) == 1 and owners[0].get("full_name") == "UnityEngine.GameObject"
            and owners[0].get("base_type") == "UnityEngine.Object"
            and method.get("assembly") == core and method.get("type") == "UnityEngine.GameObject"
            and method.get("declaring_type_token") == "0x0200003c" and method.get("name") == "SetActive"
            and method.get("signature_hex") == "20010102" and method.get("is_static") is False
            and method.get("is_virtual") is False and not method.get("instructions")
            and method.get("body_status") in {"no_body","native_or_abstract"}
            and re.search(r"(?m)^miInternalCall\s+True\s*$", method.get("implementation_flags") or ""),
            "missing exact original GameObject.SetActive internal call")
    return True


def prove_setup_activation(original_path, record):
    """Bind the raw MemberRef and original call to the same referenced CoreModule."""
    site = setup_activation_site(record)
    try:
        from .cuphead_collision_layout import Metadata, rows, blob, table_name, CilMethodBody, _DnfileMethodBodyReader
    except ImportError:
        from cuphead_collision_layout import Metadata, rows, blob, table_name, CilMethodBody, _DnfileMethodBodyReader
    metadata = Metadata(original_path)
    try:
        tables = metadata.game.net.mdtables
        members, definitions = rows(tables,"MemberRef"), rows(tables,"MethodDef")
        require(len(members) >= 0x15d and len(definitions) >= 0x12cc, "missing raw original SetActive call tokens")
        member = members[0x15d-1]
        require(str(member.Name) == "SetActive" and blob(member.Signature).hex() == "20010102"
                and table_name(member.Class) == "TypeRef", "raw MemberRef 0x0a00015d is not GameObject.SetActive")
        engine, owner, scope = metadata.resolve_ref(tables,member.Class.row)
        engine_types, engine_methods = rows(engine,"TypeDef"), rows(engine,"MethodDef")
        require(scope == "UnityEngine.CoreModule" and len(engine_types) >= 0x3c and engine_types[0x3c-1] is owner
                and str(owner.TypeNamespace) == "UnityEngine" and str(owner.TypeName) == "GameObject"
                and len(engine_methods) >= 0x489, "raw SetActive refers to the wrong module or owner")
        native = engine_methods[0x489-1]
        require(any(e.row is native for e in owner.MethodList) and str(native.Name) == "SetActive"
                and blob(native.Signature).hex() == "20010102" and not native.Flags.mdStatic
                and not native.Flags.mdVirtual and native.ImplFlags.miInternalCall and int(native.Rva) == 0,
                "raw CoreModule SetActive is not the exact internal call")
        original = CilMethodBody(_DnfileMethodBodyReader(metadata.game,definitions[0x12cc-1])).instructions
        require(site < len(original) and tuple(op.opcode.name for op in original[site-5:site+1]) ==
                ("ldloc.s","ldarg.0","ldfld","ldarg.1","callvirt","callvirt")
                and getattr(original[site-5].operand,"index",None) == 9
                and getattr(original[site-3].operand,"value",None) == 0x04001c00
                and getattr(original[site-1].operand,"value",None) == 0x06001315
                and getattr(original[site].operand,"value",None) == 0x0a00015d,
                "raw SetupCollider SetActive does not consume original GetEnabled bool")
    finally:
        metadata.close()


def setup_bounds_add_site(record):
    """Bind the single original Add to the Level Bounds field and original Side argument."""
    require(record.get("assembly") == "Assembly-CSharp.dll" and record.get("metadata_token") == "0x060012cc"
            and record.get("declaring_type_token") == "0x02000491" and record.get("type") == "Level"
            and record.get("name") == "SetupCollider" and record.get("signature_hex") == "2001120d119254",
            "Bounds insertion is restricted to original Level.SetupCollider")
    ops = record.get("instructions") or []
    sites = [i for i,op in enumerate(ops) if op.get("opcode") == "callvirt"
             and bounds_member(op.get("operand")) == "Add"]
    require(len(sites) == 1 and sites[0] >= 5, "missing unique scoped Bounds dictionary Add")
    i = sites[0]
    require([op["opcode"] for op in ops[i-5:i]] == ["ldarg.0","ldfld","ldfld","ldarg.1","ldloc.s"]
            and (ops[i-1].get("operand") == 11 or str(ops[i-1].get("operand")).lower() == "local(0x000b)"),
            "Bounds Add must consume its original owner, Side argument and BoxCollider2D local")
    for op,rid,symbol,owner in ((ops[i-4],0x1c00,"Level::bounds","0x02000491"),
                                (ops[i-3],0x1c3c,"Bounds::colliders",BOUNDS_ABI["owner"])):
        operand = op.get("operand")
        require(isinstance(operand,dict) and operand.get("kind") == "metadata_token"
                and (operand.get("table"),operand.get("rid"),operand.get("symbol"),operand.get("declaring_type_token"))
                == ("Field",rid,symbol,owner), "original Bounds Add no longer reads the exact field chain")
    return i


def prove_setup_bounds_add(original_path, record):
    """Confirm closed generic and nested enum identity from the original managed installation."""
    site = setup_bounds_add_site(record)
    # Resolve mscorlib and Physics2DModule siblings by full assembly
    # identity, including the original nested Bounds.Side.
    try:
        from .cuphead_collision_layout import Metadata, rows, blob, table_name, CilMethodBody, _DnfileMethodBodyReader
    except ImportError:
        from cuphead_collision_layout import Metadata, rows, blob, table_name, CilMethodBody, _DnfileMethodBodyReader
    metadata = Metadata(original_path)
    try:
        require(metadata.prove_bounds_slots(), "original Bounds dictionary proof failed")
        tables = metadata.game.net.mdtables
        members, fields, types, definitions = (rows(tables,t) for t in ("MemberRef","Field","TypeDef","MethodDef"))
        require(len(members) >= 0x7d2 and len(fields) >= 0x1c3c and len(types) >= 0x494
                and len(definitions) >= 0x12cc, "missing raw original Bounds Add metadata tokens")
        add = members[0x7d2-1]
        require(str(add.Name) == "Add" and blob(add.Signature).hex() == "20020113001301"
                and table_name(add.Class) == "TypeSpec" and blob(add.Class.row.Signature).hex() == BOUNDS_ABI["spec"],
                "raw MemberRef 0x0a0007d2 is not the exact Bounds dictionary Add")
        owner, bounds_type = types[0x491-1], types[0x494-1]
        level_field, dict_field, method = fields[0x1c00-1], fields[0x1c3c-1], definitions[0x12cc-1]
        require(str(owner.TypeName) == "Level" and str(bounds_type.TypeName) == "Bounds"
                and str(level_field.Name) == "bounds" and blob(level_field.Signature).hex() == "06129250"
                and str(dict_field.Name) == "colliders" and blob(dict_field.Signature).hex() == "06"+BOUNDS_ABI["spec"]
                and not level_field.Flags.fdStatic and not dict_field.Flags.fdStatic
                and any(e.row is level_field for e in owner.FieldList)
                and any(e.row is dict_field for e in bounds_type.FieldList)
                and any(e.row is method for e in owner.MethodList) and str(method.Name) == "SetupCollider"
                and blob(method.Signature).hex() == "2001120d119254",
                "raw Level Bounds field or method ownership changed")
        instructions = CilMethodBody(_DnfileMethodBodyReader(metadata.game,method)).instructions
        require(site < len(instructions), "raw SetupCollider Add instruction is absent")
        ops = instructions[site-5:site+1]
        require(tuple(op.opcode.name for op in ops) == ("ldarg.0","ldfld","ldfld","ldarg.1","ldloc.s","callvirt")
                and getattr(ops[1].operand,"value",None) == 0x04001c00
                and getattr(ops[2].operand,"value",None) == 0x04001c3c
                and getattr(ops[4].operand,"index",None) == 11
                and getattr(ops[5].operand,"value",None) == 0x0a0007d2,
                "raw SetupCollider does not consume the exact Bounds field chain and Add call")
    finally:
        metadata.close()


def _layers_constant_map(tables):
    """Read the unique Int32-valued enum literals from raw CLR tables."""
    def rows(name):
        return getattr(getattr(tables, name, None), "rows", ())
    def blob(field):
        return bytes(getattr(field, "value", field) or b"")
    def table(index):
        return getattr(getattr(index, "table", None), "name", None)
    types = rows("TypeDef")
    expected_rid = int(LAYER_ENUM, 16) & 0xffffff
    require(expected_rid <= len(types), "missing original Layers TypeDef")
    typ = types[expected_rid - 1]
    require(str(typ.TypeName) == "Layers" and str(typ.TypeNamespace or "") == ""
            and [row for row in types if str(row.TypeName) == "Layers"] == [typ],
            "missing unique original Layers TypeDef")
    base = typ.Extends
    require(table(base) == "TypeRef" and str(base.row.TypeName) == "Enum"
            and str(base.row.TypeNamespace) == "System", "Layers must extend the original System.Enum")
    scope = base.row.ResolutionScope
    require(table(scope) == "AssemblyRef" and str(scope.row.Name) == "mscorlib"
            and blob(scope.row.PublicKey) == bytes.fromhex("b77a5c561934e089"), "Layers enum has wrong mscorlib scope")
    fields = [idx.row for idx in typ.FieldList if table(idx) == "Field" and idx.row is not None]
    require(len(fields) == len(typ.FieldList), "unresolved Layers FieldDef")
    storage = [field for field in fields if not field.Flags.fdStatic]
    require(len(storage) == 1 and str(storage[0].Name) == "value__" and storage[0].Flags.fdRTSpecialName
            and not storage[0].Flags.fdLiteral and blob(storage[0].Signature) == b"\x06\x08",
            "Layers enum storage is not signed int32")
    constants, names = {}, set()
    for field in (field for field in fields if field.Flags.fdStatic):
        name = str(field.Name)
        require(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) and name not in names
                and field.Flags.fdLiteral and field.Flags.fdHasDefault
                and blob(field.Signature) == LAYER_ENUM_FIELD_SIGNATURE,
                "unresolved Layers enum field identity")
        found = [row for row in rows("Constant") if table(row.Parent) == "Field" and row.Parent.row is field]
        require(len(found) == 1 and found[0].Type == 0x08 and found[0].Padding == 0
                and len(blob(found[0].Value)) == 4, "missing unique signed int32 Layers metadata constant")
        value = int.from_bytes(blob(found[0].Value), "little", signed=True)
        require(value not in constants, "aliased Layers enum constants are unsupported")
        constants[value] = name
        names.add(name)
    require(bool(constants), "missing Layers constants")
    return constants


def prove_setup_layer_names(path, record):
    """Bind decoded call sites to the same fresh user's original game assembly."""
    try:
        from .cuphead_deep_scan import dnfile, CilMethodBody, _DnfileMethodBodyReader
    except ImportError:
        from cuphead_deep_scan import dnfile, CilMethodBody, _DnfileMethodBodyReader
    require(dnfile is not None and CilMethodBody is not None, "Layers proof requires dnfile and dncil")
    sites = setup_layer_sites(record)
    with dnfile.dnPE(str(path)) as pe:
        tables = getattr(getattr(pe, "net", None), "mdtables", None)
        assemblies = getattr(getattr(tables, "Assembly", None), "rows", ())
        require(len(assemblies) == 1 and str(assemblies[0].Name) == "Assembly-CSharp",
                "expected original managed Assembly-CSharp.dll")
        methods = getattr(getattr(tables, "MethodDef", None), "rows", ())
        types = getattr(getattr(tables, "TypeDef", None), "rows", ())
        method_rid, owner_rid = SETUP_COLLIDER & 0xffffff, 0x491
        require(len(methods) >= method_rid and len(types) >= owner_rid, "missing exact original SetupCollider metadata")
        raw, owner = methods[method_rid-1], types[owner_rid-1]
        require(str(owner.TypeName) == "Level" and str(owner.TypeNamespace or "") == ""
                and sum(entry.row is raw for entry in owner.MethodList) == 1
                and str(raw.Name) == "SetupCollider" and int(raw.Rva) == record.get("rva")
                and bytes(raw.Signature.value).hex() == record["signature_hex"],
                "decoded SetupCollider disagrees with original assembly metadata")
        members = getattr(getattr(tables, "MemberRef", None), "rows", ())
        for rid, name, typ, namespace, lib, key, signature_bytes in (
                (0x427, "ToString", "Object", "System", "mscorlib", "b77a5c561934e089", "20000e"),
                (0x3e5, "NameToLayer", "LayerMask", "UnityEngine", "UnityEngine.CoreModule", "", "0001080e")):
            require(rid <= len(members), "missing raw original Layers dispatch member")
            member = members[rid - 1]
            parent = getattr(member, "Class", None)
            parent_row = getattr(parent, "row", None)
            scope = getattr(parent_row, "ResolutionScope", None)
            assembly = getattr(scope, "row", None)
            require(getattr(getattr(parent, "table", None), "name", None) == "TypeRef"
                    and getattr(getattr(scope, "table", None), "name", None) == "AssemblyRef"
                    and str(member.Name) == name and bytes(member.Signature.value).hex() == signature_bytes
                    and str(parent_row.TypeName) == typ and str(parent_row.TypeNamespace) == namespace
                    and str(assembly.Name) == lib
                    and bytes(getattr(getattr(assembly, "PublicKey", None), "value", None) or b"").hex() == key,
                    "raw original Layers dispatch member disagrees with scoped identity")
        body = CilMethodBody(_DnfileMethodBodyReader(pe, raw))
        local = body.local_var_sig_tok
        locals_rows = getattr(getattr(tables, "StandAloneSig", None), "rows", ())
        require(local is not None and local.table == 0x11 and 0 < local.rid <= len(locals_rows)
                and bytes(locals_rows[local.rid-1].Signature.value).hex() == record.get("local_signature_hex"),
                "decoded SetupCollider local signature differs from original")
        original, annotated = body.instructions, record["instructions"]
        require(len(original) == len(annotated) and all(
            int(op.offset) == item.get("offset") and op.opcode.name == item["opcode"]
            and bytes(op.get_bytes()).hex() == item.get("bytes")
            for op,item in zip(original, annotated)), "SetupCollider bytes differ from original assembly")
        constants = _layers_constant_map(tables)
    values = {value for _, value in sites.values()}
    require(values <= constants.keys(), "original SetupCollider references unresolved Layers constant")
    return {value:constants[value] for value in values}


def unity_layer_member(operand, symbol, signature):
    return (isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "MemberRef" and operand.get("symbol") == symbol
            and operand.get("signature_hex") == signature
            and operand.get("scope_assembly") == "UnityEngine.CoreModule"
            and operand.get("scope_public_key_token") == "")


def unity_add_boundary_component(operand, externals):
    if (not isinstance(operand, dict) or operand.get("kind") != "metadata_token"
        or operand.get("table") != "MethodSpec"
        or operand.get("declaring_symbol") != "UnityEngine.GameObject::AddComponent"
        or operand.get("signature_hex") != "3001001e00"
        or operand.get("scope_assembly") != "UnityEngine.CoreModule"
        or operand.get("scope_public_key_token") != ""):
        return None
    try:
        blob = bytes.fromhex(operand.get("instantiation_hex") or "")
        if not blob.startswith(b"\x0a\x01\x12"):
            return None
        token, end = class_token_at(blob, 3, allow_external=True)
        name = externals.get(token)
        if end == len(blob) and name in {"UnityEngine.BoxCollider2D", "UnityEngine.Rigidbody2D"}:
            return token, name
    except (TypeError, ValueError):
        pass
    return None


def unity_boundary_value_setter(operand, externals):
    if (not isinstance(operand, dict) or operand.get("kind") != "metadata_token"
        or operand.get("table") != "MemberRef" or operand.get("scope_assembly") != "UnityEngine.Physics2DModule"
        or operand.get("scope_public_key_token") != ""):
        return None
    name = operand.get("symbol")
    sig = operand.get("signature_hex")
    fixed = {"UnityEngine.Collider2D::set_isTrigger": ("UnityEngine.BoxCollider2D", "value", "cup_u_set_box_collider_trigger"),
             "UnityEngine.Rigidbody2D::set_gravityScale": ("UnityEngine.Rigidbody2D", "float", "cup_u_set_rigidbody_gravity_scale"),
             "UnityEngine.Rigidbody2D::set_drag": ("UnityEngine.Rigidbody2D", "float", "cup_u_set_rigidbody_drag"),
             "UnityEngine.Rigidbody2D::set_angularDrag": ("UnityEngine.Rigidbody2D", "float", "cup_u_set_rigidbody_angular_drag"),
             "UnityEngine.Rigidbody2D::set_isKinematic": ("UnityEngine.Rigidbody2D", "value", "cup_u_set_rigidbody_kinematic")}
    if isinstance(name, str) and name in fixed:
        member = fixed[name]
        return member if sig == ("20010102" if member[1] == "value" else "2001010c") else None
    if name != "UnityEngine.BoxCollider2D::set_size":
        return None
    try:
        blob = bytes.fromhex(sig or "")
        if not blob.startswith(b"\x20\x01\x01\x11"):
            return None
        target, end = class_token_at(blob, 4, allow_external=True)
        if end == len(blob) and externals.get(target) == "UnityEngine.Vector2":
            return "UnityEngine.BoxCollider2D", "val:" + target, "cup_u_set_box_collider_size"
    except (TypeError, ValueError):
        pass
    return None


def unity_transform_parent(operand, externals):
    if (not isinstance(operand, dict) or operand.get("kind") != "metadata_token"
        or operand.get("table") != "MemberRef" or operand.get("symbol") != "UnityEngine.Transform::get_parent"
        or operand.get("scope_assembly") != "UnityEngine.CoreModule" or operand.get("scope_public_key_token") != ""):
        return None
    try:
        signature = bytes.fromhex(operand.get("signature_hex") or "")
        if not signature.startswith(b"\x20\x00\x12"):
            return None
        token, end = class_token_at(signature, 3, allow_external=True)
        if end == len(signature) and externals.get(token) == "UnityEngine.Transform":
            return token
    except (TypeError, ValueError):
        pass
    return None


def unity_transform_rotation(operand, quaternion):
    if (not quaternion or not isinstance(operand, dict)
            or operand.get("kind") != "metadata_token" or operand.get("table") != "MemberRef"
            or operand.get("symbol") != "UnityEngine.Transform::get_rotation"
            or operand.get("scope_assembly") != "UnityEngine.CoreModule"
            or operand.get("scope_public_key_token") != ""):
        return False
    try:
        signature = bytes.fromhex(operand.get("signature_hex") or "")
        if not signature.startswith(b"\x20\x00\x11"):
            return False
        token, end = class_token_at(signature, 3, allow_external=True)
        return token == quaternion and end == len(signature)
    except (TypeError, ValueError):
        return False


def audit_settings_hot_path(index, assembly):
    require(assembly == "Assembly-CSharp.dll", "settings hot path is only for the original game assembly")
    owners = [c for c in index["classes"] if c.get("assembly") == assembly and c.get("full_name") == "SettingsData"]
    require(len(owners) == 1, "settings hot path requires an audited SettingsData TypeDef")
    owner = owners[0]["metadata_token"]
    require(re.fullmatch(r"0x02[0-9a-f]{6}", owner) and owner != "0x02000000", "invalid SettingsData TypeDef")
    fields = [f for f in owners[0]["field_metadata"] if f.get("name") == "_data"]
    require(len(fields) == 1 and fields[0].get("static") is True, "settings hot path requires the audited static cache")
    blob = bytes.fromhex(fields[0]["signature_hex"])
    require(blob[:2] == b"\x06\x12", "settings cache must be a class reference")
    target, end = class_token_at(blob, 2)
    require(target == owner and end == len(blob), "settings cache does not point at the exact audited SettingsData")
    field = fields[0]["metadata_token"]
    require(re.fullmatch(r"0x04[0-9a-f]{6}", field) and field != "0x04000000", "invalid SettingsData cache FieldDef")
    return owner, field


def lower_settings_hot_path(token, record, get_sig, binding):
    owner, field = binding
    args, result, instance = get_sig(token)
    require(record.get("assembly") == "Assembly-CSharp.dll" and record.get("type") == "SettingsData"
            and record.get("name") == "get_Data" and record.get("declaring_type_token") == owner
            and record.get("is_static") is True and not instance and not args and result == "ref:" + owner
            and record.get("body_status") == "decoded", "unexpected original SettingsData getter identity")
    rows = record.get("instructions") or []
    require(len(rows) >= 5 and all(type(r.get("offset")) is int for r in rows)
            and all(a["offset"] < b["offset"] for a, b in zip(rows, rows[1:])),
            "missing or unordered SettingsData instructions")

    def cache_load(ins):
        operand = ins.get("operand")
        return (ins["opcode"] == "ldsfld" and isinstance(operand, dict)
                and operand.get("kind") == "metadata_token" and operand.get("table") == "Field"
                and operand.get("symbol") == "SettingsData::_data"
                and operand.get("declaring_type_token") == owner
                and type(operand.get("rid")) is int and operand["rid"] == int(field, 16) & 0xffffff)

    require(cache_load(rows[0]) and cache_load(rows[-2]) and rows[-1]["opcode"] == "ret"
            and rows[1]["opcode"] in ("brtrue", "brtrue.s") and type(rows[1].get("operand")) is int
            and rows[1]["operand"] == rows[-2]["offset"],
            "settings warm path must be the exact non-null cache branch directly to cache return")
    handlers = record.get("exception_handlers")
    require(isinstance(handlers, list) and bool(handlers), "settings getter lacks expected cold-path handlers")
    first, last = rows[2]["offset"] - rows[0]["offset"], rows[-2]["offset"] - rows[0]["offset"]
    for h in handlers:
        require(h.get("handler_type") in ("0", 0) and
                all(type(h.get(k)) is int for k in ("try_start", "try_end", "handler_start", "handler_end"))
                and first <= h["try_start"] < h["try_end"] <= last
                and first <= h["handler_start"] < h["handler_end"] <= last,
                "settings cold-path handlers overlap the verified warm path or are unsupported")
    # Contract: the single-threaded scene bootstrap supplies the already
    # initialized original cache object. With no such object the cold CLR
    # path is NOT implemented; never manufacture defaults or write settings.
    return (declaration(token, get_sig(token)) + " {\n"
            "    unsigned char *cached = 0; u32 generation = 0;\n"
            f"    if (!cup_rt_try_read_initialized_settings(&cached, &generation) || !cached || "
            f"generation != cup_rt_generation() || cup_rt_typeof(cached) != {owner}u) __builtin_trap();\n"
            "    return cached;\n}"), set()


def unity_boxcast_single_abi(operand, proof):
    if (not proof or not isinstance(operand,dict) or operand.get("kind") != "metadata_token"
            or operand.get("table") != "MemberRef" or operand.get("symbol") != "UnityEngine.Physics2D::BoxCast"
            or operand.get("scope_assembly") != "UnityEngine.Physics2DModule" or operand.get("scope_public_key_token") != ""
            or operand.get("rid") != 0x6f8 or operand.get("signature_hex") != "0006118101112d112d0c112d0c08"
            or proof["hit"] != "0x01000040" or proof["point"] != "0x0100000b"):
        return None
    return "val:"+proof["point"], "val:"+proof["hit"]


def audit_single_boxcast_overload(physics):
    """Verify exact source wrapper and identify the still-opaque single-hit engine query."""
    owner = "0x02000002"
    def method(token,sig):
        row = physics.get(token,{})
        require(row.get("assembly")=="UnityEngine.Physics2DModule.dll" and row.get("type")=="UnityEngine.Physics2D"
                and row.get("declaring_type_token")==owner and row.get("name")=="BoxCast"
                and row.get("signature_hex")==sig and row.get("body_status")=="decoded"
                and row.get("exception_handlers")==[], "missing exact original single-hit BoxCast overload")
        return row.get("instructions") or []
    outer = method(0x06000044,"00061174110d110d0c110d0c08")
    inner = method(0x06000047,"00081174110d110d0c110d0c080c0c")
    require([op["opcode"] for op in outer] == ["nop","ldc.r4","stloc.0","ldc.r4","stloc.1","ldarg.0","ldarg.1",
                "ldarg.2","ldarg.3","ldarg.s","ldarg.s","ldloc.1","ldloc.0","call","stloc.2","br","ldloc.2","ret"]
            and outer[1].get("bytes")=="220000807f" and outer[3].get("bytes")=="22000080ff"
            and load_arg(6,outer[9].get("operand"))==4 and load_arg(6,outer[10].get("operand"))==5
            and outer[15].get("operand")==outer[16].get("offset"),
            "unverified original BoxCast unbounded legacy depth forwarding")
    def target(op,table,rid,symbol):
        o = op.get("operand")
        return (op["opcode"]=="call" and isinstance(o,dict) and o.get("kind")=="metadata_token"
                and (o.get("table"),o.get("rid"),o.get("symbol"))==(table,rid,symbol))
    require(target(outer[13],"MethodDef",0x47,"UnityEngine.Physics2D::BoxCast")
            and [op["opcode"] for op in inner]==["nop","ldarg.s","ldarg.s","ldarg.s","call","stloc.0","ldarg.0",
                "ldarg.1","ldarg.2","ldarg.3","ldarg.s","ldloc.0","ldloca.s","call","ldloc.1","stloc.2","br","ldloc.2","ret"]
            and all(load_arg(8,inner[i]["operand"])==arg for i,arg in ((1,5),(2,6),(3,7),(10,4)))
            and inner[16].get("operand")==inner[17].get("offset"),
            "unverified exact original legacy-filter single-hit BoxCast path")
    require(target(inner[4],"MethodDef",0x249,"UnityEngine.ContactFilter2D::CreateLegacyFilter")
            and target(inner[13],"MethodDef",0x54,"UnityEngine.Physics2D::Internal_BoxCast")
            and (inner[12].get("operand") == 1 or str(inner[12].get("operand")).lower()=="local(0x0001)"),
            "single-hit BoxCast must not be substituted by the multi-hit query")
    return (0x06000044,0x06000047)


def unity_boxcast_replay_abi(operand, externals, array_types):
    if (not isinstance(operand, dict) or operand.get("kind") != "metadata_token"
            or operand.get("table") != "MemberRef"
            or operand.get("symbol") != "UnityEngine.Physics2D::BoxCastNonAlloc"
            or operand.get("scope_assembly") != "UnityEngine.Physics2DModule"
            or operand.get("scope_public_key_token") != ""):
        return None
    try:
        sig = bytes.fromhex(operand.get("signature_hex") or "")
        if sig[:4] != b"\x00\x07\x08\x11":
            return None
        vec, pos = class_token_at(sig, 4, allow_external=True)
        if externals.get(vec) != "UnityEngine.Vector2" or sig[pos:pos+1] != b"\x11":
            return None
        second, pos = class_token_at(sig, pos + 1, allow_external=True)
        if second != vec or sig[pos:pos+2] != b"\x0c\x11":
            return None
        third, pos = class_token_at(sig, pos + 2, allow_external=True)
        if third != vec or sig[pos:pos+2] != b"\x1d\x11":
            return None
        hit, pos = class_token_at(sig, pos + 2, allow_external=True)
        if sig[pos:] != b"\x0c\x08":
            return None
    except (TypeError, ValueError):
        return None
    binding = array_types.get(hit)
    if (binding is None or binding.get("name") != "UnityEngine.RaycastHit2D"
            or binding.get("tag") != "0x02d00001" or binding.get("stride") != 36
            or binding.get("reference_offset") != 32):
        return None
    return "val:" + vec, "ref:" + binding["tag"]


def scoped_hit_getter(operand, proof):
    if not proof or not (isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "MemberRef" and operand.get("scope_assembly") == "UnityEngine.Physics2DModule"
            and operand.get("scope_public_key_token") == ""):
        return None
    name = operand.get("symbol")
    if name == "UnityEngine.RaycastHit2D::get_point":
        prefix, target, kind = b"\x20\x00\x11", proof["point"], "val:"
    elif name == "UnityEngine.RaycastHit2D::get_collider":
        prefix, target, kind = b"\x20\x00\x12", proof["collider"], "ref:"
    else:
        return None
    try:
        sig = bytes.fromhex(operand.get("signature_hex") or "")
        if not sig.startswith(prefix):
            return None
        actual, end = class_token_at(sig, len(prefix), allow_external=True)
        return kind + target if actual == target and end == len(sig) else None
    except (TypeError, ValueError):
        return None


def is_hit_address(kind):
    return isinstance(kind, str) and kind.startswith("hitaddr:")


def exact_hit_typeref(operand, hit):
    return (isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "TypeRef" and operand.get("symbol") == "UnityEngine.RaycastHit2D"
            and type(operand.get("rid")) is int and operand["rid"] == (int(hit, 16) & 0xffffff))


STRING_ACCESSORS = {"System.String::get_Length": "200008", "System.String::get_Chars": "20010308"}


def scoped_mscorlib_member(op, name, sig):
    return (isinstance(op, dict) and op.get("kind") == "metadata_token"
            and op.get("table") == "MemberRef" and op.get("symbol") == name
            and op.get("signature_hex") == sig and op.get("scope_assembly") == "mscorlib"
            and op.get("scope_public_key_token") == "b77a5c561934e089")


def scoped_string_accessor(operand):
    name = operand.get("symbol") if isinstance(operand, dict) else None
    return name if isinstance(name, str) and name in STRING_ACCESSORS and scoped_mscorlib_member(operand, name, STRING_ACCESSORS[name]) else None


def validate_playerdata_dialogue_receipt(proof,methods,fields,object_sizes,ref_types):
    require(isinstance(proof,dict) and proof.get("signed_string_predicate_verified") is True
            and proof.get("constructor_callable") is False and proof.get("string_call_site")==0x9258e
            and proof.get("requires_authored_resources") is True and proof.get("requires_xml_serialization") is True
            and ref_types.get(MANAGED_STRING_TAG)=="System.String" and ref_types.get("0x0200040b")=="PlayerData"
            and (object_sizes or {}).get("0x0200040b")==104
            and (fields or {}).get("0x040017e2")==dict(owner="PlayerData",owner_token="0x0200040b",
                symbol="PlayerData::dialoguerState",signature_hex="060e",offset=68,object_size=104),
            "invalid original PlayerData dialogue layout")
    for token,label,key,sig,is_static in ((0x06000e82,".ctor","ctor_digest","200001",False),
                                          (0x06000edc,".cctor","cctor_digest","000001",True)):
        rec=methods.get(token,{})
        require(proof.get(key)==coin_body_digest(rec)
                and tuple(rec.get(k) for k in ("assembly","type","declaring_type_token","name","signature_hex",
                                              "is_static","body_status","exception_handlers"))==
                ("Assembly-CSharp.dll","PlayerData","0x0200040b",label,sig,is_static,"decoded",[]),
                "invalid original PlayerData dialogue method receipt")


def lower_method(token, record, get_sig, methods, fields, enum32, ref_types, method_owners,
                 local_signatures, factories, object_sizes, arena_ref_writes, base_prefixes, test_types,
                 unity_registry, lookup_types, store_types, value_types, closed_lists, externals, array_types, fixed_time, vector2_math, camera_values, core_quat, boxcast_replay, hit_access, managed_ascii_casing, core_rect, bounds_positions, bounds_slots_setup, nullable_float, setup_layer_names, transform_helpers, transform_parent_property, level_bounds_insert, level_world_activation, raycast_geometry, single_boxcast_proof, raycast_world_position_proof, raycast_owner_math_proof, raycast_platform_proof, player_input_awake_proof, raycast_color_proof, raycast_debug_proof, platform_addchild_dispatch, player_find_proof, ground_action_proof, transform_contains_proof, deferred_destroy_proof, transform_growth_proof, map_progress_proof, coin_progress_binding, level_progress_binding, dialogue_progress_proof):
    require(record.get("body_status") == "decoded", "method body was not decoded")
    require(record.get("exception_handlers") == [], "exception handlers or unknown exception metadata")
    markers, result, instance = get_sig(token)
    nargs, returns = len(markers), result != 1
    if token in (0x0600428d,0x0600428e) and player_find_proof and "stats_invincibility" in player_find_proof:
        from tools.cuphead_builder.cuphead_stats_level_events_proof import verify_invincibility_accessor
        try:
            verify_invincibility_accessor(token,record)
        except (ValueError,KeyError,TypeError):
            raise Unsupported("original invincibility accessor changed") from None
        decl=declaration(token,(markers,result,instance))
        if token==0x0600428e:
            return (decl+" { if (!cup_stats_set_global_invincibility(arg0)) __builtin_trap(); }"),set()
        return (decl+" { u32 bits; if (!cup_stats_get_global_invincibility(&bits)) __builtin_trap(); return bits; }"),set()
    if token==0x06004228 and player_find_proof and "camera_levelinit" in player_find_proof:
        try:
            try:
                from .cuphead_player_camera_levelinit_proof import verify_record
            except ImportError:
                from cuphead_player_camera_levelinit_proof import verify_record
            verify_record(record)
        except (ValueError,KeyError,TypeError):
            raise Unsupported("original PlayerCameraController.LevelInit CIL fingerprint changed") from None
        field=fields.get("0x040048a5",{})
        size=object_sizes.get("0x02000ac3")
        off=field.get("offset")
        require(unity_registry and (markers,result,instance)==((),1,True)
                and get_sig(0x06000956)==((),"ref:0x01000003",True)
                and reachable_base("0x02000ac3","0x0200035c",base_prefixes)
                and ref_types.get("0x02000ac3")=="PlayerCameraController"
                and externals.get("0x01000003")=="UnityEngine.Transform"
                and (field.get("owner_token"),field.get("symbol"),field.get("signature_hex"),field.get("object_size"))
                  ==("0x02000ac3","PlayerCameraController::rect","061180fd",size)
                and type(size) is int and type(off) is int and 0<=off<=size-16 and off%4==0,
                "original camera Rect and inherited Transform ABI required")
        # Expand the exact four proved Unity Rect setter bodies as their
        # respective 32-bit field stores. Keep the original order and both
        # managed getter calls (including its cache initialization effects).
        lines=[declaration(token,(markers,result,instance))+" {",
               f"    u32 bytes; if (!cup_rt_read_payload_size(self, 0x02000ac3u, &bytes) || bytes!={size}u) __builtin_trap();",
               f"    volatile unsigned char *rect=self+{off}u; u32 world[3];",
               "    for (u32 j=0;j<16u;j++) rect[j]=0u;"]
        for slot,word in ((0,"cup_u32(cup_f32(world[0])-cup_f32(0x42c80000u))"),
                          (8,"0x43480000u"),
                          (4,"cup_u32(cup_f32(world[1])-cup_f32(0x43160000u))"),
                          (12,"0x43960000u")):
            if slot in (0,4):
                lines.append("    if (!cup_u_read_transform_world_position(cup_aot_06000956(self), 0x02fffffeu, world)) __builtin_trap();")
            lines.append(f"    {{ u32 val={word}; for (u32 j=0;j<4u;j++) rect[{slot}u+j]=(unsigned char)(val>>(j*8u)); }}")
        return "\n".join([*lines,"}"]),{0x06000956}
    items = record.get("instructions") or []
    require(bool(items), "missing method body")
    if player_find_proof and "dialoguer_initialize" in player_find_proof and token==0x060045f7:
        scope=player_find_proof["dialoguer_initialize"]
        require(tuple(record.get(k) for k in ("assembly","declaring_type_token","type","name","signature_hex",
                                              "is_static","is_virtual"))==
                ("Assembly-CSharp.dll","0x02000b57","Dialoguer","Initialize","000001",True,False)
                and (record.get("local_signature_hex") or "")==""
                and all(isinstance(i.get("bytes"),str) and re.fullmatch(r"(?:[0-9a-f]{2})+",i["bytes"]) for i in items)
                and sha256(bytes.fromhex("".join(i["bytes"] for i in items))).hexdigest()==scope["body_sha256"],
                "original scoped Dialoguer.Initialize body changed")
        return (declaration(token,get_sig(token))+" { if (!cup_dialoguer_initialize_bound()) __builtin_trap(); }"),set()
    pause_children=player_find_proof.get("pause_children") if player_find_proof else None
    if pause_children and token in (0x06003aed,0x06003ae7):
        cctor=token==0x06003aed
        allow=(".cctor","000001") if cctor else ("AddChild","00010112a720")
        require(tuple(record.get(k) for k in ("assembly","declaring_type_token","type","is_static","is_virtual",
                                              "name","signature_hex"))==
                ("Assembly-CSharp.dll","0x020009ca","PauseManager",True,False,*allow)
                and not (record.get("local_signature_hex") or "")
                and all(isinstance(i.get("bytes"),str) and re.fullmatch(r"(?:[0-9a-f]{2})+",i["bytes"]) for i in items)
                and sha256(bytes.fromhex("".join(i["bytes"] for i in items))).hexdigest()==
                pause_children["body_sha"][0 if cctor else 1],
                "original PauseManager closed children method changed")
        if cctor:
            return (declaration(token,get_sig(token))+
                    " { if (!cup_u_pause_children_ensure()) __builtin_trap(); }"),set()
        lookup_types.add("0x020009c8")
        return (declaration(token,get_sig(token))+" { cup_aot_06003aed(); "
                "if (!cup_u_pause_children_append(arg0,cup_match_020009c8)) __builtin_trap(); }"),{0x06003aed}
    pause_slot=bool(player_find_proof and "pause_state" in player_find_proof and token in PAUSE_STATE_READERS)
    if pause_slot:
        require(record.get("assembly")=="Assembly-CSharp.dll" and
                tuple(record.get(k) for k in ("declaring_type_token","type","name"))==PAUSE_STATE_READERS[token]
                and all(isinstance(i.get("bytes"),str) and re.fullmatch(r"(?:[0-9a-f]{2})+",i["bytes"]) for i in items)
                and sha256(bytes.fromhex("".join(i["bytes"] for i in items))).hexdigest()==PAUSE_STATE_BODY_SHA[token],
                "original PauseManager.state scoped body changed")
    death_field=player_find_proof.get("player_death_field") if player_find_proof else None
    if death_field and (token in PLAYER_DEATH_ACCESSORS or token==0x060042e3):
        digest=(PLAYER_DEATH_ACCESSORS[token][2] if token in PLAYER_DEATH_ACCESSORS else
                "1acc02cb051f697936babeda945971b191a4c494b7e8abb01a505bbb9ae71c76")
        require(all(isinstance(i.get("bytes"),str) and re.fullmatch(r"(?:[0-9a-f]{2})+",i["bytes"]) for i in items)
                and sha256(bytes.fromhex("".join(i["bytes"] for i in items))).hexdigest()==digest,
                "original scoped player death event accessor changed")
    revive_field=player_find_proof.get("player_revive_field") if player_find_proof else None
    if revive_field and (token in PLAYER_REVIVE_ACCESSORS or token in PLAYER_REVIVE_DISPATCH):
        scope=PLAYER_REVIVE_ACCESSORS.get(token) or PLAYER_REVIVE_DISPATCH[token]
        sig="20010112a74c" if token in PLAYER_REVIVE_ACCESSORS else "200001"
        require(tuple(record.get(k) for k in ("assembly","declaring_type_token","type","name","signature_hex","is_static","is_virtual"))==
                ("Assembly-CSharp.dll","0x02000a09","PlayerDeathEffect",scope[0],sig,False,False)
                and all(isinstance(i.get("bytes"),str) and re.fullmatch(r"(?:[0-9a-f]{2})+",i["bytes"]) for i in items)
                and sha256(bytes.fromhex("".join(i["bytes"] for i in items))).hexdigest()==scope[-1],
                "original scoped PlayerDeathEffect event body changed")
        if token in PLAYER_REVIVE_ACCESSORS:
            _,verb,slot,_=scope
            return (declaration(token,get_sig(token))+" { "
                    f"if (!cup_player_revive_field_{verb}(self,0x{slot:08x}u,arg0)) __builtin_trap(); }}"), set()
    revive_dispatch=PLAYER_REVIVE_DISPATCH.get(token) if revive_field else None
    if death_field and token in PLAYER_DEATH_ACCESSORS:
        name,op,_=PLAYER_DEATH_ACCESSORS[token]
        require(tuple(record.get(k) for k in ("assembly","declaring_type_token","type","name","signature_hex","is_static","is_virtual"))==
                ("Assembly-CSharp.dll","0x02000ad3","PlayerStatsManager",name,"20010112ab68",False,False),
                "original scoped player death event accessor identity changed")
        return (declaration(token,get_sig(token))+" { "
                f"if (!cup_player_death_field_{op}(self,arg0)) __builtin_trap(); }}"), set()

    stats_action_sites={}
    if player_find_proof and "stats_level_events" in player_find_proof and token in PLAYER_STATS_ACTION_SITES:
        from tools.cuphead_builder.cuphead_stats_level_events_proof import verify_event_caller
        try:
            verify_event_caller(token,record)
        except (ValueError,KeyError,TypeError,StopIteration):
            raise Unsupported("original stats event caller changed") from None
        for site,callback,accessor,is_add in PLAYER_STATS_ACTION_SITES[token]:
            for delta,stage in ((0,0),(6,1),(11,2)):
                stats_action_sites[site+delta]=(stage,callback,accessor,is_add)

    stats_loss=player_find_proof and "veggies_stats_loss" in player_find_proof and token==0x060012f3
    if stats_loss:
        from tools.cuphead_builder.cuphead_stats_level_events_proof import verify_level_action_dispatch
        try:
            require(verify_level_action_dispatch(token,record)==(0x4da9f,0x4daaa,0x4daaf),
                    "original Root Pack loss dispatch shifted")
        except (ValueError,KeyError,TypeError):
            raise Unsupported("original Root Pack loss dispatch changed") from None

    history_reads=history_ops=()
    history_new=history_store=None
    if (player_find_proof and "stats_chalice_history" in player_find_proof and
            token in (0x06004280,0x06001290,0x0600425b,0x060042c8)):
        from tools.cuphead_builder import cuphead_chalice_history_proof as history
        try:
            history.verify_scoped_caller(token,record)
        except (ValueError,KeyError,TypeError,StopIteration):
            raise Unsupported("original Chalice history caller changed") from None
        if token==history.CCTOR:
            history_new,history_store=history.NEW,history.STORE
        else:
            history_reads=history.ALL_USES[token]
            history_ops=history.ARRAY_ACCESS[token]

    dice_palace_reads={}
    dice_palace_cctor=False
    if player_find_proof and "dice_palace_statics" in player_find_proof and token in (0x060042c8,0x06001d5f):
        from tools.cuphead_builder.cuphead_dice_palace_static_proof import level_init_reads, verify_cctor
        try:
            if token==0x06001d5f:
                verify_cctor(record)
                dice_palace_cctor=True
            else:
                dice_palace_reads=level_init_reads(record)
        except (ValueError,KeyError,TypeError):
            raise Unsupported("original Dice Palace static method changed") from None

    triggers=player_find_proof.get("triggers_statics") if player_find_proof else None
    triggers_cctor=False
    triggers_reads={}
    if triggers is not None and token in (0x06003a6d,0x060042c8,0x060042e6):
        from tools.cuphead_builder import cuphead_triggers_static_proof as trigger_proof
        try:
            triggers_reads=trigger_proof.verify_scoped_method(token,record)
            triggers_cctor=token==trigger_proof.CCTOR
        except (ValueError,KeyError,TypeError):
            raise Unsupported("original Triggers static method changed") from None

    dlc=player_find_proof.get("dlc_statics") if player_find_proof else None
    dlc_writes=dlc_reads={}
    if dlc is not None and token in (0x06003a6c,0x060042c8,0x060042e6):
        from tools.cuphead_builder import cuphead_dlc_statics_proof as dlc_proof
        try:
            if token==dlc_proof.CCTOR:
                dlc_writes=dlc_proof.verify_cctor(record)
            else:
                dlc_reads=dlc_proof.verify_read(token,record)
        except (ValueError,KeyError,TypeError):
            raise Unsupported("original DLC string class method changed") from None

    boot_statics={}
    if player_find_proof and "boot_statics" in player_find_proof and token in (0x06000d90,0x06000d91,0x06000d92,0x06000d98):
        from tools.cuphead_builder.cuphead_boot_statics_proof import scoped_sites
        try:
            boot_statics=scoped_sites(token,record)
        except (ValueError,KeyError,TypeError):
            raise Unsupported("original Cuphead bootstrap static method changed") from None

    first_start_factory=bool(player_find_proof and "first_start_factory" in player_find_proof
                             and token==0x06000d9d)
    first_awake=bool(player_find_proof and "first_awake" in player_find_proof and token==0x06000d9b)
    if first_awake:
        from tools.cuphead_builder.cuphead_first_awake_proof import verify_awake
        try:
            verify_awake(record)
        except (ValueError,KeyError,TypeError):
            raise Unsupported("unverified first original Awake body") from None

    boot_resource=bool(player_find_proof and "boot_resource" in player_find_proof and token==0x06000d92)
    boot_activate_go={}
    boot_activate_set=()
    if boot_resource:
        from tools.cuphead_builder.cuphead_startup_prefab_source import verify_init_calls, ACTIVATIONS
        try:
            verify_init_calls(record)
            boot_activate_go={off:tag for off,(tag,_) in ACTIVATIONS.items()}
            boot_activate_set=tuple(site for _,site in ACTIVATIONS.values())
        except (ValueError,KeyError,TypeError):
            raise Unsupported("unverified original Cuphead.Init prefab call") from None

    persistent_awake={}
    if player_find_proof and "persistent_awake" in player_find_proof and token in (0x06000d96,0x0600443c):
        from tools.cuphead_builder.cuphead_persistent_awake_proof import verify_caller
        try:
            persistent_awake=verify_caller(token,record)
        except (ValueError,KeyError,TypeError):
            raise Unsupported("unverified original persistent Awake call site") from None

    death_factory=player_find_proof.get("player_death_factory") if player_find_proof and token==0x06003cab else None
    if death_factory:
        require(tuple(record.get(k) for k in ("assembly","declaring_type_token","type","name","signature_hex","is_static","is_virtual"))==
                ("Assembly-CSharp.dll","0x02000a09","PlayerDeathEffect","Create","200612a82411ab2012ab24112d0811ab4002",False,False)
                and all(isinstance(i.get("bytes"),str) and re.fullmatch(r"(?:[0-9a-f]{2})+",i["bytes"]) for i in items)
                and sha256(bytes.fromhex("".join(i["bytes"] for i in items))).hexdigest()==
                "1ba6c28201735aef0181e42a12c93c9d84776545af2b50f4a0a92684c8163409",
                "original scoped death effect factory changed")
    sprite_choice=player_find_proof.get("player_sprite_links") if player_find_proof and token==0x06003d0b else None
    if sprite_choice:
        require(tuple(record.get(k) for k in ("assembly","declaring_type_token","type","name","signature_hex","is_static","is_virtual"))==
                ("Assembly-CSharp.dll","0x02000a11","LevelPlayerAnimationController","SetSprites","20010102",False,False)
                and all(isinstance(i.get("bytes"),str) and re.fullmatch(r"(?:[0-9a-f]{2})+",i["bytes"]) for i in items)
                and sha256(bytes.fromhex("".join(i["bytes"] for i in items))).hexdigest()==
                "8f4c4695ccbfcec4b94a92ada506884e0dcfa275c26b2de640505311b46fb67c",
                "original scoped player SetSprites body changed")
    plane_activation=player_find_proof.get("plane_player_activation") if player_find_proof and token==0x060040b8 else None
    plane_activation_sites={}
    if plane_activation:
        require(tuple(record.get(k) for k in ("assembly","declaring_type_token","type","name","signature_hex","is_static","is_virtual","local_signature_hex"))==
                ("Assembly-CSharp.dll","0x02000a91","PlanePlayerAnimationController","LevelInit","200001",False,False,"070111ab20")
                and all(isinstance(ins.get("bytes"),str) and re.fullmatch(r"(?:[0-9a-f]{2})+",ins["bytes"]) for ins in items)
                and sha256(bytes.fromhex("".join(ins["bytes"] for ins in items))).hexdigest()==
                "903cf82611e6c6d6d6323e29bbeb30194f25f95f57256663c9f9886563d7414b",
                "original scoped plane LevelInit body changed")
        for ins in items:
            if ins["opcode"] in ("br","brfalse","beq"):
                b=bytes.fromhex(ins["bytes"])
                require(len(b)==5 and ins.get("operand")==ins["offset"]+5+int.from_bytes(b[1:],"little",signed=True),
                        "original scoped plane LevelInit branch changed")
        for getter,setter,field,value in plane_activation["sites"]:
            plane_activation_sites[getter]=(True,field,value)
            plane_activation_sites[setter]=(False,field,value)
    plane_dead=bool(player_find_proof and token==PLANE_STARTDEAD and
                    "plane_player_startdead" in player_find_proof)
    startdead_delta=PLANE_STARTDEAD_DELTA if plane_dead else 0
    startdead=player_find_proof.get("player_startdead") if player_find_proof and (token==0x06003d66 or plane_dead) else None
    startdead_position=player_find_proof.get("player_startdead_position") if startdead else None
    arcade_death=player_find_proof.get("arcade_player_death") if player_find_proof and token==0x06003b90 else None
    level_death=player_find_proof.get("level_player_death") if player_find_proof and token==0x06003d64 else None
    ground_center=player_find_proof.get("ground_center_offset") if player_find_proof and token==0x06003d5d else None
    ground_cache=(player_find_proof or {}).get("ground_center_components",{}).get("slots",{}).get(token)

    if ground_center:
        require(tuple(record.get(k) for k in ("assembly","declaring_type_token","type","name",
                    "signature_hex","is_static","is_virtual","local_signature_hex"))==
                ("Assembly-CSharp.dll","0x02000a1d","LevelPlayerController","get_center","20001121",
                 False,True,"0702112d112d") and
                all(isinstance(i.get("bytes"),str) and re.fullmatch(r"(?:[0-9a-f]{2})+",i["bytes"]) for i in items) and
                sha256(bytes.fromhex("".join(i["bytes"] for i in items))).hexdigest()==
                "2b2708199961afaa2ec3beb0310d143ce2db74d2105d9f492ba66400a003027d",
                "original ground get_center body changed")
        center_ops={i["offset"]:i for i in items}
        require(center_ops[0x21ce0c].get("operand")==0x21ce17 and
                center_ops[0x21ce2e].get("operand") in ("local(0x0000)",0) and
                center_ops[0x21ce41].get("operand") in ("local(0x0001)",1) and
                center_ops[0x21ce54].get("operand")==0.0,
                "original ground get_center branch or borrow changed")

    plane_player_death=player_find_proof.get("plane_player_death") if player_find_proof and token==0x06004105 else None
    simple_death=arcade_death or plane_player_death
    revive=player_find_proof.get("player_revive_slots") if startdead or simple_death or level_death else None
    scoped_death=simple_death or level_death
    revive_delta=scoped_death["revive_delta"] if scoped_death else startdead_delta
    if level_death:
        require(tuple(record.get(k) for k in ("assembly","declaring_type_token","type","name","signature_hex",
                                              "is_static","is_virtual","local_signature_hex"))==
                ("Assembly-CSharp.dll","0x02000a1d","LevelPlayerController","OnDeath","20010111ab20",
                 False,True,"070411211121112112a824")
                and all(isinstance(i.get("bytes"),str) and re.fullmatch(r"(?:[0-9a-f]{2})+",i["bytes"]) for i in items)
                and sha256(bytes.fromhex("".join(i["bytes"] for i in items))).hexdigest()==
                "f9a447cef068b192244bfd372a7ef3ff7a6759af2e17ef9b901132c07e645355",
                "original scoped LevelPlayerController.OnDeath body changed")
        ins_at={i["offset"]:i for i in items}
        for off,op,dest in ((0x21d0cb,"brfalse",0x21d106),(0x21d15d,"bne.un",0x21d167)):
            require(ins_at[off].get("opcode")==op and ins_at[off].get("operand")==dest,
                    "original ground OnDeath branch changed")
        for off,op,arg in ((0x21d0d0,"ldloca.s","local(0x0000)"),(0x21d0df,"ldloca.s","local(0x0001)"),
                           (0x21d0f2,"ldloca.s","local(0x0002)"),(0x21d0fa,"ldc.r4",2.0)):
            require((ins_at[off].get("opcode"),ins_at[off].get("operand"))==(op,arg),
                    "original ground OnDeath vector borrow inputs changed")
    if plane_player_death:
        require(tuple(record.get(k) for k in ("assembly","declaring_type_token","type","name","signature_hex",
                                              "is_static","is_virtual","local_signature_hex"))==
                ("Assembly-CSharp.dll","0x02000a99","PlanePlayerController","OnDeath","20010111ab20",
                 False,True,"070112a824")
                and all(isinstance(i.get("bytes"),str) and re.fullmatch(r"(?:[0-9a-f]{2})+",i["bytes"]) for i in items)
                and sha256(bytes.fromhex("".join(i["bytes"] for i in items))).hexdigest()==
                "a57cdee9c5b9f330c245e64605b2dabe592b93fa077f4f56b790974e67b7cd2f",
                "original scoped PlanePlayerController.OnDeath body changed")
        sites={ins["offset"]:ins for ins in items}
        field=sites.get(0x233a19,{})
        slot=field.get("operand")
        require((field.get("opcode"),field.get("bytes"))==("ldfld","7ba4470004")
                and isinstance(slot,dict) and tuple(slot.get(k) for k in
                    ("kind","table","rid","symbol","declaring_type_token"))==
                ("metadata_token","Field",0x47a4,"PlanePlayerController::deathEffect","0x02000a99")
                and all((sites.get(at,{}).get("opcode"),sites.get(at,{}).get("bytes"))==("ldc.i4.1","17")
                        for at in (0x233a45,0x233a46)),
                "original normal Plane OnDeath prefab field or factory flags changed")
        for at,op,name,rid in ((0x233a13,"call","AbstractPlayerController::OnDeath",0x3b35),
                               (0x233a2b,"call","AbstractMonoBehaviour::get_transform",0x956),
                               (0x233a47,"callvirt","PlayerDeathEffect::Create",0x3cab)):
            ins=sites.get(at,{})
            raw=ins.get("operand")
            require(ins.get("opcode")==op and isinstance(raw,dict)
                    and tuple(raw.get(k) for k in ("kind","table","rid","symbol"))==
                    ("metadata_token","MethodDef",rid,name),"original normal Plane OnDeath managed call changed")
    if arcade_death:
        require(tuple(record.get(k) for k in ("assembly","declaring_type_token","type","name","signature_hex",
                                              "is_static","is_virtual","local_signature_hex"))==
                ("Assembly-CSharp.dll","0x020009dd","ArcadePlayerController","OnDeath","20010111ab20",
                 False,True,"070112a824")
                and all(isinstance(i.get("bytes"),str) and re.fullmatch(r"(?:[0-9a-f]{2})+",i["bytes"]) for i in items)
                and sha256(bytes.fromhex("".join(i["bytes"] for i in items))).hexdigest()==
                "cf2c3d81a2cf80feaa32fb88110ae4e3cc650c48e442d1c686b33a09be93a10e",
                "original scoped ArcadePlayerController.OnDeath body changed")
        sites={ins["offset"]:ins for ins in items}
        field=sites.get(0x213999,{})
        slot=field.get("operand")
        require((field.get("opcode"),field.get("bytes"))==("ldfld","7b17430004")
                and isinstance(slot,dict) and tuple(slot.get(k) for k in
                    ("kind","table","rid","symbol","declaring_type_token"))==
                ("metadata_token","Field",0x4317,"ArcadePlayerController::deathEffect","0x020009dd")
                and all((sites.get(at,{}).get("opcode"),sites.get(at,{}).get("bytes"))==(f"ldc.i4.{n}",f"{0x16+n:02x}")
                        for at,n in ((0x2139c5,0),(0x2139c6,1))),
                "original Arcade OnDeath prefab field or factory flags changed")
        for at,op,name,rid in (
            (0x213993,"call","AbstractPlayerController::OnDeath",0x3b35),
            (0x2139ab,"call","AbstractMonoBehaviour::get_transform",0x956),
            (0x2139c7,"callvirt","PlayerDeathEffect::Create",0x3cab),
        ):
            ins=sites.get(at,{})
            operand=ins.get("operand")
            require(ins.get("opcode")==op and isinstance(operand,dict)
                    and tuple(operand.get(k) for k in ("kind","table","rid","symbol"))==
                    ("metadata_token","MethodDef",rid,name),
                    "original Arcade OnDeath exact managed call changed")

    revive_position=PLAYER_REVIVE_POSITION.get(token) if player_find_proof and "player_revive_position" in player_find_proof else None
    if revive_position:
        require(tuple(record.get(k) for k in ("assembly","declaring_type_token","type","name","signature_hex","is_static","is_virtual"))==
                ("Assembly-CSharp.dll","0x020009d2","AbstractPlayerController",PLAYER_REVIVE_NAMES[token],"2001011121",False,True)
                and all(isinstance(i.get("bytes"),str) and re.fullmatch(r"(?:[0-9a-f]{2})+",i["bytes"]) for i in items)
                and sha256(bytes.fromhex("".join(i["bytes"] for i in items))).hexdigest()==revive_position[1],
                "original scoped revive root-position body changed")

    if startdead:
        dead_type,dead_name,dead_digest=(
            ("0x02000a99","PlanePlayerController","b94f671e7f43bf39c92687869db805e6cfef3f73e638497836177ea04099c81d")
            if plane_dead else
            ("0x02000a1d","LevelPlayerController","e095a1d0befa95f347312c0b5dcaba89c9ecf3c5a4abc5ed41ed843e1a5e9828"))
        require(tuple(record.get(k) for k in ("assembly","declaring_type_token","type","name","signature_hex","is_static","is_virtual"))==
                ("Assembly-CSharp.dll",dead_type,dead_name,"StartDead","200001",False,False)
                and all(isinstance(i.get("bytes"),str) and re.fullmatch(r"(?:[0-9a-f]{2})+",i["bytes"]) for i in items)
                and sha256(bytes.fromhex("".join(i["bytes"] for i in items))).hexdigest()==dead_digest,
                "original scoped player StartDead body changed")
        if plane_dead:
            sites={ins["offset"]:ins for ins in items}
            field=sites.get(0x233af4,{})
            slot=field.get("operand")
            require((field.get("opcode"),field.get("bytes"))==("ldfld","7ba4470004")
                    and isinstance(slot,dict) and tuple(slot.get(k) for k in
                        ("kind","table","rid","symbol","declaring_type_token"))==
                    ("metadata_token","Field",0x47a4,"PlanePlayerController::deathEffect","0x02000a99")
                    and all((sites.get(at,{}).get("opcode"),sites.get(at,{}).get("bytes"))==("ldc.i4.1","17")
                            for at in (0x233b16,0x233b17)),
                    "original Plane StartDead prefab field or factory flags changed")
    setup_active = setup_activation_site(record) if level_world_activation and token == SETUP_COLLIDER else None
    setup_add = setup_bounds_add_site(record) if level_bounds_insert and token == SETUP_COLLIDER else None
    layers_sites = setup_layer_sites(record) if setup_layer_names and token == SETUP_COLLIDER else {}
    playerid_names=(player_find_proof.get("playerid_names") if player_find_proof and token==0x06003b31 else None)
    player_death=(player_find_proof.get("player_death_slot") if player_find_proof and token==0x06003b31 else None)

    player_manager_store=(player_find_proof.get("player_manager_store") if player_find_proof and
        token in PLAYER_MANAGER_DICT_READS and record.get("declaring_type_token")=="0x02000acb" and record.get("type")=="PlayerManager"
        and record.get("assembly")=="Assembly-CSharp.dll" and record.get("is_static") is True else None)


    layers_at = {offset: (slot, value) for slot, (offset, value) in layers_sites.items()}
    offsets = [i["offset"] for i in items]
    require(all(type(x) is int and x >= 0 for x in offsets)
            and all(a < b for a, b in zip(offsets, offsets[1:])), "invalid instruction offsets")
    positions = {offset: i for i, offset in enumerate(offsets)}
    player_find_array=(player_find_proof is not None and token==0x060012c4
                       and record.get("assembly")=="Assembly-CSharp.dll"
                       and declaring_type(token,record,method_owners)=="0x02000491"
                       and record.get("type")=="Level" and record.get("name")=="CreatePlayers"
                       and record.get("signature_hex")=="200001")
    weapon_levelinit=player_find_proof.get("player_weapon_levelinit") if player_find_proof and token==WEAPON_LEVELINIT else None
    if weapon_levelinit:
        require(tuple(record.get(k) for k in ("assembly","declaring_type_token","type","name","signature_hex","is_static","is_virtual"))==
                ("Assembly-CSharp.dll","0x02000a39","LevelPlayerWeaponManager","LevelInit","20010111ab20",False,False)
                and all(isinstance(i.get("bytes"),str) and re.fullmatch(r"(?:[0-9a-f]{2})+",i["bytes"]) for i in items)
                and sha256(bytes.fromhex("".join(i["bytes"] for i in items))).hexdigest()==
                "c1826b4f882b3962cfc23051b494f6474dad8a46d1ec82e1d3ef0d6b21956f10",
                "original scoped WeaponManager LevelInit changed")
    weapon_prefabs=player_find_proof.get("weapon_prefabs_enum") if player_find_proof and token==0x06003e93 else None
    weapon_dictionary=player_find_proof.get("weapon_prefabs_dictionary") if player_find_proof and token in WEAPON_PREFABS_METHODS else None
    if weapon_prefabs or weapon_dictionary:
        name,sig,pin=WEAPON_PREFABS_METHODS[token]
        require(tuple(record.get(k) for k in ("assembly","declaring_type_token","type","name","signature_hex","is_static","is_virtual"))==
                ("Assembly-CSharp.dll","0x02000a40","WeaponPrefabs",name,sig,False,False)
                and all(isinstance(i.get("bytes"),str) and re.fullmatch(r"(?:[0-9a-f]{2})+",i["bytes"]) for i in items)
                and sha256(bytes.fromhex("".join(i["bytes"] for i in items))).hexdigest()==pin,
                "original scoped WeaponPrefabs body changed")
    playerdata_lists=player_find_proof is not None and "playerdata_lists" in player_find_proof
    inventory_ctor=(player_find_proof is not None and "inventory" in player_find_proof and token==INVENTORY_CTOR)
    map_ctor=(map_progress_proof is not None and token==MAP_PROGRESS_CTOR)
    locals_ = locals_signature(token, record, enum32, local_signatures, ref_types, value_types, player_find_array,
                               playerdata_list_locals=playerdata_lists and token==0x06000e89,
                               weapon_levelinit=bool(weapon_levelinit),weapon_prefabs=bool(weapon_prefabs))
    player_arrays=player_find_proof.get("arrays",{}) if player_find_array else {}
    chalice=player_find_proof.get("chalice_accessors",{}) if player_find_proof else {}
    chalice_field=chalice.get("field") if token in (chalice.get("getter"),chalice.get("setter")) else None
    edges, reads, writes = {}, {}, {}
    switch_labels = set()
    states = {0: ()}
    pending = deque([0])
    code = {}
    max_height = 0
    float_slots = set()
    ref_slots = set()
    value_slots = set()
    own_token = declaring_type(token, record, method_owners)
    scoped_raycast_owner_math = (raycast_owner_math_proof and record.get("assembly")=="Assembly-CSharp.dll"
        and (token,own_token,record.get("type"),record.get("name"),record.get("signature_hex")) in
        {(0x06003dae,"0x02000a1f","LevelPlayerMotor","HandleRaycasts","200001"),
         (0x06003daf,"0x02000a1f","LevelPlayerMotor","RaycastObstacle","20040c12a8b81181010c11a880")})
    platform_null = None
    if raycast_platform_proof and (token,own_token,record.get("assembly"),record.get("type"),
                                  record.get("name"),record.get("signature_hex")) == (
            0x06003dae,"0x02000a1f","Assembly-CSharp.dll","LevelPlayerMotor","HandleRaycasts","200001"):
        platform_null = raycast_platform_null_branch(items,positions,locals_,raycast_platform_proof)
    dependencies = set()
    string_kind = "ref:" + MANAGED_STRING_TAG
    ascii_helper = (managed_ascii_casing and record.get("assembly") == "Assembly-CSharp.dll"
                    and record.get("type") == "StringExtensions" and record.get("name") == "ToLowerIfNecessary"
                    and record.get("signature_hex") == "00010e0e" and record.get("is_static") is True)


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

        def is_borrow(kind):
            return isinstance(kind, str) and kind.startswith("addr:")

        def borrow_parts(kind):
            _, place, index, owner = kind.split(":")
            return place, int(index), owner

        def stack(depth, kind="value"):
            if kind == "null":
                return "0"
            if kind == "self":
                return "self"
            if is_value(kind):
                return f"v_{kind[6:]}_{height-depth}"
            if is_borrow(kind):
                place, index, _ = borrow_parts(kind)
                slot = f"local_{index}" if place == "local" else f"arg{index}"
                return f"((unsigned char *)&{slot})"
            prefix = "p" if is_ref(kind) or is_hit_address(kind) else "f" if kind == "float" else "s"
            return f"{prefix}_{height - depth}"

        def predicate():
            require(height >= 2, "evaluation stack underflow")
            left, right = types[-2:]
            def object_reference(kind):
                return kind in {"null", "self"} or is_ref(kind)
            if object_reference(left) and object_reference(right):
                require(op in {"ceq", "beq", "bne.un"}, "unsupported ordered reference comparison")
                return (left, right), compare(op, stack(2, left), stack(1, right))
            require(left == right, "evaluation stack type mismatch")
            require(right in {"value", "float"},
                    "unsupported operand types for comparison")
            return (right, right), (compare_float if right == "float" else compare)(op, stack(2, right), stack(1, right))

        def target():
            require(type(operand) is int and operand in positions, "invalid branch target")
            return positions[operand]

        try:
            typed_top = types[-1] if height and isinstance(types[-1], str) else ""
            if typed_top.startswith("stats-action-method:") or typed_top==PLAYER_STATS_ACTION:
                event_site=stats_action_sites.get(ins["offset"])
                require((event_site and event_site[0]==(2 if typed_top==PLAYER_STATS_ACTION else 1))
                        or (stats_loss and types==(PLAYER_STATS_ACTION,) and ins["offset"] in (0x4daa4,0x4daaf)),
                        "original stats Action escaped its immediate event binding")
            if typed_top.startswith("player-revive-method:"):
                slot=int(typed_top.split(":",1)[1],16)
                require(revive and ins["offset"]-revive_delta==PLAYER_REVIVE_SITES[slot][1]
                        and types==("ref:0x02000a09","self",typed_top),
                        "original revive method receipt escaped the immediate delegate constructor")
            if "player-death-method" in types:
                require(ins["offset"]==0x2121da and types==("ref:0x02000ad3","self","player-death-method"),
                        "original player death method receipt escaped its immediate delegate construction")
            if "playerid-address" in types or "playerid-constrained" in types:
                require((types==("self","playerid-address") and ins["offset"]==0x21218e)
                        or (types==("self","playerid-constrained") and ins["offset"]==0x212194),
                        "original PlayerId borrow escaped its immediate constrained ToString sequence")
            if any(isinstance(k, str) and k.startswith("layer-") for k in types):
                require((typed_top.startswith("layer-borrow:") and op == "constrained.")
                        or (typed_top.startswith("layer-call:") and op == "callvirt"),
                        "original Layers borrow escaped constrained enum-name dispatch")
            if "collider-projection" in types:
                require(types[-1] == "collider-projection" and op == "ldfld",
                        "Raycast field address may only feed its immediate Vector2 component read")
            if "bounded_nullref" in types:
                require(ascii_helper and op == "throw" and types == ("bounded_nullref",),
                        "unhandled null string exception cannot escape this bounded helper")
            if any(is_hit_address(kind) for kind in types):
                require(is_hit_address(types[-1]) and op == "ldobj",
                        "audited hit address may only be consumed by immediate ldobj")
            bounds = (bounds_positions and own_token == BOUNDS_ABI["owner"] and token == 0x06001312
                      and record.get("assembly") == "Assembly-CSharp.dll" and record.get("type") == "Bounds"
                      and record.get("name") == "SetColliderPositions")
            bounds_ctor = bounds_slots_setup and token in BOUNDS_CTORS
            bounds_api = bounds_member(operand) if bounds or bounds_ctor else None
            nullable_api = nullable_f32_member(operand) if nullable_float else None
            transform_helper = bool(transform_helpers and token in TRANSFORM_HELPERS
                                    and record.get("name") == TRANSFORM_HELPERS[token])
            ordinary_position = nullable_float and token == 0x06000a18 and record.get("name") == "SetPosition"
            position_helper = ((ordinary_position or transform_helper)
                               and record.get("assembly") == "Assembly-CSharp.dll"
                               and record.get("type") == "TransformExtensions")
            if position_helper:
                require(unity_registry and externals.get(BOUNDS_ABI["transform"]) == "UnityEngine.Transform"
                        and ref_types.get(BOUNDS_ABI["transform"]) == "UnityEngine.Transform"
                        and externals.get(BOUNDS_ABI["vec3"]) == "UnityEngine.Vector3"
                        and value_types.get(BOUNDS_ABI["vec3"]) == 12,
                        "original TransformExtensions require registered Transform and audited Vector3")
            pos_api = nullable_world_position_member(operand) if position_helper else None
            if not transform_helper and pos_api not in {"get_position", "set_position", "field_0", "field_1", "field_2"}:
                pos_api = None
            if (raycast_world_position_proof and record.get("assembly")=="Assembly-CSharp.dll"
                    and (token,own_token,record.get("type"),record.get("name")) in
                    {(0x06003dae,"0x02000a1f","LevelPlayerMotor","HandleRaycasts"),
                     (0x06003d4c,"0x02000a19","LevelPlayerColliderManager","get_DefaultCenter")}
                    and nullable_world_position_member(operand)=="get_position"):
                pos_api = "get_position"
            member = unity_vector2_member(operand) if vector2_math else None
            camera = unity_camera_member(operand, camera_values, vector2_math, value_types)
            if (revive_dispatch and revive_dispatch[0]!="ReviveOutOfFrame" and
                    ins["offset"]==revive_dispatch[4]-5 and player_find_proof.get("player_startdead_position")):
                pos_api=nullable_world_position_member(operand)
                require(op=="callvirt" and pos_api=="get_position" and ins.get("bytes")=="6f7001000a",
                        "original revive event world position call changed")
            if ground_center:
                site=ins["offset"]
                if site==0x21ce1d:
                    pos_api=nullable_world_position_member(operand)
                    require((op,ins["bytes"],pos_api)==("callvirt","6f7001000a","get_position")
                            and operand.get("rid")==0x170,"original ground center Transform position changed")
                elif site in (0x21ce30,0x21ce43):
                    axis=site==0x21ce43
                    require(op=="ldfld" and member=="UnityEngine.Vector2::"+("y" if axis else "x")
                            and operand.get("rid")== (0x22c if axis else 0x1fa),
                            "original ground center offset component changed")
                elif site==0x21ce49:
                    require(op=="call" and isinstance(operand,dict) and
                            (operand.get("table"),operand.get("rid"),operand.get("symbol"))==
                            ("MethodDef",0x3d58,"LevelPlayerController::get_motor"),
                            "original ground center motor getter changed")
                elif site==0x21ce4e:
                    require(op=="callvirt" and isinstance(operand,dict) and
                            (operand.get("table"),operand.get("rid"),operand.get("symbol"))==
                            ("MethodDef",0x3d8c,"LevelPlayerMotor::get_GravityReversalMultiplier")
                            and get_sig(0x06003d8c)==((),0x0c,True),
                            "original ground center gravity getter changed")
                elif site==0x21ce59:
                    require(op=="newobj" and camera==("ctor","0x01000008",3) and operand.get("rid")==0x1fb,
                            "original ground center Vector3 constructor changed")
            if level_death:
                site=ins["offset"]
                if site in level_death["world"]:
                    pos_api=nullable_world_position_member(operand)
                    require((op,ins["bytes"],pos_api)==("callvirt","6f7001000a","get_position"),
                            "original ground OnDeath world position changed")
                elif site in (*level_death["y_read"],level_death["y_store"]):
                    pos_api=nullable_world_position_member(operand)
                    reading=site in level_death["y_read"]
                    require((op,ins["bytes"],pos_api)==(("ldfld" if reading else "stfld"),
                            ("7b" if reading else "7d")+"a701000a","field_1")
                            and camera==("component","0x01000008",1),
                            "original ground OnDeath Vector3.y read/write changed")
                elif site==level_death["project"]:
                    require(op=="call" and ins["bytes"]=="28fd01000a" and
                            camera==("convert","val:0x01000008","val:0x0100000b") and operand.get("rid")==0x1fd,
                            "original ground OnDeath Vector2 projection changed")
            if simple_death and ins["offset"]==simple_death["world_site"]:
                pos_api=nullable_world_position_member(operand)
                require((op,ins.get("bytes"),pos_api)==("callvirt","6f7001000a","get_position"),
                        "original Arcade/Plane OnDeath world position changed")
            if simple_death and ins["offset"]==simple_death["project_site"]:
                require(op=="call" and ins.get("bytes")=="28fd01000a" and
                        camera==("convert","val:0x01000008","val:0x0100000b") and operand.get("rid")==0x1fd,
                        "original Arcade/Plane OnDeath Vector2 projection changed")
            if startdead_position:
                site=ins["offset"]-startdead_delta
                if site in (0x21d216,0x21d22a):
                    pos_api=nullable_world_position_member(operand)
                    require((op,ins.get("bytes"),pos_api)=={
                        0x21d216:("callvirt","6f7001000a","get_position"),
                        0x21d22a:("stfld","7da701000a","field_1"),
                    }[site],"original StartDead position operand changed")
                elif site==0x21d21f:
                    require(op=="ldfld" and ins.get("bytes")=="7ba701000a" and
                            nullable_world_position_member(operand)=="field_1" and
                            camera==("component","0x01000008",1),"original StartDead y operand changed")
                elif site==0x21d242:
                    require(op=="call" and ins.get("bytes")=="28fd01000a" and
                            camera==("convert","val:0x01000008","val:0x0100000b") and
                            operand.get("rid")==0x1fd,"original StartDead Vector2 projection changed")
            borrows = [kind for kind in types if is_borrow(kind)]
            if borrows:
                place, _, owner = borrow_parts(borrows[0])
                direct_read = is_borrow(types[-1]) and op in ("ldfld", "call")
                # Permit only a straight-line evaluation above a single
                # local Vector2 borrow, for the audited in-place ctor.
                building_vector = (place == "local" and owner == vector2_math
                    and (op in ("call", "callvirt", "ldc.r4")
                         or bool(re.fullmatch(r"ldarg(?:\.[0-3])?|ldc\.i4(?:\.s|\.m1|\.[0-8])?", op))))
                component_store = op == "stfld" and member in {"UnityEngine.Vector2::x", "UnityEngine.Vector2::y"}
                # The raw CoreModule multiply has a live destination
                # Vector3 address while it reads input component addresses.
                # This never lets managed addresses enter an ABI or branch.
                core_store = (core_quat and place == "local" and owner == core_quat["vec"]
                    and record.get("init_locals") is True
                    and ((len(borrows) == 1
                          and (op in {"ldarga", "ldarga.s", "ldc.r4", "add", "sub", "mul", "stfld"}
                               or bool(re.fullmatch(r"ldloc(?:\.[0-3s])?", op))))
                         or (len(borrows) == 2 and is_borrow(types[-1]) and op == "ldfld"
                             and borrow_parts(borrows[1])[0] == "arg")))
                core_euler = core_quat.get("euler_native")
                native_args = (core_euler and place == "arg" and owner == core_quat["quat"]
                    and ((len(borrows) == 1 and op in ("ldloca", "ldloca.s"))
                         or (len(borrows) == 2 and op == "call"
                             and borrow_parts(borrows[1])[0] == "local"
                             and borrow_parts(borrows[1])[2] == core_quat["vec"])))
                euler_normalize = (core_euler and place == "arg" and owner == core_quat["vec"]
                    and record.get("name") == "Internal_MakePositive"
                    and ((len(borrows) == 1 and op in {"dup", "ldc.r4", "add", "sub", "stfld"})
                         or (len(borrows) == 2 and borrows[0] == borrows[1] and op == "ldfld")))
                rect_borrow = (bounds and place == "local" and owner == BOUNDS_ABI["rect"]
                    and len(borrows) == 1 and
                    (op in {"initobj", "ldarg.0", "ldfld", "neg", "conv.r4"}
                     or (op == "call" and bounds_api in BOUNDS_RECT_METHODS)))
                nullable_borrow = (nullable_float and owner == NULLABLE_F32_TAG and len(borrows) == 1
                    and ((op == "initobj" and place == "local")
                         or (op == "call" and nullable_api in {"get_HasValue", "get_Value"})))
                if owner == NULLABLE_F32_TAG:
                    require(nullable_borrow, "Nullable<Single> address may not escape its scoped operation")
                position_borrow = (position_helper and place == "local" and owner == BOUNDS_ABI["vec3"]
                    and ((len(borrows) == 1 and (op in {"ldarga", "ldarga.s"}
                           or (op == "stfld" and pos_api in {"field_0", "field_1", "field_2"})))
                         or (len(borrows) == 2 and op == "call" and nullable_api == "get_Value"
                             and borrow_parts(borrows[1])[0] == "arg"
                             and borrow_parts(borrows[1])[2] == NULLABLE_F32_TAG)))
                if owner == BOUNDS_ABI["rect"] and bounds:
                    require(rect_borrow, "Rect address may not escape the original Bounds operations")
                startdead_borrow=(startdead_position and place=="local" and owner=="0x01000008"
                    and all(borrow_parts(k)==("local",0,"0x01000008") for k in borrows)
                    and ((ins["offset"]-startdead_delta in (0x21d21e,0x21d224,0x21d229,0x21d22a) and len(borrows)==1)
                         or (ins["offset"]-startdead_delta==0x21d21f and len(borrows)==2)))
                # Exact straight-line reflected position flow. Only the
                # three named local handles may be live below call operands;
                # no ABI call, branch, alias store or return receives a borrow.
                ground_borrow=False
                if level_death and 0x21d0d2<=ins["offset"]<=0x21d101:
                    expected={0x21d0d3:(0,0),0x21d0e1:(0,1),0x21d0f4:(0,2)}.get(ins["offset"],(0,))
                    ground_borrow=tuple(borrow_parts(b) for b in borrows)==tuple(("local",k,"0x01000008") for k in expected)
                require(ground_borrow or startdead_borrow or nullable_borrow or position_borrow or rect_borrow or direct_read or building_vector or component_store or core_store or native_args or euler_normalize,
                        "value address may only be consumed by an immediate field read or audited getter/Vector2 operation")
            if playerid_names and ins["offset"] in (0x21218c,0x21218e,0x212194):
                site=ins["offset"]
                require(enum32.get("0x02000ac8")=="08" and ref_types.get(MANAGED_STRING_TAG)=="System.String",
                        "original PlayerId requires signed storage and a checked String ABI")
                if site==0x21218c:
                    require(op=="ldarga.s" and ins.get("bytes")=="0f01" and
                            load_arg(nargs+int(instance),operand)==1 and types==("self",),
                            "original PlayerId requires its exact argument address")
                    adds,pushed=1,("playerid-address",)
                elif site==0x21218e:
                    require(op=="constrained." and ins.get("bytes")=="fe16c80a0002" and
                            types==("self","playerid-address") and isinstance(operand,dict) and
                            tuple(operand.get(k) for k in ("kind","table","rid","symbol"))==
                            ("metadata_token","TypeDef",0xac8,"PlayerId"),
                            "original PlayerId constrained prefix changed")
                    drops,adds,required,pushed=1,1,("playerid-address",),("playerid-constrained",)
                else:
                    require(op=="callvirt" and ins.get("bytes")=="6f2704000a" and
                            types==("self","playerid-constrained") and
                            scoped_mscorlib_member(operand,"System.Object::ToString","20000e") and
                            operand.get("rid")==0x427 and (i+1)<len(items)
                            and items[i+1].get("offset")==0x212199
                            and unity_layer_member(items[i+1].get("operand"),"UnityEngine.Object::set_name","2001010e"),
                            "original PlayerId ToString consumer changed")
                    drops,adds,required,pushed=1,1,("playerid-constrained",),(string_kind,)
                    dest=stack(1,string_kind)
                    cases=[]
                    for value,name in playerid_names["names"]:
                        units=", ".join(f"0x{ord(c):04x}u" for c in name)
                        cases.append(f"case 0x{value&0xffffffff:08x}u: {{ static const unsigned short id[]={{ {units} }}; "
                                     f"{dest}=cup_rt_intern_string(id,{len(name)}u); break; }}")
                    statement=(f"switch (arg0) {{ {' '.join(cases)} default: __builtin_trap(); }} "
                               f"if (!{dest}) __builtin_trap();")
            elif stats_loss and ins["offset"] in (0x4da99,0x4da9f,0x4daaa,0x4daaf):
                site=ins["offset"]
                if site==0x4da99:
                    require(types==("self",) and op=="callvirt" and ins.get("bytes")=="6f02130006" and
                            isinstance(operand,dict) and
                            (operand.get("table"),operand.get("rid"),operand.get("symbol"))==
                            ("MethodDef",0x1302,"Level::OnLose"),"original Root Pack loss virtual site changed")
                    drops,required=1,("self",)
                    dependencies.add(0x06001302)
                    statement=("if (!cup_level_stats_payload_accept(cup_root_pack_level_stats_payload,"
                               "cup_rt_generation(),self)) { __builtin_trap(); } cup_aot_06001302(self);")
                elif site in (0x4da9f,0x4daaa):
                    require(types==("self",),"original Root Pack loss event receiver changed")
                    drops,adds,required,pushed=1,1,("self",),(PLAYER_STATS_ACTION,)
                    statement=("if (!cup_level_stats_payload_read(cup_root_pack_level_stats_payload,"
                               f"cup_rt_generation(),self,0x060042ceu,&{stack(1,PLAYER_STATS_ACTION)})) "
                               "__builtin_trap();")
                else:
                    require(types==(PLAYER_STATS_ACTION,),"original Root Pack loss closure escaped")
                    drops,required=1,(PLAYER_STATS_ACTION,)
                    dependencies.add(0x060042ce)
                    statement=(f"if (!cup_level_stats_snapshot_invoke({stack(1,PLAYER_STATS_ACTION)},"
                               "0x060042ceu,cup_aot_visit_stats_loss,0)) __builtin_trap();")
            elif event_site:=stats_action_sites.get(ins["offset"]):
                stage,callback,accessor,is_add=event_site
                # No unrestricted function pointers or delegate objects escape
                # this exact closure/add-remove sequence.
                level="ref:0x02000491"
                brand=f"stats-action-method:{callback:08x}"
                if stage==0:
                    require(types==(level,"self") and op=="ldftn" and
                            ins.get("bytes")=="fe06"+callback.to_bytes(4,"little").hex(),
                            "original stats Action target changed")
                    adds,pushed=1,(brand,)
                elif stage==1:
                    require(types==(level,"self",brand) and op=="newobj" and
                            ins.get("bytes")=="735101000a","original stats Action constructor changed")
                    drops,adds,required,pushed=2,1,("self",brand),(PLAYER_STATS_ACTION,)
                    action=stack(2,PLAYER_STATS_ACTION)
                    statement=(f"{action}=cup_delegate_bind_level_stats_action(self,0x{callback:08x}u); "
                               f"if (!{action}) __builtin_trap();")
                else:
                    require(types==(level,PLAYER_STATS_ACTION) and op=="callvirt" and
                            ins.get("bytes")=="6f"+accessor.to_bytes(4,"little").hex(),
                            "original stats event accessor changed")
                    drops,required=2,(level,PLAYER_STATS_ACTION)
                    statement=("if (!cup_level_stats_payload_update_action(cup_root_pack_level_stats_payload,"
                               f"cup_rt_generation(),{stack(2,level)},0x{callback:08x}u,"
                               f"{stack(1,PLAYER_STATS_ACTION)},{is_add})) __builtin_trap();")
            elif playerid_names and ins["offset"]==0x212199 and "player_object_name" in player_find_proof:
                require(op=="call" and ins.get("bytes")=="282b04000a" and types==("self",string_kind)
                        and unity_layer_member(operand,"UnityEngine.Object::set_name","2001010e")
                        and operand.get("rid")==0x42b,
                        "original controller Object.set_name operand changed")
                drops,required=2,("self",string_kind)
                statement=(f"if (!cup_u_set_player_controller_object_name(self,{stack(1,string_kind)})) "
                           "__builtin_trap();")
            elif (player_find_proof and "player_mugman_flag" in player_find_proof and
                  ((token,ins["offset"])==PLAYER_MUGMAN_WRITE or ins["offset"] in PLAYER_MUGMAN_READS.get(token,()))):
                write=(token,ins["offset"])==PLAYER_MUGMAN_WRITE
                require(record.get("assembly")=="Assembly-CSharp.dll" and record.get("is_static") is False
                        and tuple(record.get(k) for k in ("declaring_type_token","type","name","signature_hex"))==
                        PLAYER_MUGMAN_CALLERS[token] and (op,ins.get("bytes"))==
                        (("stsfld","80ca480004") if write else ("ldsfld","7eca480004"))
                        and isinstance(operand,dict)
                        and tuple(operand.get(k) for k in ("kind","table","rid","symbol","declaring_type_token"))==
                        ("metadata_token","Field",0x48ca,"PlayerManager::player1IsMugman","0x02000acb"),
                        "original PlayerManager.player1IsMugman field site changed")
                if write:
                    require(i>=1 and items[i-1].get("offset")==0x20e6dc
                            and items[i-1].get("opcode")=="callvirt" and items[i-1].get("bytes")=="6f1a3a0006",
                            "original character choice setter no longer follows the slot getter")
                    drops,required=1,("value",)
                    statement=f"if (!cup_u_write_player1_is_mugman({stack(1)})) __builtin_trap();"
                else:
                    adds,pushed=1,("value",)
                    statement=f"if (!cup_u_read_player1_is_mugman(&{stack(0)})) __builtin_trap();"
            elif player_manager_store and (ins["offset"] in PLAYER_MANAGER_DICT_READS.get(token,())
                                          or (token,ins["offset"])==(0x06004255,0x23aacb)):
                site=ins["offset"]
                publish=site==0x23aacb
                kind="ref:"+PLAYER_MANAGER_DICT_TAG
                require((op,ins.get("bytes"))==(("stsfld","80cd480004") if publish else ("ldsfld","7ecd480004"))
                        and isinstance(operand,dict) and
                        tuple(operand.get(k) for k in ("kind","table","rid","symbol","declaring_type_token"))==
                        ("metadata_token","Field",0x48cd,"PlayerManager::players","0x02000acb"),
                        "original PlayerManager.players field operand changed")
                if publish:
                    require(types[-1:]==(kind,),"PlayerManager publication requires its checked dictionary")
                    drops,required=1,(kind,)
                    statement=f"if (!cup_u_publish_player_manager_players({stack(1,kind)})) __builtin_trap();"
                else:
                    adds,pushed=1,(kind,)
                    statement=f"if (!cup_u_read_player_manager_players(&{stack(0,kind)})) __builtin_trap();"
            elif player_manager_store and (spec:=PLAYER_MANAGER_DICT_CALLS.get((token,ins["offset"]))):
                player_manager_dictionary_member(ins,operand,spec)
                kind,actor="ref:"+PLAYER_MANAGER_DICT_TAG,"ref:0x020009d2"
                action=spec[-1]
                if action=="new":
                    adds,pushed=1,(kind,)
                    dest=stack(0,kind)
                    statement=f"{dest}=cup_u_new_player_manager_players(); if (!{dest}) __builtin_trap();"
                elif action=="get":
                    require(types[-2:]==(kind,"value"),"PlayerManager dictionary Get stack changed")
                    drops,adds,required,pushed=2,1,(kind,"value"),(actor,)
                    statement=(f"if (!cup_u_player_manager_players_get({stack(2,kind)},{stack(1)},"
                               f"&{stack(2,actor)})) __builtin_trap();")
                else:
                    require(len(types)>=3 and types[-3:-1]==(kind,"value") and
                            (types[-1]=="null" or action=="set" and types[-1]==actor),
                            "PlayerManager dictionary mutation stack changed")
                    drops,required=3,types[-3:]
                    statement=(f"if (!cup_u_player_manager_players_{action}({stack(3,kind)},{stack(2)},"
                               f"{stack(1,types[-1])})) __builtin_trap();")
            elif death_factory and ins["offset"]==0x1c8b05:
                kind="ref:0x02000a09"
                require((op,ins.get("bytes"),types)==("call","289302002b",("self",)) and
                        isinstance(operand,dict) and tuple(operand.get(k) for k in ("kind","table","rid"))==
                        ("metadata_token","MethodSpec",0x293),"original death effect typed clone call changed")
                drops,adds,required,pushed=1,1,("self",),(kind,)
                statement=(f"if (!cup_u_instantiate_death_effect(self,&{stack(1,kind)})) "
                           "__builtin_trap();")
            elif death_factory and ins["offset"] in (0x1c8b0d,0x1c8b1c,0x1c8b21):
                kind="ref:0x02000a09"
                string="ref:"+MANAGED_STRING_TAG
                require(ref_types.get(MANAGED_STRING_TAG)=="System.String" and op=="callvirt",
                        "original death effect name requires checked managed strings")
                if ins["offset"]==0x1c8b0d:
                    require(types==(kind,kind) and ins.get("bytes")=="6f6001000a" and
                            unity_layer_member(operand,"UnityEngine.Object::get_name","20000e") and
                            operand.get("rid")==0x160,"original death effect Object.name read changed")
                    drops,adds,required,pushed=1,1,(kind,),(string,)
                    statement=(f"if (!cup_u_read_death_effect_name({stack(1,kind)},&{stack(1,string)})) "
                               "__builtin_trap();")
                elif ins["offset"]==0x1c8b1c:
                    require(types==(kind,string,string,string) and ins.get("bytes")=="6f2a04000a" and
                            scoped_mscorlib_member(operand,"System.String::Replace","20020e0e0e") and
                            operand.get("rid")==0x42a,"original death effect ordinal replacement changed")
                    drops,adds,required,pushed=3,1,(string,string,string),(string,)
                    statement=(f"if (!cup_u_replace_death_effect_clone_suffix({stack(3,string)},{stack(2,string)},"
                               f"{stack(1,string)},&{stack(3,string)})) __builtin_trap();")
                else:
                    require(types==(kind,string) and ins.get("bytes")=="6f2b04000a" and
                            unity_layer_member(operand,"UnityEngine.Object::set_name","2001010e") and
                            operand.get("rid")==0x42b,"original death effect Object.name write changed")
                    drops,required=2,(kind,string)
                    statement=(f"if (!cup_u_set_death_effect_name({stack(2,kind)},{stack(1,string)})) "
                               "__builtin_trap();")
            elif sprite_choice and ins["offset"] in (0x21b0df,0x21b0ee,0x21b0fa,0x21b10c,0x21b122,0x21b133,0x21b138):
                site=ins["offset"]
                game_obj,renderer,material=("ref:0x01000012","ref:0x01000010","ref:0x01000013")
                if site in (0x21b0df,0x21b0ee,0x21b0fa):
                    require((op,ins.get("bytes"),types)==("callvirt","6f5d01000a",(game_obj,"value"))
                            and unity_layer_member(operand,"UnityEngine.GameObject::SetActive","20010102")
                            and operand.get("rid")==0x15d,"original SetSprites activation changed")
                    drops,required=2,(game_obj,"value")
                    statement=(f"if (!cup_u_set_gameobject_active_scoped({stack(2,game_obj)},{stack(1)})) "
                               "__builtin_trap();")
                elif site in (0x21b10c,0x21b122):
                    require(op=="callvirt" and ins.get("bytes")=="6f1b00002b" and types==("self",game_obj)
                            and isinstance(operand,dict) and tuple(operand.get(k) for k in ("kind","table","rid"))==
                            ("metadata_token","MethodSpec",0x1b),"original SetSprites SpriteRenderer lookup changed")
                    drops,adds,required,pushed=1,1,(game_obj,),(renderer,)
                    statement=(f"if (!cup_u_sprite_sites_get_component({stack(1,game_obj)},&{stack(1,renderer)})) "
                               "__builtin_trap();")
                elif site==0x21b133:
                    require((op,ins.get("bytes"),types)==("callvirt","6ff402000a",("self",renderer))
                            and unity_layer_member(operand,"UnityEngine.Renderer::get_material","2000124d")
                            and operand.get("rid")==0x2f4,"original SetSprites material instancing call changed")
                    drops,adds,required,pushed=1,1,(renderer,),(material,)
                    statement=(f"if (!cup_u_sprite_sites_get_material({stack(1,renderer)},&{stack(1,material)})) "
                               "__builtin_trap();")
                else:
                    require((op,ins.get("bytes"),types)==("stfld","7d5b440004",("self",material))
                            and isinstance(operand,dict) and operand.get("rid")==0x445b,
                            "original SetSprites material field store changed")
                    target,width,marker=field_layout("LevelPlayerAnimationController",own_token,operand,fields,
                        enum32,ref_types,False,value_types,closed_lists,externals,array_types)
                    require(arena_ref_writes and width==4 and marker==material,
                            "original SetSprites instance field ABI changed")
                    drops,required=2,("self",material)
                    statement=(f"if (!cup_rt_store_ref(self+{target}u,{stack(1,material)},0x02fffff2u)) "
                               "__builtin_trap();")
            elif plane_activation and ins["offset"] in plane_activation_sites:
                read,field,active=plane_activation_sites[ins["offset"]]
                transform,owner="ref:0x01000003","ref:0x01000012"
                if read:
                    prior=items[i-1]
                    require((op,ins.get("bytes"),types)==("callvirt","6f5c01000a",(transform,))
                            and i>0 and prior.get("opcode")=="ldfld"
                            and prior.get("bytes")=="7b"+field.to_bytes(4,"little").hex()
                            and isinstance(prior.get("operand"),dict) and prior["operand"].get("rid")==field&0xffffff
                            and unity_layer_member(operand,"UnityEngine.Component::get_gameObject","20001249")
                            and operand.get("rid")==0x15c,"original plane sprite owner changed")
                    drops,adds,required,pushed=1,1,(transform,),(owner,)
                    source,dest=stack(1,transform),stack(1,owner)
                    statement=(f"if (!cup_u_is_registered_component({source},0x02fffffeu) || "
                               f"cup_u_read_component_gameobject({source},&{dest})!=1 || !{dest}) __builtin_trap();")
                else:
                    require((op,ins.get("bytes"),types)==("callvirt","6f5d01000a",(owner,"value"))
                            and i>=2 and items[i-2].get("offset")==ins["offset"]-6
                            and items[i-1].get("opcode")==f"ldc.i4.{active}"
                            and items[i-1].get("offset")==ins["offset"]-1
                            and unity_layer_member(operand,"UnityEngine.GameObject::SetActive","20010102")
                            and operand.get("rid")==0x15d,"original plane sprite activation changed")
                    drops,required=2,(owner,"value")
                    statement=(f"if (!cup_u_set_gameobject_active_scoped({stack(2,owner)},{stack(1)})) "
                               "__builtin_trap();")
            elif pause_slot and (ins["offset"] in PAUSE_STATE_READS.get(token,()) or
                                  ins["offset"]==PAUSE_STATE_WRITES.get(token,(-1,0))[0]):
                write=ins["offset"]==PAUSE_STATE_WRITES.get(token,(-1,0))[0]
                require(isinstance(operand,dict) and
                        tuple(operand.get(k) for k in ("kind","table","rid","symbol","declaring_type_token"))==
                        ("metadata_token","Field",0x42a4,"PauseManager::state","0x020009ca") and
                        (op,ins.get("bytes"))==(("stsfld","80a4420004") if write else ("ldsfld","7ea4420004")),
                        "original PauseManager.state operand changed")
                if write:
                    word=PAUSE_STATE_WRITES[token][1]
                    require(types[-1:]==("value",) and i>0 and items[i-1].get("opcode")==f"ldc.i4.{word}"
                            and items[i-1].get("bytes")==f"{0x16+word:02x}",
                            "original PauseManager.state writer changed")
                    drops,required=1,("value",)
                    statement=(f"if (!cup_u_pause_state_write(0x{ins['offset']:x}u,{stack(1)})) "
                               "__builtin_trap();")
                else:
                    if token in (0x06003d64,0x06004105):
                        require(i+4<len(items) and
                                (items[i+1].get("opcode"),items[i+1].get("bytes"))==("ldc.i4.1","17") and
                                items[i+2].get("opcode")=="bne.un" and items[i+2].get("operand")==items[i+4]["offset"] and
                                (items[i+3].get("opcode"),items[i+3].get("bytes"))==("call","28ea3a0006") and
                                isinstance(items[i+3].get("operand"),dict) and
                                tuple(items[i+3]["operand"].get(k) for k in ("kind","table","rid","symbol"))==
                                ("metadata_token","MethodDef",0x3aea,"PauseManager::Unpause"),
                                "original player death no longer calls exact Unpause on Paused")
                    adds,pushed=1,("value",)
                    statement=f"if (!cup_u_pause_state_read(&{stack(0)})) __builtin_trap();"
                if pause_children:
                    dependencies.add(0x06003aed)
                    statement="cup_aot_06003aed(); "+statement
            elif startdead and ins["offset"]-startdead_delta in startdead["sites"]:
                game_object="ref:0x01000012"
                if ins["offset"]-startdead_delta==0x21d205:
                    require((op,ins.get("bytes"),types)==("call","285c01000a",("self",))
                            and unity_layer_member(operand,"UnityEngine.Component::get_gameObject","20001249")
                            and operand.get("rid")==0x15c,
                            "original player StartDead owner operand changed")
                    drops,adds,required,pushed=1,1,("self",),(game_object,)
                    statement=(f"if (cup_u_read_component_gameobject(self,&{stack(1,game_object)})!=1"
                               f" || !{stack(1,game_object)}) __builtin_trap();")
                else:
                    require((op,ins.get("bytes"),types)==("callvirt","6f5d01000a",(game_object,"value"))
                            and unity_layer_member(operand,"UnityEngine.GameObject::SetActive","20010102")
                            and operand.get("rid")==0x15d and i>0
                            and items[i-1].get("offset")==0x21d20a+startdead_delta and items[i-1].get("bytes")=="16",
                            "original player StartDead activation operand changed")
                    drops,required=2,(game_object,"value")
                    statement=(f"if (!cup_u_set_gameobject_active_scoped({stack(2,game_object)},{stack(1)})) "
                               "__builtin_trap();")
            elif death_field and token==0x060042e3 and ins["offset"] in (*PLAYER_DEATH_READS,0x23d663):
                require((record.get("assembly"),own_token,record.get("type"),record.get("name"),record.get("signature_hex"))==
                        ("Assembly-CSharp.dll","0x02000ad3","PlayerStatsManager","OnStatsDeath","200001")
                        and isinstance(operand,dict) and operand.get("kind")=="metadata_token",
                        "original OnStatsDeath identity changed")
                kind="ref:0x02000ada"
                if ins["offset"] in PLAYER_DEATH_READS:
                    require((op,ins.get("bytes"),operand.get("table"),operand.get("rid"),operand.get("symbol"),
                             operand.get("declaring_type_token"),types)==
                            ("ldfld","7b19490004","Field",0x4919,"PlayerStatsManager::OnPlayerDeathEvent",
                             "0x02000ad3",("self",)),"original OnStatsDeath field read changed")
                    drops,adds,required,pushed=1,1,("self",),(kind,)
                    statement=f"if (!cup_player_death_field_read(self,&{stack(1,kind)})) __builtin_trap();"
                else:
                    require((op,ins.get("bytes"),operand.get("table"),operand.get("rid"),operand.get("symbol"),types)==
                            ("callvirt","6f08430006","MethodDef",0x4308,"OnPlayerDeathHandler::Invoke",(kind,"value")),
                            "original OnStatsDeath invoke changed")
                    drops,required=2,(kind,"value")
                    ptr=stack(2,kind)
                    statement=f"if (!{ptr} || !cup_player_death_delegate_invoke({ptr},{stack(1)})) __builtin_trap();"
            elif revive_position and ins["offset"]==revive_position[0]:
                transform,vec="ref:0x01000003","val:0x01000008"
                require(op=="callvirt" and ins.get("bytes")=="6f7c01000a" and
                        nullable_world_position_member(operand)=="set_position" and types==(transform,vec),
                        "original revive Transform setter changed")
                drops,required=2,(transform,vec)
                statement=(f"if (!cup_u_set_revive_root_position(self,{stack(2,transform)},{stack(1,vec)}.w)) "
                           "__builtin_trap();")
            elif revive_dispatch and ins["offset"] in (revive_dispatch[2],revive_dispatch[3],revive_dispatch[4],revive_dispatch[6]):
                _,field,first,reload,call,_,clear,_=revive_dispatch
                slot=0x06003b37 if field==0x0400440c else 0x06003b3a
                kind,vec="ref:0x020009d3","val:0x01000008"
                site=ins["offset"]
                require(isinstance(operand,dict) and operand.get("kind")=="metadata_token",
                        "original revive event operand changed")
                if site in (first,reload):
                    require(op=="ldfld" and ins.get("bytes")=="7b"+field.to_bytes(4,"little").hex()
                            and operand.get("table")=="Field" and operand.get("rid")==field&0xffffff
                            and operand.get("declaring_type_token")=="0x02000a09" and types[-1:]==("self",),
                            "original revive event read changed")
                    drops,adds,required,pushed=1,1,("self",),(kind,)
                    statement=f"if (!cup_player_revive_field_read(self,0x{slot:08x}u,&{stack(1,kind)})) __builtin_trap();"
                elif site==call:
                    require(op=="callvirt" and ins.get("bytes")=="6f3d3b0006" and operand.get("table")=="MethodDef"
                            and operand.get("rid")==0x3b3d and operand.get("symbol")=="OnReviveHandler::Invoke"
                            and types[-2:]==(kind,vec),"original revive event by-value argument changed")
                    drops,required=2,(kind,vec)
                    src=stack(1,vec)
                    statement=(f"{{ CupReviveVector3 position={{{{{src}.w[0],{src}.w[1],{src}.w[2]}}}}; "
                               f"if (!{stack(2,kind)} || !cup_player_revive_delegate_invoke({stack(2,kind)},position)) "
                               "__builtin_trap(); }")
                elif site==clear:
                    require(op=="stfld" and slot==0x06003b3a and ins.get("bytes")=="7d0d440004"
                            and operand.get("table")=="Field" and operand.get("rid")==0x440d and
                            types[-2:]==("self","null"),"original main revive explicit null clear changed")
                    drops,required=2,("self","null")
                    statement="if (!cup_player_revive_field_clear_after_dispatch(self)) __builtin_trap();"
            elif level_death and ins["offset"]==level_death["center_site"]:
                center=level_death["center_method"]
                vec="val:0x01000008"
                require(op=="callvirt" and ins["bytes"]=="6f1f3b0006" and types[-1:]==("self",)
                        and isinstance(operand,dict) and tuple(operand.get(k) for k in ("kind","table","rid","symbol"))==
                        ("metadata_token","MethodDef",0x3b1f,"AbstractPlayerController::get_center")
                        and get_sig(center)==((),vec,True),"original ground OnDeath get_center dispatch changed")
                dependencies.add(center)
                drops,adds,required,pushed=1,1,("self",),(vec,)
                statement=(f"if (!cup_u_is_registered_component(self,0x02000a1du)) __builtin_trap(); "
                           f"{stack(1,vec)}={export_name(center)}(self);")
            elif revive and ins["offset"]-revive_delta in PLAYER_REVIVE_AT:
                slot,step=PLAYER_REVIVE_AT[ins["offset"]-revive_delta]
                require(isinstance(operand,dict) and (operand.get("kind"),operand.get("table"))==
                        ("metadata_token","MethodDef"),"original revive method operand changed")
                marker=f"player-revive-method:{slot:08x}"
                if step==0:
                    require(op=="ldvirtftn" and ins.get("bytes")=="fe07"+slot.to_bytes(4,"little").hex() and
                            (operand.get("rid"),operand.get("symbol"))==(slot&0xffffff,
                                "AbstractPlayerController::"+PLAYER_REVIVE_NAMES[slot]) and
                            types==("ref:0x02000a09","self","self"),"original revive slot stack changed")
                    drops,adds,required,pushed=1,1,("self",),(marker,)
                    dependencies.update(revive["targets"][slot].values())
                    statement=f"if (!cup_player_revive_resolve(0x{slot:08x}u,self,&revive_binding)) __builtin_trap();"
                else:
                    site=PLAYER_REVIVE_SITES[slot][2]+revive_delta
                    event=PLAYER_REVIVE_EVENTS[slot]
                    require(op=="newobj" and ins.get("bytes")=="733c3b0006" and
                            (operand.get("rid"),operand.get("symbol"))==(0x3b3c,"OnReviveHandler::.ctor") and
                            types==("ref:0x02000a09","self",marker) and i+1<len(items) and
                            (items[i+1].get("offset"),items[i+1].get("opcode"),items[i+1].get("bytes"))==
                            (site,"callvirt","6f"+event.to_bytes(4,"little").hex()) and
                            isinstance(items[i+1].get("operand"),dict) and
                            tuple(items[i+1]["operand"].get(k) for k in ("kind","table","rid","symbol"))==
                            ("metadata_token","MethodDef",event&0xffffff,
                             "PlayerDeathEffect::add_"+PLAYER_REVIVE_NAMES[slot]+"Event"),
                            "original revive delegate construction or event changed")
                    kind="ref:0x020009d3"
                    drops,adds,required,pushed=2,1,("self",marker),(kind,)
                    dest=stack(2,kind)
                    statement=(f"{dest}=cup_player_revive_delegate_new(self,&revive_binding); "
                               f"if (!{dest}) __builtin_trap();")
            elif player_death and ins["offset"] in (0x2121d4,0x2121da):
                require(isinstance(operand,dict) and
                        (operand.get("kind"),operand.get("table"))==("metadata_token","MethodDef"),
                        "original player death method operand changed")
                if ins["offset"]==0x2121d4:
                    require(op=="ldvirtftn" and ins.get("bytes")=="fe07353b0006"
                            and (operand.get("rid"),operand.get("symbol"))==(0x3b35,"AbstractPlayerController::OnDeath")
                            and types==("ref:0x02000ad3","self","self"),"original player death closure stack changed")
                    drops,adds,required,pushed=1,1,("self",),("player-death-method",)
                    dependencies.update(player_death["targets"].values())
                    statement="if (!cup_player_death_resolve(self,&death_binding)) __builtin_trap();"
                else:
                    require(op=="newobj" and ins.get("bytes")=="7307430006"
                            and (operand.get("rid"),operand.get("symbol"))==(0x4307,"OnPlayerDeathHandler::.ctor")
                            and types==("ref:0x02000ad3","self","player-death-method") and i+1<len(items)
                            and (items[i+1].get("offset"),items[i+1].get("opcode"),items[i+1].get("bytes"))==
                                (0x2121df,"callvirt","6fbd420006")
                            and isinstance(items[i+1].get("operand"),dict) and
                            tuple(items[i+1]["operand"].get(k) for k in ("kind","table","rid","symbol"))==
                                ("metadata_token","MethodDef",0x42bd,"PlayerStatsManager::add_OnPlayerDeathEvent"),
                            "original player death delegate construction stack changed")
                    kind="ref:0x02000ada"
                    drops,adds,required,pushed=2,1,("self","player-death-method"),(kind,)
                    dest=stack(2,kind)
                    statement=(f"{dest}=cup_player_death_delegate_new(self,&death_binding); "
                               f"if (!{dest}) __builtin_trap();")
            elif i in layers_at:
                slot, value = layers_at[i]
                require(0 <= slot < len(locals_) and locals_[slot] == 0x08 and enum32.get(LAYER_ENUM) == "08",
                        "Layers borrow requires signed enum storage")
                reads[i] = slot
                adds, pushed = 1, (f"layer-borrow:{slot}",)
            elif op == "constrained." and typed_top.startswith("layer-borrow:"):
                slot = int(types[-1].split(":")[1])
                require(i == layers_sites[slot][0] + 1, "Layers constrained prefix is not adjacent to its enum borrow")
                drops = adds = 1
                required, pushed = (types[-1],), (f"layer-call:{slot}",)
            elif op == "callvirt" and typed_top.startswith("layer-call:"):
                slot = int(types[-1].split(":")[1])
                require(i == layers_sites[slot][0] + 2, "Layers ToString is not adjacent to its constrained prefix")
                value = layers_sites[slot][1]
                title = setup_layer_names[value]
                units = ", ".join(f"0x{ord(ch):04x}u" for ch in title)
                kind = "ref:" + MANAGED_STRING_TAG
                drops = adds = 1
                required, pushed = (types[-1],), (kind,)
                dest = stack(1,kind)
                statement = (f"{{ static const unsigned short name_{i}[] = {{ {units} }}; "
                             f"if (local_{slot} != 0x{value & 0xffffffff:08x}u) {{ __builtin_trap(); }} "
                             f"{dest} = cup_rt_intern_string(name_{i}, {len(title)}u); "
                             f"if (!{dest}) {{ __builtin_trap(); }} }}")
            elif ground_cache and ins["offset"]==ground_cache["site"]:
                collider=token==0x06003b1d
                cls,spec=("0x020009d2",0x87) if collider else ("0x02000a1d",0x15)
                require(op=="call" and types==("self","self") and own_token==cls and
                        ins.get("bytes")==("288700002b" if collider else "281500002b") and
                        isinstance(operand,dict) and (operand.get("kind"),operand.get("table"),
                        operand.get("rid"),operand.get("symbol"))==("metadata_token","MethodSpec",spec,"GetComponent"),
                        "original ground center cached GetComponent call changed")
                annotate=tuple(operand.get(k) for k in ("declaring_symbol","scope_assembly","scope_public_key_token",
                                                        "signature_hex","instantiation_hex"))
                require(annotate==(None,)*5 or annotate==("UnityEngine.Component::GetComponent",
                        "UnityEngine.CoreModule","","3001001e00","0a011229" if collider else "0a0112a87c"),
                        "original ground center cached GetComponent scope changed")
                target="0x0100000a" if collider else "0x02000a1f"
                dest=stack(1,"ref:"+target)
                drops,adds,required,pushed=1,1,("self",),("ref:"+target,)
                predicate="cup_match_box_collider2d" if collider else "cup_match_"+target[2:]
                if not collider:
                    lookup_types.add(target)
                # Narrow closed Component<T> operation. The known live
                # same GameObject is the only lookup scope, in authored
                # registration order; never search children or other roots.
                tag_check=("(tag!=0x02000a1du && tag!=0x02000a99u && tag!=0x020009ddu)"
                           if collider else "tag!=0x02000a1du")
                statement=(f"{{ unsigned char *go=0; u32 tag=cup_rt_typeof(self); if ({tag_check} || "
                           f"cup_u_read_component_gameobject(self,&go)!=1 || !go) __builtin_trap(); "
                           f"{dest}=cup_u_get_component(go,{predicate}); }}")
            elif ground_center and ins["offset"] in (0x21ce11,0x21ce28,0x21ce3b,0x21ce5e):
                site=ins["offset"]
                vec,vec2,collider="val:0x01000008","val:0x0100000b","ref:0x0100000a"
                if site==0x21ce11:
                    require(op=="call" and unity_layer_member(operand,"UnityEngine.Vector3::get_zero","00001121")
                            and operand.get("rid")==0x174,"original ground center zero binding changed")
                    adds,pushed=1,(vec,)
                    dest=stack(0,vec)
                    statement=(f"{dest}.w[0]=0u; {dest}.w[1]=0u; {dest}.w[2]=0u;")
                elif site in (0x21ce28,0x21ce3b):
                    require(op=="callvirt" and types[-1:]==(collider,) and
                            isinstance(operand,dict) and
                            tuple(operand.get(k) for k in ("kind","table","rid","symbol","signature_hex",
                                  "scope_assembly","scope_public_key_token"))==
                            ("metadata_token","MemberRef",0x3b8,"UnityEngine.Collider2D::get_offset",
                             "2000112d","UnityEngine.Physics2DModule",""),
                            "original ground center checked collider-offset receiver changed")
                    drops,adds,required,pushed=1,1,(collider,),(vec2,)
                    statement=(f"if (!cup_u_read_verified_box_collider_offset({stack(1,collider)},"
                               f"{stack(1,vec2)}.w)) __builtin_trap();")
                else:
                    require(op=="call" and types[-2:]==(vec,vec) and
                            unity_layer_member(operand,"UnityEngine.Vector3::op_Addition","0002112111211121")
                            and operand.get("rid")==0x1fc,"original ground center Vector3 add changed")
                    drops,adds,required,pushed=2,1,(vec,vec),(vec,)
                    left,right=stack(2,vec),stack(1,vec)
                    statement=" ".join(f"{left}.w[{j}] = cup_u32(cup_f32({left}.w[{j}]) + cup_f32({right}.w[{j}]));"
                                       for j in range(3))
            elif op == "nop":
                pass
            elif dialogue_progress_proof is not None and (
                    (token==0x06000e82 and ins["offset"] in (0x92589,0x9258e,0x925a2,0x925a8,0x925ad))
                    or (token==0x06000edc and ins["offset"]==0x943a5)):
                site=ins["offset"]
                if site==0x9258e:
                    require(op=="call" and ins.get("bytes")=="288804000a"
                            and scoped_mscorlib_member(operand,"System.String::IsNullOrEmpty","0001020e")
                            and operand.get("rid")==0x488 and height and types[-1]==string_kind,
                            "unverified original dialogue String.IsNullOrEmpty")
                    drops=adds=1
                    required,pushed=(string_kind,),("value",)
                    statement=(f"if (!cup_rt_string_is_null_or_empty({stack(1,string_kind)}, &{stack(1)})) "
                               "__builtin_trap();")
                else:
                    store_instance=site==0x925ad
                    rid=0x17e2 if store_instance else 0x17ba
                    is_read=site in (0x92589,0x925a8)
                    expected_op="stfld" if store_instance else "ldsfld" if is_read else "stsfld"
                    code_byte=0x7d if store_instance else 0x7e if is_read else 0x80
                    symbol="dialoguerState" if store_instance else "emptyDialoguerState"
                    require(op==expected_op and ins.get("bytes")==
                            (bytes([code_byte])+(0x04000000|rid).to_bytes(4,"little")).hex()
                            and isinstance(operand,dict)
                            and tuple(operand.get(k) for k in ("kind","table","rid","declaring_type_token","symbol"))==
                            ("metadata_token","Field",rid,"0x0200040b","PlayerData::"+symbol),
                            "unverified original PlayerData dialogue cache site")
                    if is_read:
                        adds,pushed=1,(string_kind,)
                        statement=f"if (!cup_u_dialogue_cache_read(&{stack(0,string_kind)})) __builtin_trap();"
                    elif store_instance:
                        require(height>=2 and types[-2:]==("self",string_kind),
                                "unverified original dialogue instance field stack")
                        drops,required=2,("self",string_kind)
                        statement=(f"{{ u32 bytes; if (!cup_rt_read_payload_size(self,0x0200040bu,&bytes) "
                                   f"|| bytes!=104u || !cup_rt_store_ref(self+68u,{stack(1,string_kind)},"
                                   f"{MANAGED_STRING_TAG}u)) __builtin_trap(); }}")
                    else:
                        require(height and types[-1]==string_kind,"unverified original dialogue cache store stack")
                        drops,required=1,(string_kind,)
                        function="cup_u_dialogue_cache_publish_empty" if token==0x06000edc else "cup_u_dialogue_cache_store"
                        statement=f"if (!{function}({stack(1,string_kind)})) __builtin_trap();"
            elif op == "ldsfld" and ref_types.get(MANAGED_STRING_TAG) == "System.String" and scoped_mscorlib_member(
                    operand, "System.String::Empty", "060e"):
                kind = "ref:" + MANAGED_STRING_TAG
                dest = stack(0, kind)
                adds, pushed = 1, (kind,)
                statement = f"{dest} = cup_rt_intern_string(0, 0u); if (!{dest}) {{ __builtin_trap(); }}"
            elif op == "ldstr":
                require(ref_types.get(MANAGED_STRING_TAG) == "System.String",
                        "ldstr requires the checked native string ABI")
                require(isinstance(operand, dict) and operand.get("kind") == "string" and
                        isinstance(operand.get("value"), str), "ldstr requires decoded CLR literal contents")
                text = operand["value"]
                require(len(text) <= 65535, "managed string literal exceeds native capacity")
                raw = text.encode("utf-16-le", errors="surrogatepass")
                require(len(raw) <= 2 * 65535, "managed string literal exceeds native capacity")
                elements = [int.from_bytes(raw[j:j+2], "little") for j in range(0, len(raw), 2)]
                kind = "ref:" + MANAGED_STRING_TAG
                dest = stack(0, kind)
                adds, pushed = 1, (kind,)
                if elements:
                    units = ", ".join(f"0x{x:04x}u" for x in elements)
                    statement = (f"{{ static const unsigned short literal_{i}[] = {{ {units} }}; "
                                 f"{dest} = cup_rt_intern_string(literal_{i}, {len(elements)}u); "
                                 f"if (!{dest}) {{ __builtin_trap(); }} }}")
                else:
                    statement = f"{dest} = cup_rt_intern_string(0, 0u); if (!{dest}) {{ __builtin_trap(); }}"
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
            elif op in {"ldarga", "ldarga.s"}:
                index = load_arg(nargs + int(instance), operand)
                require(not instance or index != 0, "cannot borrow the receiver argument")
                param = index - int(instance)
                kind = value_kind(markers[param])
                require(is_value(kind), "only a bound by-value argument may be borrowed")
                adds, pushed = 1, (f"addr:arg:{param}:{kind[4:]}",)
            elif op in {"starg", "starg.s"}:
                index = load_arg(nargs + int(instance), operand)
                require(not instance or index != 0, "cannot replace the managed receiver")
                param = index - int(instance)
                kind = value_kind(markers[param])
                require(kind in ("value", "float"), "only scalar argument stores are supported")
                drops, required = 1, (kind,)
                statement = f"arg{param} = {stack(1, kind)};"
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
            elif re.fullmatch(r"(?:ldloc|stloc)(?:\.[0-3s])?|ldloca(?:\.s)?", op):
                require(locals_, "local operation requires the method's CLR local signature")
                if op.endswith((".0", ".1", ".2", ".3")):
                    index = int(op[-1])
                elif isinstance(operand, str) and re.fullmatch(r"local\(0x[0-9a-fA-F]+\)", operand):
                    index = int(operand[6:-1], 16)
                else:
                    index = operand
                require(type(index) is int and 0 <= index < len(locals_), "invalid local index")
                kind = value_kind(locals_[index])
                if op in ("ldloca", "ldloca.s"):
                    require(is_value(kind), "only a bound value local may be borrowed")
                    if (kind[4:] not in {vector2_math, NULLABLE_F32_TAG}
                            and not (bounds and kind[4:] == BOUNDS_ABI["rect"])):
                        reads[i] = index
                    adds, pushed = 1, (f"addr:local:{index}:{kind[4:]}",)
                elif op.startswith("ldloc"):
                    reads[i] = index
                    adds, pushed = 1, (kind,)
                    statement = f"{stack(0, kind)} = local_{index};"
                else:
                    writes[i] = index
                    require(height >= 1, "evaluation stack underflow")
                    drops, required = 1, (kind,)
                    rhs = stack(1, types[-1])
                    guard = f"if ({rhs} > 1u) {{ __builtin_trap(); }} " if locals_[index] == 0x02 else ""
                    statement = f"{guard}local_{index} = {rhs};"
            elif op == "initobj" and nullable_float and height and is_borrow(types[-1]) and borrow_parts(types[-1])[2] == NULLABLE_F32_TAG:
                place, index, _ = borrow_parts(types[-1])
                require(place == "local" and isinstance(operand, dict)
                        and operand.get("kind") == "metadata_token" and operand.get("table") == "TypeSpec"
                        and operand.get("rid") == 0x110 and operand.get("symbol") == "typespec:" + NULLABLE_F32_BLOB.hex(),
                        "initobj requires the exact original Nullable<Single> TypeSpec")
                drops, required, writes[i] = 1, (types[-1],), index
                statement = f"local_{index} = ({ctype('val:' + NULLABLE_F32_TAG)}){{{{0u, 0u}}}};"
            elif op == "newobj" and nullable_api == ".ctor":
                drops, adds, required = 1, 1, ("float",)
                kind = "val:" + NULLABLE_F32_TAG
                pushed = (kind,)
                dest = stack(1, kind)
                statement = f"{dest}.w[0] = cup_u32({stack(1, 'float')}); {dest}.w[1] = 1u;"
            elif op == "call" and nullable_api in {"get_HasValue", "get_Value"}:
                require(height and is_borrow(types[-1]), "Nullable<Single> getter requires an addressed value")
                place, index, owner = borrow_parts(types[-1])
                require(owner == NULLABLE_F32_TAG, "Nullable<Single> getter has wrong value type")
                if place == "local":
                    reads[i] = index
                src = f"{'local_' if place == 'local' else 'arg'}{index}"
                drops = adds = 1
                required = (types[-1],)
                if nullable_api == "get_HasValue":
                    pushed = ("value",)
                    statement = f"if ({src}.w[1] > 1u) {{ __builtin_trap(); }} {stack(1)} = {src}.w[1];"
                else:
                    # CLR InvalidOperationException dispatch is not implemented.
                    # The original caller checks HasValue before this path.
                    pushed = ("float",)
                    statement = f"if ({src}.w[1] != 1u) {{ __builtin_trap(); }} {stack(1, 'float')} = cup_f32({src}.w[0]);"
            elif op == "stfld" and pos_api in {"field_0", "field_1", "field_2"}:
                require(height >= 2 and is_borrow(types[-2]), "Vector3 position component requires addressed local")
                place, index, owner = borrow_parts(types[-2])
                require(place == "local" and owner == BOUNDS_ABI["vec3"], "wrong position Vector3 receiver")
                reads[i] = index
                drops, required = 2, (types[-2], "float")
                statement = f"local_{index}.w[{pos_api[-1]}] = cup_u32({stack(1, 'float')});"
            elif op == "call" and pos_api in {"zero", "one"}:
                vec = "val:" + BOUNDS_ABI["vec3"]
                adds, pushed = 1, (vec,)
                dest = stack(0, vec)
                statement = " ".join(f"{dest}.w[{i}] = 0x{w:08x}u;" for i, w in enumerate(transform_helpers[pos_api]))
            elif op == "callvirt" and pos_api in {"get_eulerAngles", *TRANSFORM_WRITES}:
                transform, vec = "ref:" + BOUNDS_ABI["transform"], "val:" + BOUNDS_ABI["vec3"]
                depth = 1 if pos_api == "get_eulerAngles" else 2
                receiver = stack(depth, transform)
                guard = f"if (!cup_u_is_registered_component({receiver}, 0x02fffffeu)) {{ __builtin_trap(); }} "
                if depth == 1:
                    drops = adds = 1
                    required, pushed = (transform,), (vec,)
                    call = f"cup_u_read_transform_euler_angles({receiver}, {stack(1,vec)}.w)"
                else:
                    drops, required = 2, (transform, vec)
                    call = f"{TRANSFORM_WRITES[pos_api]}({receiver}, {stack(1,vec)}.w)"
                # Unavailable/destroyed providers fail closed. The provider owns
                # actual Unity Transform behavior, not just publication of words.
                statement = guard + f"if (!{call}) {{ __builtin_trap(); }}"
            elif op == "callvirt" and pos_api in {"get_position", "set_position"}:
                transform, vec = "ref:" + BOUNDS_ABI["transform"], "val:" + BOUNDS_ABI["vec3"]
                if pos_api == "get_position":
                    drops = adds = 1
                    required, pushed = (transform,), (vec,)
                    statement = (f"if (!cup_u_read_transform_world_position({stack(1, transform)}, 0x02fffffeu, "
                                 f"{stack(1, vec)}.w)) {{ __builtin_trap(); }}")
                else:
                    drops, required = 2, (transform, vec)
                    statement = f"if (!cup_u_set_transform_position({stack(2, transform)}, {stack(1, vec)}.w)) {{ __builtin_trap(); }}"
            elif op == "initobj" and bounds:
                require(height and is_borrow(types[-1]) and isinstance(operand, dict)
                        and operand.get("kind") == "metadata_token" and operand.get("table") == "TypeRef"
                        and operand.get("symbol") == "UnityEngine.Rect"
                        and operand.get("rid") == (int(BOUNDS_ABI["rect"],16) & 0xffffff),
                        "initobj requires the exact scoped Rect TypeRef")
                place, index, owner = borrow_parts(types[-1])
                require(place == "local" and owner == BOUNDS_ABI["rect"], "initobj requires the typed Rect local")
                drops, required, writes[i] = 1, (types[-1],), index
                statement = f"local_{index} = ({ctype('val:' + owner)}){{{{0u, 0u, 0u, 0u}}}};"
            elif op == "call" and bounds_api in BOUNDS_RECT_METHODS:
                center = bounds_api == "get_center"
                drops = 1 if center else 2
                require(height >= drops and is_borrow(types[-drops]), "Rect operation requires its addressed local")
                place, index, owner = borrow_parts(types[-drops])
                require(place == "local" and owner == BOUNDS_ABI["rect"], "Rect operation requires exact Rect ABI")
                reads[i] = index
                addr = f"(unsigned char *)&local_{index}"
                if center:
                    out = "val:" + BOUNDS_ABI["vec2"]
                    adds, required, pushed = 1, (types[-1],), (out,)
                    statement = f"cup_u_rect_get_center({stack(1, out)}.w, {addr});"
                else:
                    required = (types[-2], "float")
                    statement = f"cup_u_rect_{bounds_api}({addr}, cup_u32({stack(1, 'float')}));"
            elif i == setup_active:
                owner = "ref:0x01000012"
                require(height >= 2 and types[-2:] == (owner,"value") and len(locals_) > 9 and locals_[9] == owner
                        and get_sig(0x06001315) == ((0x08,),0x02,True)
                        and declaring_type(0x06001315,methods[0x06001315],method_owners) == BOUNDS_ABI["owner"],
                        "original activation requires typed GameObject and precise Bounds.GetEnabled bool")
                target, active = stack(2,owner), stack(1)
                drops, required = 2, (owner,"value")
                # Provider owns real effective activation, lifecycle callbacks
                # and runtime consequences. Publishing one flag is insufficient.
                statement = (f"if (!cup_u_is_registered_gameobject({target}, 0x02fffff9u) "
                             f"|| {active} > 1u || cup_u_set_gameobject_active_world({target}, {active}) != 1) "
                             "{ __builtin_trap(); }")
            elif i == setup_add:
                mapping = "ref:" + BOUNDS_ABI["tag"]
                collider = "ref:" + BOUNDS_ABI["box"]
                require(height >= 3 and types[-3:-1] == (mapping,"value") and types[-1] in {collider,"null"}
                        and len(locals_) > 11 and locals_[11] == collider,
                        "Bounds Add requires a typed side map, enum argument and nullable BoxCollider2D")
                drops, required = 3, types[-3:]
                # The native operation never overwrites entries. Refusing a
                # repeated/invalid key traps until CLR exception dispatch exists.
                # Do not treat a destroyed Unity object as CLR null here.
                statement = (f"if (!cup_rt_bounds_slots_add({stack(3,mapping)}, {stack(2)}, "
                             f"{stack(1,types[-1])})) {{ __builtin_trap(); }}")
            elif op == "callvirt" and bounds and bounds_api in {"ContainsKey", "get_Item"}:
                is_get = bounds_api == "get_Item"
                dst = ("ref:" + BOUNDS_ABI["box"]) if is_get else "value"
                dict_kind = "ref:" + BOUNDS_ABI["tag"]
                drops, adds, required, pushed = 2, 1, (dict_kind, "value"), (dst,)
                api = "get" if is_get else "contains"
                # Separate temporaries are necessary: the return pointer and
                # receiver pointer can share an IL stack storage slot.
                c = "unsigned char *" if is_get else "u32 "
                statement = (f"{{ {c}out; if (!cup_rt_bounds_slots_{api}({stack(2, dict_kind)}, {stack(1)}, &out))"
                             f" {{ __builtin_trap(); }} {stack(2, dst)} = out; }}")
            elif op == "call" and bounds_api == "extend":
                dst, src = "val:" + BOUNDS_ABI["vec3"], "val:" + BOUNDS_ABI["vec2"]
                drops, adds, required, pushed = 1, 1, (src,), (dst,)
                left, right = stack(1, dst), stack(1, src)
                statement = f"{left}.w[0] = {right}.w[0]; {left}.w[1] = {right}.w[1]; {left}.w[2] = 0u;"
            elif op == "callvirt" and bounds_api == "position":
                dst, value = "ref:" + BOUNDS_ABI["transform"], "val:" + BOUNDS_ABI["vec3"]
                drops, required = 2, (dst, value)
                statement = f"if (!cup_u_set_transform_position({stack(2, dst)}, {stack(1, value)}.w)) {{ __builtin_trap(); }}"
            elif op == "ldc.r4":
                encoded = bytes.fromhex(ins.get("bytes") or "")
                require(len(encoded) == 5 and encoded[0] == 0x22, "ldc.r4 requires the original binary32 literal")
                bits = int.from_bytes(encoded[1:], "little")
                adds, pushed = 1, ("float",)
                statement = f"{stack(0, 'float')} = cup_f32(0x{bits:08x}u);"
            elif op == "ldnull":
                if i == platform_null:
                    # Both original predecessors initialize the shared pointer
                    # slot consumed by the LevelPlatform local at the join.
                    kind = "ref:" + RAYCAST_PLATFORM_TARGET
                    adds, pushed = 1, (kind,)
                    statement = f"{stack(0, kind)} = 0;"
                else:
                    adds, pushed = 1, ("null",)
            elif op == "dup":
                require(height >= 1, "evaluation stack underflow")
                drops, adds = 1, 2
                required, pushed = (types[-1],), (types[-1], types[-1])
                if types[-1] not in {"self", "null"} and not is_borrow(types[-1]):
                    statement = f"{stack(0, types[-1])} = {stack(1, types[-1])};"
            elif op == "pop":
                require(height >= 1, "evaluation stack underflow")
                drops, required = 1, (types[-1],)
            elif (op == "ldsfld" and token == 0x060012c4 and player_find_proof
                  and player_find_proof.get("multiplayer_read",{}).get("offset")==ins.get("offset")):
                mp=player_find_proof["multiplayer_read"]
                require(record.get("assembly")=="Assembly-CSharp.dll" and
                        (own_token,record.get("type"),record.get("name"))==("0x02000491","Level","CreatePlayers")
                        and isinstance(operand,dict) and
                        (operand.get("kind"),operand.get("table"),operand.get("rid"),
                         operand.get("declaring_type_token"),operand.get("symbol"))==
                        ("metadata_token","Field",0x48c2,"0x02000acb","PlayerManager::Multiplayer")
                        and i+1<len(items) and items[i+1].get("opcode")=="brfalse"
                        and items[i+1].get("operand")==mp["solo_branch"],
                        "original PlayerManager.Multiplayer read or branch changed")
                adds, pushed = 1, ("value",)
                statement = ("{ u32 mode=0; if (cup_rt_player_multiplayer_read(&mode)!=1 || mode>1u) "
                             f"{{ __builtin_trap(); }} {stack(0)}=mode; }}")
            elif (op=="call" and token==0x06000aa3 and player_find_proof
                  and player_find_proof.get("random_range",{}).get("offset")==ins.get("offset")):
                require(record.get("assembly")=="Assembly-CSharp.dll" and
                        (own_token,record.get("type"),record.get("name"),record.get("signature_hex"))==
                        ("0x02000383","Rand","Bool","000002") and i>=2 and
                        (items[i-2].get("opcode"),items[i-1].get("opcode"))==("ldc.i4.0","ldc.i4.2") and
                        isinstance(operand,dict) and
                        (operand.get("kind"),operand.get("table"),operand.get("rid"),operand.get("symbol"),
                         operand.get("signature_hex"),operand.get("scope_assembly"),operand.get("scope_public_key_token"))==
                        ("metadata_token","MemberRef",0x172,"UnityEngine.Random::Range","0002080808",
                         "UnityEngine.CoreModule",""),"original Rand.Bool integer draw changed")
                drops,adds,required,pushed=2,1,("value","value"),("value",)
                statement=(f"{{ u32 draw; if (cup_u_startup_random_range({stack(2)}, {stack(1)}, &draw)!=1) "
                           f"{{ __builtin_trap(); }} {stack(2)}=draw; }}")
            elif weapon_prefabs and ins["offset"] in (0x223bb9,0x223bc8,0x223bfd):
                kind="ref:"+WEAPON_ENUM_ARRAY
                if ins["offset"]==0x223bb9:
                    require(op=="call" and ins.get("bytes")=="289b02002b" and isinstance(operand,dict)
                            and tuple(operand.get(k) for k in ("kind","table","rid"))==
                            ("metadata_token","MethodSpec",0x29b),"original Weapon[] GetValues call changed")
                    adds,pushed=1,(kind,)
                    dest=stack(0,kind)
                    statement=f"{dest}=cup_u_clone_weapon_values(); if (!{dest}) __builtin_trap();"
                elif ins["offset"]==0x223bc8:
                    require(op=="ldelem.i4" and ins.get("bytes")=="94" and types[-2:]==(kind,"value"),
                            "original Weapon[] element changed")
                    drops,adds,required,pushed=2,1,(kind,"value"),("value",)
                    statement=(f"if (!cup_u_weapon_values_element({stack(2,kind)},{stack(1)},&{stack(2)})) "
                               "__builtin_trap();")
                else:
                    require(op=="ldlen" and ins.get("bytes")=="8e" and types[-1:]==(kind,),
                            "original Weapon[] length changed")
                    drops,adds,required,pushed=1,1,(kind,),("value",)
                    statement=f"if (!cup_u_weapon_values_length({stack(1,kind)},&{stack(1)})) __builtin_trap();"
            elif weapon_dictionary and ins["offset"] in WEAPON_DICT_SITES:
                verb=WEAPON_DICT_SITES[ins["offset"]]
                d,weapon="ref:"+WEAPON_DICTIONARY,"ref:0x02000a5d"
                require(isinstance(operand,dict) and operand.get("kind")=="metadata_token",
                        "original Weapon dictionary operand changed")
                if verb=="newobj":
                    require(op=="newobj" and ins.get("bytes")=="73e30a000a" and
                            (operand.get("table"),operand.get("rid"),types)==("MemberRef",0xae3,("self",)),
                            "original Weapon dictionary allocation changed")
                    adds,pushed=1,(d,)
                    dest=stack(0,d)
                    statement=f"{dest}=cup_u_new_weapon_dictionary(); if (!{dest}) __builtin_trap();"
                elif verb in ("stfld","ldfld"):
                    require(op==verb and ins.get("bytes")==("7da8450004" if verb=="stfld" else "7ba8450004") and
                            tuple(operand.get(k) for k in ("table","rid","symbol","declaring_type_token"))==
                            ("Field",0x45a8,"WeaponPrefabs::weapons","0x02000a40"),"original Weapon dictionary field changed")
                    fld=fields.get("0x040045a8",{})
                    off,size=fld.get("offset"),fld.get("object_size")
                    require(fld.get("owner_token")=="0x02000a40" and fld.get("symbol")=="WeaponPrefabs::weapons"
                            and fld.get("signature_hex")=="0615122502118d5c12a974" and type(off) is int
                            and type(size) is int and 0<=off<=size-4 and not off&3,
                            "original Weapon dictionary field layout changed")
                    guard=f"if (!cup_rt_matches_payload(self,0x02000a40u,{size}u)) {{ __builtin_trap(); }} "
                    if verb=="stfld":
                        drops,required=2,("self",d)
                        statement=guard+f"if (!cup_rt_store_ref(self+{off}u,{stack(1,d)},0x02b0001du)) __builtin_trap();"
                    else:
                        drops,adds,required,pushed=1,1,("self",),(d,)
                        word=" | ".join(f"((u32)self[{off+b}u] << {8*b})" for b in range(4))
                        statement=guard+f"{stack(1,d)}=cup_ref({word});"
                else:
                    get=verb=="get"
                    require(op=="callvirt" and ins.get("bytes")==("6fe40a000a" if get else "6fe50a000a") and
                            (operand.get("table"),operand.get("rid"))==("MemberRef",0xae4 if get else 0xae5),
                            "original Weapon dictionary accessor changed")
                    lookup_types.add("0x02000a5d")
                    if get:
                        drops,adds,required,pushed=2,1,(d,"value"),(weapon,)
                        statement=(f"if (!cup_u_weapon_dictionary_get({stack(2,d)},{stack(1)},cup_match_02000a5d,"
                                   f"&{stack(2,weapon)})) __builtin_trap();")
                    else:
                        drops,required=3,(d,"value",weapon)
                        statement=(f"if (!cup_u_weapon_dictionary_set({stack(3,d)},{stack(2)},cup_match_02000a5d,"
                                   f"{stack(1,weapon)})) __builtin_trap();")
            elif weapon_levelinit and ins["offset"] in CURSE_WEAPON_SITES:
                kind="ref:"+CURSE_WEAPON_ARRAY
                site=ins["offset"]
                if site==0x222b51:
                    require(op=="ldsfld" and ins.get("bytes")=="7e16120004" and isinstance(operand,dict)
                            and tuple(operand.get(k) for k in ("kind","table","rid","symbol","declaring_type_token"))==
                            ("metadata_token","Field",0x1216,"CharmCurse::availableWeaponIDs","0x02000304"),
                            "original Curse weapon array field changed")
                    adds,pushed=1,(kind,)
                    statement=f"if (!cup_u_read_curse_weapon_array(&{stack(0,kind)})) __builtin_trap();"
                elif site==0x222b5b:
                    require(op=="ldlen" and ins.get("bytes")=="8e" and types[-1:]==(kind,),
                            "original Curse weapon array length changed")
                    drops,adds,required,pushed=1,1,(kind,),("value",)
                    statement=(f"if (!cup_u_curse_weapon_array_length({stack(1,kind)},&{stack(1)})) "
                               "__builtin_trap();")
                elif site==0x222b5d:
                    require(op=="call" and ins.get("bytes")=="287201000a" and types[-3:]==(kind,"value","value")
                            and isinstance(operand,dict) and
                            tuple(operand.get(k) for k in ("kind","table","rid","symbol","signature_hex",
                                  "scope_assembly","scope_public_key_token"))==
                            ("metadata_token","MemberRef",0x172,"UnityEngine.Random::Range","0002080808",
                             "UnityEngine.CoreModule",""),"original Curse weapon array draw changed")
                    drops,adds,required,pushed=2,1,("value","value"),("value",)
                    statement=(f"{{ u32 draw; if (cup_u_startup_random_range({stack(2)},{stack(1)},&draw)!=1) "
                               f"__builtin_trap(); {stack(2)}=draw; }}")
                else:
                    require(op=="ldelem.i4" and ins.get("bytes")=="94" and types[-2:]==(kind,"value"),
                            "original Curse weapon array index changed")
                    drops,adds,required,pushed=2,1,(kind,"value"),("value",)
                    statement=(f"if (!cup_u_curse_weapon_array_element({stack(2,kind)},{stack(1)},&{stack(2)})) "
                               "__builtin_trap();")
            elif (playerdata_lists and "puzzle_random" in player_find_proof and token==0x06000e89
                  and ins["offset"]==0x92708):
                require(op=="call" and ins.get("bytes")=="287201000a" and types[-2:]==("value","value")
                        and isinstance(operand,dict) and
                        tuple(operand.get(k) for k in ("kind","table","rid","symbol",
                            "signature_hex","scope_assembly","scope_public_key_token"))==
                        ("metadata_token","MemberRef",0x172,"UnityEngine.Random::Range","0002080808",
                         "UnityEngine.CoreModule",""),"unverified original PlayerData puzzle RNG call")
                drops,adds,required,pushed=2,1,("value","value"),("value",)
                statement=(f"{{ u32 draw; if (cup_u_playerdata_puzzle_random_range({stack(2)},{stack(1)},&draw)!=1)"
                           f" __builtin_trap(); {stack(2)}=draw; }}")
            elif (playerdata_lists and "puzzle_layout" in player_find_proof and token==0x06000e89
                  and "puzzle_array" in player_find_proof["playerdata_lists"]
                  and ins["offset"] in PLAYERDATA_PUZZLE_ARRAY):
                actor,puzzle="ref:0x0200040b","ref:0x02e00007"
                require((op,ins.get("bytes"))==PLAYERDATA_PUZZLE_ARRAY[ins["offset"]],
                        "unverified original PlayerData puzzle array instruction")
                if op=="newarr":
                    require(i and items[i-1].get("opcode")=="ldc.i4.3" and types[-1:]==("value",)
                            and isinstance(operand,dict) and
                            tuple(operand.get(k) for k in ("kind","table","rid","symbol"))==
                            ("metadata_token","TypeRef",0x90,"System.Int32"),
                            "unverified original PlayerData puzzle allocation")
                    drops,adds,required,pushed=1,1,("value",),(puzzle,)
                    dest=stack(1,puzzle)
                    statement=f"{dest}=cup_u_new_playerdata_puzzle({stack(1)}); if (!{dest}) __builtin_trap();"
                elif op in ("stfld","ldfld"):
                    require(isinstance(operand,dict) and
                            tuple(operand.get(k) for k in ("kind","table","rid","symbol","declaring_type_token"))==
                            ("metadata_token","Field",0x17cf,"PlayerData::curseCharmPuzzleOrder","0x0200040b"),
                            "unverified original PlayerData puzzle array field")
                    if op=="stfld":
                        require(types[-2:] in (("self",puzzle),(actor,puzzle)),"wrong puzzle field store stack")
                        obj="self" if types[-2]=="self" else stack(2,actor)
                        drops,required=2,types[-2:]
                        statement=f"if (!cup_u_write_playerdata_puzzle({obj},{stack(1,puzzle)})) __builtin_trap();"
                    else:
                        require(types[-1:] in (("self",),(actor,)),"wrong puzzle field load stack")
                        obj="self" if types[-1]=="self" else stack(1,actor)
                        drops,adds,required,pushed=1,1,types[-1:],(puzzle,)
                        statement=f"if (!cup_u_read_playerdata_puzzle({obj},&{stack(1,puzzle)})) __builtin_trap();"
                elif op=="stelem.i4":
                    require(types[-3:]==(puzzle,"value","value"),"wrong puzzle array store stack")
                    drops,required=3,types[-3:]
                    statement=(f"if (!cup_u_store_playerdata_puzzle_word({stack(3,puzzle)},{stack(2)},{stack(1)})) "
                               "__builtin_trap();")
                else:
                    require(types[-1:]==(puzzle,),"wrong puzzle length stack")
                    drops,adds,required,pushed=1,1,(puzzle,),("value",)
                    statement=f"if (!cup_u_playerdata_puzzle_length({stack(1,puzzle)},&{stack(1)})) __builtin_trap();"
            elif (player_find_proof and "puzzle_layout" in player_find_proof and token == 0x06000e88
                  and op=="ldfld" and ins["offset"] in (0x9266d,0x9267e)):
                actor="ref:0x0200040b"
                puzzle="ref:0x02e00007"
                require(height and types[-1]==actor and isinstance(operand,dict) and
                        (operand.get("kind"),operand.get("table"),operand.get("rid"),
                         operand.get("declaring_type_token"),operand.get("symbol")) ==
                        ("metadata_token","Field",0x17cf,"0x0200040b","PlayerData::curseCharmPuzzleOrder"),
                        "unverified exact PlayerData puzzle field read")
                drops,adds=1,1
                required,pushed=(actor,),(puzzle,)
                statement=(f"if (!cup_u_read_playerdata_puzzle({stack(1,actor)}, &{stack(1,puzzle)})) "
                           "{ __builtin_trap(); }")
            elif (player_find_proof and "save_slot" in player_find_proof and token == 0x06000e88
                  and op in ("ldsfld", "ldlen", "newarr", "stsfld", "ldelem.ref", "stelem.ref")):
                shape=player_find_proof["save_slot"]
                site=ins["offset"]
                kind="ref:0x02d00003"
                if op in ("ldsfld","stsfld"):
                    keys=site in shape["key_array_reads"]
                    rid,symbol=(0x17b7,"SAVE_FILE_KEYS") if keys else (0x17be,"_saveFiles")
                    require(isinstance(operand,dict) and
                            (operand.get("kind"),operand.get("table"),operand.get("rid"),
                             operand.get("symbol"),operand.get("declaring_type_token")) ==
                            ("metadata_token","Field",rid,"PlayerData::"+symbol,"0x0200040b"),
                            "unverified PlayerData slot static field")
                    if op=="stsfld":
                        require(site==shape["save_files_publish"] and height and types[-1]==kind,
                                "PlayerData publish needs exact managed slot array")
                        drops,required=1,(kind,)
                        statement=(f"if (!cup_u_publish_save_slot_array({stack(1,kind)})) "
                                   "{ __builtin_trap(); }")
                    elif keys:
                        adds,pushed=1,("value",)
                        statement=(f"if (!cup_u_read_playerdata_static(1u, &{stack(0)})) "
                                   "{ __builtin_trap(); }")
                    else:
                        require(site in shape["save_files_reads"],"unverified PlayerData slot array load")
                        adds,pushed=1,(kind,)
                        statement=(f"if (!cup_u_read_save_slot_array(&{stack(0,kind)})) "
                                   "{ __builtin_trap(); }")
                elif op=="ldlen" and i>0 and items[i-1]["offset"] in shape["key_array_reads"]:
                    require(height and types[-1]=="value","verified original save key length needs its static read")
                elif op=="ldlen" and site==0x92623:
                    require(height and types[-1]==kind,"original save array length needs a checked array")
                    drops,adds=1,1
                    required,pushed=(kind,),("value",)
                    statement=(f"if (!cup_u_save_slot_array_length({stack(1,kind)}, &{stack(1)})) "
                               "{ __builtin_trap(); }")
                elif op=="ldlen" and site==0x92683 and "puzzle_layout" in player_find_proof:
                    puzzle="ref:0x02e00007"
                    require(height and types[-1]==puzzle,"original puzzle length needs the exact Int32 array")
                    drops,adds=1,1
                    required,pushed=(puzzle,),("value",)
                    statement=(f"if (!cup_u_playerdata_puzzle_length({stack(1,puzzle)}, &{stack(1)})) "
                               "{ __builtin_trap(); }")
                elif op=="newarr":
                    require(site==shape["new_typed_array"] and height and types[-1]=="value" and
                            isinstance(operand,dict) and
                            (operand.get("kind"),operand.get("table"),operand.get("rid"),operand.get("symbol")) ==
                            ("metadata_token","TypeDef",0x40b,"PlayerData"),
                            "unverified original PlayerData array allocation")
                    drops,adds=1,1
                    required,pushed=("value",),(kind,)
                    statement=(f"{stack(1,kind)}=cup_u_new_save_slot_array({stack(1)}); "
                               f"if (!{stack(1,kind)}) {{ __builtin_trap(); }}")
                elif op=="ldelem.ref":
                    actor="ref:0x0200040b"
                    require(site in (0x9266c,0x9267d,0x92690,0x9269c) and height>=2 and
                            types[-2:]==(kind,"value"),"original save slot read needs its checked array")
                    drops,adds=2,1
                    required,pushed=(kind,"value"),(actor,)
                    statement=(f"if (!cup_u_load_save_slot({stack(2,kind)}, {stack(1)}, &{stack(2,actor)})) "
                               "{ __builtin_trap(); }")
                elif op=="stelem.ref":
                    actor="ref:0x0200040b"
                    require(site==shape.get("install_element") and height>=3 and
                            types[-3:]==(kind,"value",actor),"original save slot store needs exact PlayerData")
                    drops,required=3,(kind,"value",actor)
                    statement=(f"if (!cup_u_store_save_slot({stack(3,kind)}, {stack(2)}, {stack(1,actor)})) "
                               "{ __builtin_trap(); }")
                else:
                    require(False,"unimplemented original PlayerData puzzle array length")
            elif (player_find_proof and "save_index" in player_find_proof and token == 0x06000e83
                  and op in ("ldsfld", "ldlen", "call")):
                # The exact adjacent readonly key-array read and ldlen are
                # represented as a checked length, not a manufactured array.
                if op == "ldsfld":
                    adds, pushed = 1, ("value",)
                    slot = 0 if i == 0 else 1
                    statement = (f"if (!cup_u_read_playerdata_static({slot}u, &{stack(0)})) "
                                 "{ __builtin_trap(); }")
                elif op == "ldlen":
                    require(height and types[-1] == "value", "verified key length requires the static read")
                else:
                    drops, adds = 3, 1
                    required, pushed = ("value",)*3, ("value",)
                    x, low, high = stack(3), stack(2), stack(1)
                    statement = (f"if (({x} ^ 0x80000000u) < ({low} ^ 0x80000000u)) {x} = {low}; "
                                 f"else if (({x} ^ 0x80000000u) > ({high} ^ 0x80000000u)) {x} = {high};")
            elif (player_find_proof and "level_current" in player_find_proof and
                  (token,op) in ((0x06001269,"ldsfld"),(0x0600126a,"stsfld"))):
                reading=op=="ldsfld"
                level="0x02000491"
                kind="ref:"+level
                name="get_Current" if reading else "set_Current"
                sig="0000129244" if reading else "000101129244"
                require(record.get("assembly")=="Assembly-CSharp.dll" and
                        (own_token,record.get("type"),record.get("name"),record.get("signature_hex"))==
                        (level,"Level",name,sig) and isinstance(operand,dict) and
                        (operand.get("kind"),operand.get("table"),operand.get("rid"),
                         operand.get("declaring_type_token"),operand.get("symbol"))==
                        ("metadata_token","Field",0x1bda,level,"Level::<Current>k__BackingField"),
                        "unverified original Level.Current accessor")
                lookup_types.add(level)
                if reading:
                    adds,pushed=1,(kind,)
                    statement=(f"if (!cup_u_read_level_current(cup_match_02000491, &{stack(0,kind)})) "
                               "{ __builtin_trap(); }")
                else:
                    require(height and types[-1]==kind,"Level.Current setter requires managed Level")
                    drops,required=1,(kind,)
                    statement=(f"if (!cup_u_write_level_current({stack(1,kind)}, cup_match_02000491)) "
                               "{ __builtin_trap(); }")
            elif fixed_time and op == "ldsfld":
                owner, field = fixed_time
                require(isinstance(operand, dict) and operand.get("kind") == "metadata_token"
                        and operand.get("table") == "Field" and type(operand.get("rid")) is int
                        and operand["rid"] == (int(field, 16) & 0xffffff)
                        and operand.get("declaring_type_token") == owner and own_token == owner
                        and record.get("type") == "CupheadTime" and record.get("name") == "get_GlobalSpeed",
                        "unbound static field; only the audited CupheadTime.globalSpeed read is supported")
                adds, pushed = 1, ("float",)
                statement = f"{stack(0, 'float')} = cup_rt_read_global_speed();"
            elif fixed_time and op == "call" and unity_fixed_delta_time(operand):
                require(own_token == fixed_time[0] and record.get("type") == "CupheadTime"
                        and record.get("name") == "get_FixedDelta",
                        "Unity fixed timestep is only bound at the audited CupheadTime getter")
                adds, pushed = 1, ("float",)
                statement = f"{stack(0, 'float')} = cup_u_read_fixed_delta_time();"
            elif op == "ldflda" and raycast_geometry and (token in RAYCAST_GEOMETRY or token == 0x06003dae):
                motor_hit = token == 0x06003dae
                parent_type = RAYCAST_MOTOR_HIT if motor_hit else RAYCAST_COLLIDER_PROPS
                parent_name = "Hit" if motor_hit else "ColliderProperties"
                method_owner = (("0x02000a1f","LevelPlayerMotor","HandleRaycasts") if motor_hit else
                                ("0x02000a19","LevelPlayerColliderManager",RAYCAST_GEOMETRY[token]))
                require(record.get("assembly") == "Assembly-CSharp.dll"
                        and (own_token,record.get("type"),record.get("name")) == method_owner
                        and height and types[-1] == "ref:" + parent_type and i+1 < len(items),
                        parent_name + " field address scope or receiver mismatch")
                component = unity_vector2_member(items[i+1].get("operand"))
                valid_members = ({"UnityEngine.Vector2::y"} if motor_hit else {"UnityEngine.Vector2::x","UnityEngine.Vector2::y"})
                exact_fields = ({(0x4545,"Hit::pos")} if motor_hit else
                                {(0x449e,"ColliderProperties::center"),(0x449f,"ColliderProperties::size")})
                require(items[i+1].get("opcode") == "ldfld" and component in valid_members
                        and isinstance(operand,dict) and (operand.get("rid"),operand.get("symbol")) in exact_fields
                        and operand.get("declaring_type_token") == parent_type,
                        "only the immediately read exact " + (parent_name + ".pos.y" if motor_hit else
                                                               parent_name + ".center/size") + " is supported")
                offset,width,marker = field_layout(parent_name,parent_type,operand,fields,
                    enum32,ref_types,True,value_types,closed_lists,externals,array_types)
                require(marker == "val:" + vector2_math and width == 8, parent_name + " vector field ABI mismatch")
                size = fields[f"0x04{operand['rid']:06x}"]["object_size"]
                obj = stack(1,types[-1])
                offset += 4 if component.endswith("::y") else 0
                expr = " | ".join(f"((u32){obj}[{offset+n}] << {8*n})" for n in range(4))
                drops = adds = 1
                required,pushed = (types[-1],),("collider-projection",)
                # This fusion never publishes an interior native address.
                # Preserve the source binary32 word; no finite-Q narrowing
                # or physics semantics belongs in the managed field read.
                statement = (f"if (!cup_rt_matches_payload({obj}, {parent_type}u, {size}u)) "
                             f"{{ __builtin_trap(); }} {stack(1,'float')} = cup_f32({expr});")
            elif op == "ldfld" and height and types[-1] == "collider-projection":
                drops = adds = 1
                required,pushed = ("collider-projection",),("float",)
            elif persistent_awake and token==0x06000d96 and ins["offset"] in (0x8c96f,0x8c981,0x8c990,0x8c995):
                kind="ref:0x01000012"
                string="ref:"+MANAGED_STRING_TAG
                site=ins["offset"]
                if site==0x8c96f:
                    drops,required=1,(kind,)
                    statement=(f"if (!cup_u_schedule_gameobject_destroy_zero_delay({stack(1,kind)})) "
                               "{ __builtin_trap(); }")
                else:
                    require(ref_types.get(MANAGED_STRING_TAG)=="System.String",
                            "original Cuphead owner name requires checked managed strings")
                    if site==0x8c981:
                        drops,adds,required,pushed=1,1,(kind,),(string,)
                        statement=(f"if (!cup_u_read_boot_owner_name({stack(1,kind)},&{stack(1,string)})) "
                                   "{ __builtin_trap(); }")
                    elif site==0x8c990:
                        drops,adds,required,pushed=3,1,(string,string,string),(string,)
                        statement=(f"if (!cup_u_replace_death_effect_clone_suffix({stack(3,string)},"
                                   f"{stack(2,string)},{stack(1,string)},&{stack(3,string)})) __builtin_trap();")
                    else:
                        drops,required=2,(kind,string)
                        statement=(f"if (!cup_u_set_boot_owner_name({stack(2,kind)},{stack(1,string)})) "
                                   "{ __builtin_trap(); }")
            elif op=="call" and ins["offset"] in persistent_awake:
                kind="ref:0x01000012"
                if persistent_awake[ins["offset"]]==0x0a00015c:
                    drops,adds,required,pushed=1,1,("self",),(kind,)
                    statement=(f"if (!cup_u_read_component_gameobject(self,&{stack(1,kind)})) "
                               "{ __builtin_trap(); }")
                else:
                    drops,required=1,(kind,)
                    statement=(f"if (!cup_u_scene_membership_mark_persistent(cup_rt_generation(),{stack(1,kind)})) "
                               "{ __builtin_trap(); }")
            elif op=="callvirt" and ins["offset"] in boot_activate_go:
                kind="ref:0x01000012"
                tag=f"0x{boot_activate_go[ins['offset']]:08x}"
                component="ref:"+tag
                drops,adds,required,pushed=1,1,(component,),(kind,)
                src=stack(1,component)
                statement=(f"if (!cup_u_is_registered_component({src},{tag}u) || "
                           f"!cup_u_read_component_gameobject({src},&{stack(1,kind)})) "
                           "{ __builtin_trap(); }")
            elif op=="callvirt" and ins["offset"] in boot_activate_set:
                kind="ref:0x01000012"
                drops,required=2,(kind,"value")
                statement=(f"if (!cup_u_set_gameobject_active_scoped({stack(2,kind)},{stack(1)})) "
                           "{ __builtin_trap(); }")
            elif boot_resource and op=="call" and ins["offset"] in (0x8c87d,0x8c882):
                kind="ref:0x020003ed"
                load=ins["offset"]==0x8c87d
                source="ref:"+MANAGED_STRING_TAG if load else kind
                drops,adds,required,pushed=1,1,(source,),(kind,)
                service="cup_u_boot_resource_load" if load else "cup_u_boot_resource_instantiate"
                statement=(f"if (!{service}({stack(1,source)},&{stack(1,kind)})) "
                           "{ __builtin_trap(); }")
            elif first_awake and op=="call" and ins["offset"]==0x8ca4c:
                drops,required=1,("value",)
                statement=f"if (!cup_u_first_awake_request_frame_rate({stack(1)})) {{ __builtin_trap(); }}"
            elif ins["offset"] in boot_statics and op in ("ldsfld","stsfld"):
                field,_=boot_statics[ins["offset"]]
                singleton=field==0x0400170a
                kind="ref:0x020003ed" if singleton else "value"
                if op=="ldsfld":
                    adds,pushed=1,(kind,)
                    dest=stack(0,kind)
                    call=(f"cup_u_boot_read_current(&{dest})" if singleton else
                          f"cup_u_boot_read_flag(0x{field:08x}u,&{dest})")
                else:
                    drops,required=1,(kind,)
                    source="0" if singleton and height and types[-1]=="null" else stack(1,kind)
                    call=(f"cup_u_boot_store_current({source})" if singleton else
                          f"cup_u_boot_store_flag(0x{ins['offset']:x}u,{source})")
                statement=f"if (!{call}) {{ __builtin_trap(); }}"
            elif op=="stsfld" and ins["offset"] in dlc_writes:
                kind="ref:"+MANAGED_STRING_TAG
                drops,required=1,(kind,)
                field=dlc_writes[ins["offset"]]
                statement=f"if (!cup_u_dlc_store(0x{field:08x}u,{stack(1,kind)})) {{ __builtin_trap(); }}"
            elif op=="ldsfld" and ins["offset"] in dlc_reads:
                kind="ref:"+MANAGED_STRING_TAG
                adds,pushed=1,(kind,)
                field=dlc_reads[ins["offset"]]
                guard=""
                if dlc["before_field_init"]:
                    dependencies.add(0x06003a6c)
                    guard="if (!cup_u_dlc_ensure(cup_aot_06003a6c)) { __builtin_trap(); } "
                statement=guard+f"if (!cup_u_dlc_read(0x{field:08x}u,&{stack(0,kind)})) {{ __builtin_trap(); }}"
            elif triggers_cctor and op=="stsfld":
                drops,required=1,("value",)
                statement=(f"if (!cup_u_triggers_store(0x{ins['offset']:x}u,{stack(1)})) "
                           "{ __builtin_trap(); }")
            elif op=="ldsfld" and ins["offset"] in triggers_reads:
                adds,pushed=1,("value",)
                field=triggers_reads[ins["offset"]]
                guard=""
                if triggers["before_field_init"]:
                    dependencies.add(0x06003a6d)
                    guard="if (!cup_u_triggers_ensure(cup_aot_06003a6d)) { __builtin_trap(); } "
                statement=(guard+f"if (!cup_u_triggers_read(0x{field:08x}u,&{stack(0)})) "
                                 "{ __builtin_trap(); }")
            elif dice_palace_cctor and op=="newarr":
                kind="ref:0x02e00007"
                drops,adds,required,pushed=1,1,("value",),(kind,)
                dest=stack(1,kind)
                statement=(f"{dest}=cup_u_dice_palace_new_hearts({stack(1)}); "
                           f"if (!{dest}) {{ __builtin_trap(); }}")
            elif dice_palace_cctor and op=="stsfld":
                kind="ref:0x02e00007" if ins["offset"]==0x10b632 else "value"
                drops,required=1,(kind,)
                if kind=="value":
                    call=f"cup_u_dice_palace_static_store(cup_rt_generation(),0x{ins['offset']:x}u,{stack(1)})"
                else:
                    call=f"cup_u_dice_palace_publish_hearts({stack(1,kind)})"
                statement=f"if (!{call}) {{ __builtin_trap(); }}"
            elif op=="ldsfld" and ins["offset"] in dice_palace_reads:
                field=dice_palace_reads[ins["offset"]]
                adds,pushed=1,("value",)
                guard=""
                if player_find_proof["dice_palace_statics"]["before_field_init"]:
                    dependencies.add(0x06001d5f)
                    guard="if (!cup_u_dice_palace_static_ensure(cup_aot_06001d5f)) { __builtin_trap(); } "
                statement=guard+f"if (!cup_u_dice_palace_static_read(0x{field:08x}u,&{stack(0)})) {{ __builtin_trap(); }}"
            elif op=="ldsfld" and ins["offset"] in history_reads:
                kind="ref:"+PLAYER_BOOL_ARRAY
                adds,pushed=1,(kind,)
                statement=f"if (!cup_u_read_player_was_chalice(&{stack(0,kind)})) {{ __builtin_trap(); }}"
            elif op=="stsfld" and ins["offset"]==history_store:
                kind="ref:"+PLAYER_BOOL_ARRAY
                require(types==(kind,),"original Chalice history allocation escaped its initializer")
                drops,required=1,(kind,)
                statement=f"if (!cup_u_publish_player_was_chalice({stack(1,kind)})) {{ __builtin_trap(); }}"
            elif op=="newarr" and (ins["offset"]==history_new or (player_arrays and ins["offset"] in
                    (*player_arrays["new_controller"],*player_arrays["new_bool"]))):
                require(height and types[-1]=="value","original array creation needs Int32 length")
                is_bool=ins["offset"]==history_new or ins["offset"] in player_arrays["new_bool"]
                require(isinstance(operand,dict) and operand.get("kind")=="metadata_token" and
                        ((is_bool and operand.get("table")=="TypeRef" and operand.get("symbol")=="System.Boolean")
                         or (not is_bool and operand.get("table")=="TypeDef"
                             and operand.get("rid")==int(PLAYER_FIND_ELEMENT,16)&0xffffff)),
                        "original newarr does not name the proved CLR element type")
                kind="ref:"+(PLAYER_BOOL_ARRAY if is_bool else PLAYER_FIND_ARRAY)
                drops,adds=1,1
                required,pushed=("value",),(kind,)
                count,dest=stack(1),stack(1,kind)
                make=(f"cup_rt_new_cli_byte_array({PLAYER_BOOL_ARRAY}u,{count})" if is_bool else
                      f"cup_rt_new_mapped_array({PLAYER_FIND_ARRAY}u,{count},4u,0u)")
                statement=f"{dest}={make}; if (!{dest}) {{ __builtin_trap(); }}"
            elif op=="stelem.ref" and player_arrays and ins.get("offset") in player_arrays["stelem.ref"]:
                kind="ref:"+PLAYER_FIND_ARRAY
                require(height>=3 and types[-3:-1]==(kind,"value")
                        and types[-1] in {"ref:"+PLAYER_FIND_ELEMENT,"null"},
                        "original stelem.ref requires typed controller array and controller reference")
                drops,required=3,types[-3:]
                lookup_types.add(PLAYER_FIND_ELEMENT)
                base,index,value=stack(3,kind),stack(2),stack(1,types[-1])
                statement=(f"{{ unsigned char *slot=cup_rt_checked_mapped_element({base},{PLAYER_FIND_ARRAY}u,{index},4u,0u); "
                           f"unsigned char *obj={value}; u32 tag=obj ? cup_rt_typeof(obj) : {PLAYER_FIND_ELEMENT}u; "
                           f"if (!slot || !cup_match_{PLAYER_FIND_ELEMENT[2:]}(tag) || !cup_rt_store_ref(slot,obj,tag)) "
                           "{ __builtin_trap(); } }")
            elif op=="stelem.i1" and ((ins["offset"],op) in history_ops or
                                     (player_arrays and ins["offset"] in player_arrays["stelem.i1"])):
                kind="ref:"+PLAYER_BOOL_ARRAY
                require(height>=3 and types[-3:]==(kind,"value","value"),
                        "original stelem.i1 requires checked packed Boolean array and scalar value")
                drops,required=3,types[-3:]
                statement=(f"if (!cup_rt_store_cli_byte_element({stack(3,kind)},{PLAYER_BOOL_ARRAY}u,"
                           f"{stack(2)},{stack(1)})) {{ __builtin_trap(); }}")
            elif op in {"ldelem.i1","ldelem.u1"} and ((ins["offset"],op) in history_ops or
                                        (player_arrays and ins["offset"] in player_arrays[op])):
                kind="ref:"+PLAYER_BOOL_ARRAY
                require(height>=2 and types[-2:]==(kind,"value"),"original array read needs packed Boolean array and index")
                drops,adds=2,1
                required,pushed=(kind,"value"),("value",)
                dst=stack(2)
                statement=(f"if (!cup_rt_load_cli_byte_element({stack(2,kind)},{PLAYER_BOOL_ARRAY}u,"
                           f"{stack(1)},&{dst})) {{ __builtin_trap(); }}")
                if op=="ldelem.i1":
                    statement+=f" if ({dst} & 128u) {dst} |= 0xffffff00u;"
            elif op=="ldelem.ref" and player_find_array:
                kind="ref:"+PLAYER_FIND_ARRAY
                result="ref:"+PLAYER_FIND_ELEMENT
                require(height>=2 and types[-2:]==(kind,"value"),"original ldelem.ref needs the controller array")
                drops,adds=2,1
                required,pushed=(kind,"value"),(result,)
                lookup_types.add(PLAYER_FIND_ELEMENT)
                base,index=stack(2,kind),stack(1)
                dest=stack(2,result)
                statement=(f"{{ unsigned char *slot=cup_rt_checked_mapped_element({base}, {PLAYER_FIND_ARRAY}u, {index}, 4u, 0u); "
                           "if (!slot) { __builtin_trap(); } "
                           "u32 key=(u32)slot[0]|(u32)slot[1]<<8|(u32)slot[2]<<16|(u32)slot[3]<<24; "
                           "unsigned char *obj=(unsigned char *)(__UINTPTR_TYPE__)key; "
                           f"if (obj && !cup_match_{PLAYER_FIND_ELEMENT[2:]}(cup_rt_typeof(obj))) {{ __builtin_trap(); }} "
                           f"{dest}=obj; }}")
            elif op=="ldlen" and player_find_array:
                kind="ref:"+PLAYER_FIND_ARRAY
                require(height and types[-1]==kind,"original ldlen needs the controller array")
                drops,adds=1,1
                required,pushed=(kind,),("value",)
                statement=(f"if (!cup_rt_read_mapped_array_count({stack(1,kind)}, {PLAYER_FIND_ARRAY}u, 4u, 0u,"
                           f" &{stack(1)})) {{ __builtin_trap(); }}")
            elif op == "ldelema" and hit_access:
                hit = hit_access["hit"]
                require(exact_hit_typeref(operand, hit), "ldelema requires the exact audited RaycastHit2D TypeRef")
                tag = array_types[hit]["tag"]
                require(height >= 2 and types[-2:] == ("ref:" + tag, "value"),
                        "ldelema requires the mapped RaycastHit2D array and int32 index")
                kind = "hitaddr:" + hit
                drops, adds = 2, 1
                required, pushed = types[-2:], (kind,)
                array, index, dest = stack(2, types[-2]), stack(1), stack(2, kind)
                statement = (f"{dest} = cup_rt_checked_mapped_element({array}, {tag}u, {index}, 36u, 32u); "
                             f"if (!{dest}) {{ __builtin_trap(); }}")
            elif op == "ldobj" and hit_access and height and is_hit_address(types[-1]):
                hit = hit_access["hit"]
                require(exact_hit_typeref(operand, hit) and types[-1] == "hitaddr:" + hit
                        and i + 1 < len(items) and re.fullmatch(r"stloc(?:\.[0-3s])?", items[i+1]["opcode"]),
                        "RaycastHit2D copy requires matching ldobj and immediate typed stloc")
                kind = "val:" + hit
                drops = adds = 1
                required, pushed = (types[-1],), (kind,)
                addr, dest = stack(1, types[-1]), stack(1, kind)
                words = [" | ".join(f"((u32){addr}[{4*j+k}] << {8*k})" for k in range(4))
                         for j in range(9)]
                statement = " ".join(f"{dest}.w[{j}] = {expr};" for j, expr in enumerate(words))
            elif op == "ldobj" and core_quat.get("euler_native"):
                require(record.get("name") == "get_eulerAngles" and own_token == core_quat["quat"]
                        and height and types[-1] == "self" and isinstance(operand, dict)
                        and operand.get("kind") == "metadata_token" and operand.get("table") == "TypeDef"
                        and operand.get("symbol") == "UnityEngine.Quaternion"
                        and operand.get("rid") == (int(own_token, 16) & 0xffffff),
                        "Euler getter may only copy its verified Quaternion self")
                kind = "val:" + own_token
                drops = adds = 1
                required, pushed = ("self",), (kind,)
                dest = stack(1, kind)
                words = [" | ".join(f"((u32)self[{j*4+k}] << {8*k})" for k in range(4))
                         for j in range(4)]
                statement = " ".join(f"{dest}.w[{j}] = {value};" for j, value in enumerate(words))
            elif op == "ldfld" and camera and camera[0] == "component":
                require(height and is_borrow(types[-1]), "camera component requires an addressed local")
                place, index, owner = borrow_parts(types[-1])
                require(place == "local" and owner == camera[1], "camera component requires its exact audited local")
                reads[i] = index
                drops = adds = 1
                required, pushed = (types[-1],), ("float",)
                statement = f"{stack(1, 'float')} = cup_f32(local_{index}.w[{camera[2]}]);"
            elif op in {"ldfld", "stfld"} and member in {"UnityEngine.Vector2::x", "UnityEngine.Vector2::y"}:
                depth = 1 if op == "ldfld" else 2
                require(height >= depth and is_borrow(types[-depth]),
                        "Vector2 component requires an addressed value")
                place, index, owner = borrow_parts(types[-depth])
                require(place == "local" and owner == vector2_math,
                        "Vector2 component requires a verified local")
                reads[i] = index
                word = 0 if member.endswith("::x") else 1
                local = f"local_{index}.w[{word}]"
                if op == "ldfld":
                    drops = adds = 1
                    required, pushed = (types[-1],), ("float",)
                    statement = f"{stack(1, 'float')} = cup_f32({local});"
                else:
                    drops, required = 2, (types[-2], "float")
                    statement = f"{local} = cup_u32({stack(1, 'float')});"
            elif map_ctor and op=="stfld" and ins["offset"]==0x94e4a:
                kind="ref:"+MAP_PROGRESS_LIST_TAG
                require(height>=2 and types[-2:]==("self",kind) and isinstance(operand,dict)
                        and tuple(operand.get(k) for k in ("kind","table","rid","declaring_type_token","symbol"))==
                        ("metadata_token","Field",0x1822,MAP_PROGRESS_OWNER,"MapDataManager::mapData"),
                        "unverified original map progression list store")
                drops,required=2,("self",kind)
                statement=(f"{{ u32 bytes; if (!cup_rt_read_payload_size(self,{MAP_PROGRESS_OWNER}u,&bytes) "
                           f"|| bytes!=8u || !cup_rt_store_ref(self+4u,{stack(1,kind)},{MAP_PROGRESS_LIST_TAG}u)) "
                           "__builtin_trap(); }")
            elif (inventory_ctor and ((op=="stfld" and ins["offset"] in INVENTORY_LIST_FIELDS) or
                                      (op=="ldfld" and ins["offset"] in (0x9451b,0x9452b)))):
                row=(INVENTORY_LIST_FIELDS[ins["offset"]] if op=="stfld" else INVENTORY_LISTS[0])
                _,_,_,_,rid,label,offset,tag,_=row
                obj,kind="self","ref:"+tag
                instruction=(b"\x7d" if op=="stfld" else b"\x7b")+(0x04000000|rid).to_bytes(4,"little")
                expect=(obj,kind) if op=="stfld" else (obj,)
                require(len(types)>=len(expect) and types[-len(expect):]==expect and
                        ins.get("opcode")==op and ins.get("bytes")==instruction.hex() and isinstance(operand,dict)
                        and tuple(operand.get(k) for k in ("kind","table","rid","declaring_type_token","symbol"))==
                        ("metadata_token","Field",rid,"0x02000411","PlayerInventory::"+label),
                        "unverified original inventory exact list field")
                drops,required=len(expect),expect
                guard="u32 bytes; if (!cup_rt_read_payload_size(self, 0x02000411u, &bytes) || bytes!=20u) __builtin_trap();"
                if op=="stfld":
                    statement=(f"{{ {guard} if (!cup_rt_store_ref(self+{offset}u,{stack(1,kind)},{tag}u)) "
                               "__builtin_trap(); }")
                else:
                    adds,pushed=1,(kind,)
                    word=" | ".join(f"((u32)self[{offset+byte}u] << {8*byte})" for byte in range(4))
                    statement=(f"{{ {guard} {stack(1,kind)}=cup_ref({word}); "
                               f"if (cup_rt_typeof({stack(1,kind)})!={tag}u) __builtin_trap(); }}")
            elif (playerdata_lists and token==0x06000e82 and op=="stfld" and ins["offset"]==0x9252a):
                kind="ref:"+PLAYERDATA_ZONE_LIST
                binding=fields["0x040017d2"]
                require(ins.get("bytes")=="7dd2170004" and height>=2 and types[-2:]==("self",kind)
                        and isinstance(operand,dict) and
                        (operand.get("kind"),operand.get("table"),operand.get("rid"),operand.get("declaring_type_token"),
                         operand.get("symbol"))==
                        ("metadata_token","Field",0x17d2,"0x0200040b","PlayerData::usedChessBossZones"),
                        "unverified original PlayerData Zone list field store")
                drops,required=2,("self",kind)
                statement=(f"{{ u32 bytes; if (!cup_rt_read_payload_size({stack(2,'self')}, 0x0200040bu, &bytes) "
                           f"|| bytes!=104u || !cup_rt_store_ref({stack(2,'self')} + {binding['offset']}u, "
                           f"{stack(1,kind)}, {PLAYERDATA_ZONE_LIST}u)) {{ __builtin_trap(); }} }}")
            elif op in {"ldfld", "stfld"}:
                obj_depth = 1 if op == "ldfld" else 2
                require(height >= obj_depth, "evaluation stack underflow")
                objkind = types[-obj_depth]
                borrowed = is_borrow(objkind)
                scoped_store = (borrowed and op == "stfld" and core_quat
                    and borrow_parts(objkind)[2] == core_quat["vec"] and
                    ((borrow_parts(objkind)[0] == "local" and record.get("init_locals") is True)
                     or (core_quat.get("euler_native") and borrow_parts(objkind)[0] == "arg"
                         and record.get("name") == "Internal_MakePositive")))
                require(objkind == "self" or is_ref(objkind) or (borrowed and op == "ldfld") or scoped_store,
                        "field access requires a typed receiver")
                owner_token = (borrow_parts(objkind)[2] if borrowed else own_token if objkind == "self"
                               else objkind[4:])
                if borrowed:
                    place, index, _ = borrow_parts(objkind)
                    if place == "local":
                        reads[i] = index
                    require(isinstance(operand, dict) and operand.get("declaring_type_token") == owner_token,
                            "borrowed value field must declare the same TypeDef")
                    rid = operand.get("rid")
                    bound = fields.get(f"0x{0x04000000 | rid:08x}") if type(rid) is int and 0 < rid <= 0xffffff else None
                    require(bound is not None and bound.get("owner_token") == owner_token,
                            "borrowed value field requires an audited owner layout")
                    owner_name = bound.get("owner")
                else:
                    owner_name = record.get("type") if objkind == "self" else ref_types[owner_token]
                dict_field = (((bounds and op == "ldfld") or (bounds_ctor and op == "stfld")) and objkind == "self"
                              and isinstance(operand, dict) and operand.get("symbol") == "Bounds::colliders")
                setup_dict_field = setup_add is not None and i == setup_add-3 and op == "ldfld"
                if setup_dict_field:
                    require(objkind == "ref:" + BOUNDS_ABI["owner"],
                            "Bounds side map read requires a typed Bounds reference")
                offset, width, marker = field_layout(owner_name, owner_token, operand, fields, enum32, ref_types, borrowed or is_ref(objkind), value_types, closed_lists, externals, array_types, bounds_dict=dict_field or setup_dict_field, ground_action_proof=ground_action_proof, player_arrays=player_arrays, chalice_field=chalice_field)
                kind = marker if is_ref(marker) else value_kind(marker)
                if borrowed:
                    require(kind in ("value", "float") or is_value(kind), "value borrow cannot read a reference field")
                if scoped_store:
                    require(kind == "float" and width == 4, "CoreModule Vector3 stores require one binary32 slot")
                obj = stack(obj_depth, objkind)
                guard = f"if (!{obj}) __builtin_trap();\n    " if is_ref(objkind) else ""
                if setup_dict_field:
                    size = fields["0x04001c3c"]["object_size"]
                    guard = f"if (!cup_rt_matches_payload({obj}, {BOUNDS_ABI['owner']}u, {size}u)) {{ __builtin_trap(); }} "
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
                    if dict_field:
                        require(arena_ref_writes and kind == "ref:" + BOUNDS_ABI["tag"],
                                "Bounds dictionary store needs the scoped arena ABI")
                        statement = f"if (!cup_rt_store_ref({slot}, {stack(1, types[-1])}, {BOUNDS_ABI['tag']}u)) {{ __builtin_trap(); }}"
                    elif is_ref(kind) and (external_class := externals.get(kind[4:])) in UNITY_COMPONENT_TAGS:
                        require(arena_ref_writes and unity_registry, "Unity component stores require native runtime")
                        ref_expr = stack(1, types[-1])
                        tag = UNITY_COMPONENT_TAGS[external_class]
                        if external_class == "UnityEngine.Collider2D":
                            statement = f"{guard}cup_store_collider2d({slot}, {ref_expr});"
                        else:
                            statement = f"{guard}if (!cup_rt_store_ref({slot}, {ref_expr}, {tag})) __builtin_trap();"
                    elif (scoped_raycast_owner_math and kind=="ref:0x01000012"
                            and owner_token==RAYCAST_MOTOR_HIT and isinstance(operand,dict)
                            and operand.get("rid")==0x4546 and operand.get("symbol")=="Hit::gameObject"
                            and operand.get("declaring_type_token")==RAYCAST_MOTOR_HIT):
                        require(arena_ref_writes and objkind == "ref:"+RAYCAST_MOTOR_HIT,
                                "original Hit GameObject store requires checked arena reference writes")
                        size = fields["0x04004546"]["object_size"]
                        expr = stack(1,types[-1])
                        statement = (f"if (!cup_rt_matches_payload({obj}, {RAYCAST_MOTOR_HIT}u, {size}u) "
                                     f"|| !cup_rt_store_ref({slot}, {expr}, 0x02fffff9u)) {{ __builtin_trap(); }}")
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
                require(height >= 1 and types[-1] == "value",
                        "conv.r4 requires a signed-interpreted int32 stack operand")
                drops = adds = 1
                required, pushed = ("value",), ("float",)
                statement = f"{stack(1, 'float')} = cup_i32_to_f32({stack(1)});"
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
            elif op == "div" and height >= 2 and types[-2:] == ("float", "float"):
                drops, adds = 2, 1
                required, pushed = ("float", "float"), ("float",)
                lhs, rhs = stack(2, "float"), stack(1, "float")
                statement = f"{lhs} = {lhs} / {rhs};"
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
            elif op == "switch":
                require(height and types[-1] == "value", "switch requires an int32 selector")
                require(isinstance(operand, list) and len(operand) <= 4096, "invalid switch target table")
                destinations = []
                for entry in operand:
                    if isinstance(entry, str) and re.fullmatch(r"(?:0|[1-9][0-9]{0,9})", entry):
                        entry = int(entry)
                    require(type(entry) is int and entry in positions, "invalid switch target")
                    destinations.append(positions[entry])
                drops, required = 1, ("value",)
                successors = [i + 1, *destinations]
                switch_labels.update(destinations)
                cases = " ".join(f"case {case}u: goto L{dest};" for case, dest in enumerate(destinations))
                statement = f"switch ({stack(1)}) {{ {cases} default: break; }}"
            elif (op=="castclass" and token==0x06003b0f and player_find_proof
                  and player_find_proof.get("factory_retro_cast",{}).get("offset")==ins.get("offset")):
                origin,target_ref="0x02000491","0x02000251"
                require(record.get("assembly")=="Assembly-CSharp.dll" and
                        (own_token,record.get("type"),record.get("name"),record.get("signature_hex"))==
                        ("0x020009d2","AbstractPlayerController","Create","000312a74811ab20112d11ab40") and
                        isinstance(operand,dict) and
                        (operand.get("kind"),operand.get("table"),operand.get("rid"),operand.get("symbol"))==
                        ("metadata_token","TypeDef",0x251,"RetroArcadeLevel") and
                        height and types[-1]=="ref:"+origin,
                        "unverified original factory RetroArcadeLevel cast")
                old_kind,new_kind=types[-1],"ref:"+target_ref
                drops,adds,required,pushed=1,1,(old_kind,),(new_kind,)
                lookup_types.add(target_ref)
                # CLR null remains null; a bad non-null cast traps because CLR
                # InvalidCastException lowering is not implemented here.
                statement=(f"{{ unsigned char *out; if (!cup_u_checked_component_cast({stack(1, old_kind)}, "
                           f"cup_match_{target_ref[2:]}, &out)) {{ __builtin_trap(); }} "
                           f"{stack(1, new_kind)}=out; }}")
            elif op == "isinst":
                require(height and (types[-1] in {"self", "null"} or is_ref(types[-1])), "isinst requires an object")
                require(isinstance(operand, dict) and operand.get("kind") == "metadata_token"
                        and operand.get("table") in {"TypeDef", "TypeRef"}, "isinst requires an audited class token")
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
                    external_class = externals.get(target_type)
                    tag = UNITY_COMPONENT_TAGS.get(external_class)
                    require(unity_registry and tag is not None, "unsupported external isinst class")
                    match = (f"cup_match_collider2d(cup_rt_typeof({obj}))"
                             if external_class == "UnityEngine.Collider2D" else f"cup_rt_typeof({obj}) == {tag}")
                    statement = f"{stack(1, kind)} = ({obj} && {match}) ? {obj} : 0;"
                else:
                    test_types.add(target_type)
                    statement = f"{stack(1, kind)} = cup_is_{target_type[2:]}({obj});"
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
            elif op == "newobj" and unity_registry and unity_layer_member(
                    operand, "UnityEngine.GameObject::.ctor", "2001010e"):
                require(height and types[-1] == "ref:" + MANAGED_STRING_TAG,
                        "GameObject(String) requires an exact managed string")
                candidates = [token for token, name in externals.items() if name == "UnityEngine.GameObject"]
                require(len(candidates) == 1 and candidates[0] in ref_types,
                        "GameObject(String) requires one audited GameObject TypeRef")
                kind = "ref:" + candidates[0]
                drops = adds = 1
                required, pushed = (types[-1],), (kind,)
                dest = stack(1, kind)
                statement = (f"{dest} = cup_u_create_named_gameobject({stack(1, types[-1])}); "
                             f"if (!{dest}) {{ __builtin_trap(); }}")
            elif (coin_progress_binding is not None and token==COIN_PARENT_CTOR and op=="newobj"
                  and ins["offset"] in COIN_PARENT_SITES):
                coin_progress_site(record,ins,i,fields)
                require(height and types[-1]=="self","unverified original coin manager receiver stack")
                kind="ref:"+COIN_PROGRESS_OWNER
                adds,pushed=1,(kind,)
                dest=stack(0,kind)
                statement=f"{dest}=cup_new_private_original_coin_manager(); if (!{dest}) __builtin_trap();"
            elif (level_progress_binding is not None and token==COIN_PARENT_CTOR and op=="newobj"
                  and ins["offset"]==LEVEL_PARENT_SITE):
                level_progress_site(record,ins,i,fields)
                require(height and types[-1]=="self","unverified original level manager receiver stack")
                kind="ref:"+LEVEL_PROGRESS_OWNER
                adds,pushed=1,(kind,)
                dest=stack(0,kind)
                statement=f"{dest}=cup_new_private_original_level_manager(); if (!{dest}) __builtin_trap();"
            elif map_ctor and op=="newobj" and ins["offset"]==0x94e45:
                inventory_member_site(ins,operand,"newobj",0x693,".ctor","200001",MAP_PROGRESS_LIST_SPEC)
                kind="ref:"+MAP_PROGRESS_LIST_TAG
                adds,pushed=1,(kind,)
                dest=stack(0,kind)
                # CUP_PROGRESS_MAP_DATA is the independently typed arena kind 2.
                statement=f"{dest}=cup_progress_ref_list_create(2); if (!{dest}) __builtin_trap();"
            elif inventory_ctor and op=="newobj" and ins["offset"] in INVENTORY_LIST_CTORS:
                row=INVENTORY_LIST_CTORS[ins["offset"]]
                _,rid,_,spec,_,_,_,tag,helper=row
                inventory_member_site(ins,operand,"newobj",rid,".ctor","200001",spec)
                kind="ref:"+tag
                adds,pushed=1,(kind,)
                dest=stack(0,kind)
                statement=f"{dest}=cup_u_new_playerdata_{helper}_list(); if (!{dest}) {{ __builtin_trap(); }}"
            elif inventory_ctor and op=="callvirt" and ins["offset"] in INVENTORY_ADD_SITES:
                inventory_member_site(ins,operand,"callvirt",0x67d,"Add","2001011300",INVENTORY_LISTS[0][3])
                kind="ref:"+INVENTORY_LISTS[0][7]
                require(height>=2 and types[-2:]==(kind,"value"),"inventory Weapon Add needs its exact enum stack")
                drops,required=2,(kind,"value")
                statement=(f"if (!cup_u_playerdata_weapon_list_add({stack(2,kind)}, {stack(1)})) "
                           "{ __builtin_trap(); }")
            elif (playerdata_lists and token==0x06000e89 and op=="callvirt"
                  and ins["offset"] in PLAYERDATA_PUZZLE_LIST_CALLS):
                helper,depth,result=playerdata_puzzle_call(player_find_proof["playerdata_lists"],ins,operand)
                kind="ref:"+PLAYERDATA_INT32_LIST
                expected=(kind,)+( ("value",) if depth==2 else () )
                require(height>=depth and types[-depth:]==expected,
                        "unverified original PlayerData Int32 list evaluation stack")
                drops,required=depth,expected
                adds,pushed=(1,("value",)) if result else (0,())
                args=[stack(depth,kind)]
                if depth==2:
                    args.append(stack(1))
                if result:
                    args.append("&"+stack(depth,"value"))
                statement=(f"if (!cup_u_playerdata_int32_list_{helper}({', '.join(args)})) "
                           "{ __builtin_trap(); }")
            elif (playerdata_lists and op=="newobj" and token in PLAYERDATA_LIST_CTORS and
                  ins["offset"]==PLAYERDATA_LIST_CTORS[token][0]):
                tag,helper=playerdata_list_ctor_site(token,record,ins,operand)
                kind="ref:"+tag
                adds,pushed=1,(kind,)
                dest=stack(0,kind)
                statement=f"{dest} = cup_u_new_playerdata_{helper}_list(); if (!{dest}) {{ __builtin_trap(); }}"
            elif op == "newobj" and (list_binding := closed_list_ctor(operand, closed_lists)):
                token_ = list_binding["tag"]
                kind = "ref:" + token_
                adds, pushed = 1, (kind,)
                slot = stack(0, kind)
                allocate=("cup_transform_growth_create()" if token_==GROWING_TRANSFORM_LIST else
                          f"cup_ref_list_create({token_}u, {list_binding['capacity']}u)")
                statement = f"{slot} = {allocate}; if (!{slot}) {{ __builtin_trap(); }}"
            elif op == "newobj" and camera and camera[0] == "ctor":
                drops, adds = camera[2], 1
                kind = "val:" + camera[1]
                required, pushed = ("float",) * drops, (kind,)
                dest = stack(drops, kind)
                statement = " ".join(f"{dest}.w[{j}] = cup_u32({stack(drops-j, 'float')});"
                                     for j in range(drops))
            elif op == "newobj" and bounds_ctor and bounds_api == ".ctor":
                kind = "ref:" + BOUNDS_ABI["tag"]
                adds, pushed = 1, (kind,)
                dest = stack(0, kind)
                statement = f"{dest} = cup_rt_new_bounds_slots(); if (!{dest}) {{ __builtin_trap(); }}"
            elif op == "newobj" and core_rect and own_token == core_rect["rect"]:
                ctor = core_rect["ctor"]
                kind = "val:" + core_rect["vec"]
                require(record.get("name") == "get_center" and record.get("assembly") == "UnityEngine.CoreModule.dll"
                        and isinstance(operand, dict) and operand.get("kind") == "metadata_token"
                        and operand.get("table") == "MethodDef" and operand.get("rid") == (ctor & 0xffffff)
                        and operand.get("symbol") == "UnityEngine.Vector2::.ctor"
                        and get_sig(ctor) == ((0x0c, 0x0c), 1, True),
                        "Rect center requires the scoped Vector2(binary32,binary32) constructor")
                dependencies.add(ctor)
                drops, adds = 2, 1
                required, pushed = ("float", "float"), (kind,)
                dest = stack(2, kind)
                statement = f"{export_name(ctor)}((unsigned char *)&{dest}, {stack(2, 'float')}, {stack(1, 'float')});"
            elif op == "newobj" and member == "UnityEngine.Vector2::.ctor":
                drops, adds = 2, 1
                kind = "val:" + vector2_math
                required, pushed = ("float", "float"), (kind,)
                dest = stack(2, kind)
                statement = f"{dest}.w[0] = cup_u32({stack(2, 'float')}); {dest}.w[1] = cup_u32({stack(1, 'float')});"
            elif op == "newobj" and ascii_helper and scoped_mscorlib_member(
                    operand, "System.NullReferenceException::.ctor", "200001"):
                require(height == 0 and i+1 < len(items) and items[i+1]["opcode"] == "throw",
                        "only the immediately thrown null string exception is supported")
                adds, pushed = 1, ("bounded_nullref",)
            elif op == "throw" and ascii_helper and types == ("bounded_nullref",):
                # This subset has no exception dispatch. A null input is
                # rejected rather than pretending to return or unwind CLR.
                drops, required, successors = 1, ("bounded_nullref",), []
                statement = "__builtin_trap();"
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
            elif op == "call" and (hit_result := scoped_hit_getter(operand, hit_access)) is not None:
                require(height and is_borrow(types[-1]), "RaycastHit2D getter requires an addressed copied value")
                place, index, owner = borrow_parts(types[-1])
                require(owner == hit_access["hit"], "RaycastHit2D getter receiver has the wrong audited value type")
                if place == "local":
                    reads[i] = index
                value = f"local_{index}" if place == "local" else f"arg{index}"
                drops = adds = 1
                required, pushed = (types[-1],), (hit_result,)
                dest = stack(1, hit_result)
                if is_ref(hit_result):
                    # Retain actual raw identity. Unity Object comparison,
                    # not this value getter, decides destroyed-wrapper nullness.
                    statement = f"{dest} = cup_ref({value}.w[8]);"
                else:
                    statement = f"{dest}.w[0] = {value}.w[2]; {dest}.w[1] = {value}.w[3];"
            elif op == "call" and camera and camera[0] == "euler":
                require(height and is_borrow(types[-1]), "Euler getter requires an addressed Quaternion local")
                place, index, owner = borrow_parts(types[-1])
                require(place == "local" and owner == camera[1], "Euler getter local has wrong quaternion ABI")
                reads[i] = index
                drops = adds = 1
                vec = camera[2]
                required, pushed = (types[-1],), (vec,)
                statement = f"cup_u_quaternion_get_euler_angles({stack(1, vec)}.w, local_{index}.w);"
            elif (op == "call" and core_quat.get("euler_native") and isinstance(operand, dict)
                  and operand.get("kind") == "metadata_token" and operand.get("table") == "MethodDef"
                  and operand.get("rid") == (core_quat["euler_native"] & 0xffffff)):
                require(record.get("name") == "Internal_ToEulerRad" and height >= 2
                        and all(is_borrow(k) for k in types[-2:]), "Euler internal call requires two audited borrows")
                qplace, qind, qtok = borrow_parts(types[-2])
                vplace, vind, vtok = borrow_parts(types[-1])
                require(qplace == "arg" and qind == 0 and qtok == core_quat["quat"]
                        and vplace == "local" and vtok == core_quat["vec"],
                        "Euler internal call requires Quaternion input and Vector3 out local")
                drops = 2
                required = types[-2:]
                writes[i] = vind
                statement = f"if (!cup_u_quaternion_to_euler_rad(arg0.w, local_{vind}.w)) __builtin_trap();"
            elif op == "call" and camera and camera[0] == "rotate":
                drops, adds = 2, 1
                quat, vec = camera[1:]
                required, pushed = (quat, vec), (vec,)
                statement = (f"cup_u_quaternion_mul_vector3({stack(2, vec)}.w, "
                             f"{stack(2, quat)}.w, {stack(1, vec)}.w);")
            elif op == "call" and camera and camera[0] == "convert":
                drops = adds = 1
                src, dst = camera[1:]
                required, pushed = (src,), (dst,)
                a, b = stack(1, src), stack(1, dst)
                statement = f"{b}.w[0] = {a}.w[0]; {b}.w[1] = {a}.w[1];"
                if value_types[dst[4:]] == 12:
                    statement += f" {b}.w[2] = 0u;"
            elif op == "call" and member == "UnityEngine.Vector2::.ctor":
                require(height >= 3 and is_borrow(types[-3]), "Vector2 constructor requires an addressed local")
                place, index, owner = borrow_parts(types[-3])
                require(place == "local" and owner == vector2_math, "Vector2 constructor requires a verified local")
                drops, required = 3, (types[-3], "float", "float")
                writes[i] = index
                statement = (f"local_{index}.w[0] = cup_u32({stack(2, 'float')}); "
                             f"local_{index}.w[1] = cup_u32({stack(1, 'float')});")
            elif op == "call" and member == "UnityEngine.Vector2::get_magnitude":
                require(height and is_borrow(types[-1]), "Vector2 magnitude requires an addressed local")
                place, index, owner = borrow_parts(types[-1])
                require(place == "local" and owner == vector2_math, "Vector2 magnitude requires a verified local")
                reads[i] = index
                drops = adds = 1
                required, pushed = (types[-1],), ("float",)
                statement = f"{stack(1, 'float')} = cup_vector2_magnitude(local_{index}.w[0], local_{index}.w[1]);"
            elif op == "call" and member in {"UnityEngine.Mathf::Abs", "UnityEngine.Mathf::Sqrt"}:
                drops = adds = 1
                required = pushed = ("float",)
                f = stack(1, "float")
                # This Unity version's Mathf.Abs uses mscorlib's ordered
                # negative test; its Sqrt widens to double then narrows.
                statement = (f"{f} = ({f} < 0.0f) ? -{f} : {f};" if member.endswith("::Abs")
                             else f"{f} = cup_unity_sqrt({f});")
            elif op == "call" and raycast_geometry and raycast_vector2_addition(operand):
                kind = "val:" + vector2_math
                drops,adds,required,pushed = 2,1,(kind,kind),(kind,)
                left,right,dest = stack(2,kind),stack(1,kind),stack(2,kind)
                statement = " ".join(f"{dest}.w[{j}] = cup_u32(cup_f32({left}.w[{j}]) + cup_f32({right}.w[{j}]));"
                                     for j in raycast_geometry["addition"])
            elif op == "call" and raycast_geometry and (direction := raycast_vector2_direction(operand)) is not None:
                kind = "val:" + vector2_math
                adds,pushed = 1,(kind,)
                dest = stack(0,kind)
                statement = " ".join(f"{dest}.w[{j}] = 0x{w:08x}u;" for j,w in enumerate(raycast_geometry[direction]))
            elif op == "call" and (zero_type := unity_vector2_zero(operand, externals, value_types)):
                kind = "val:" + zero_type
                adds, pushed = 1, (kind,)
                statement = f"{stack(0, kind)} = ({ctype(kind)}){{0}};"
            elif unity_registry and op == "call" and unity_inequality(operand):
                def registered_class(kind):
                    if kind == "null":
                        return True
                    token_ = own_token if kind == "self" else kind[4:] if is_ref(kind) else None
                    # Class identity is checked here; native registry lookup
                    # still requires a real registered Unity wrapper. Arena
                    # delegates, strings and arrays never imply Unity objects.
                    return (token_ in ref_types and token_ != MANAGED_STRING_TAG and token_ not in value_types
                            and (not token_.startswith("0x01") or externals.get(token_) in
                                 {"UnityEngine.GameObject", *UNITY_COMPONENT_TAGS}))
                require(height >= 2 and all(registered_class(kind) for kind in types[-2:]),
                        "Unity Object inequality requires typed Unity wrappers or null")
                required = types[-2:]
                drops, adds = 2, 1
                left, right = stack(2, required[0]), stack(1, required[1])
                statement = f"{stack(2)} = !cup_u_equal({left}, {right});"
            elif (raycast_color_proof and token==0x06003dae and own_token=="0x02000a1f"
                  and record.get("assembly")=="Assembly-CSharp.dll" and record.get("type")=="LevelPlayerMotor"
                  and record.get("name")=="HandleRaycasts" and record.get("signature_hex")=="200001"
                  and op=="call" and unity_layer_member(operand,"UnityEngine.Color::get_red","00001165")
                  and operand.get("rid")==0x272):
                kind = "val:" + RAYCAST_COLOR
                adds, pushed = 1, (kind,)
                dst = stack(0,kind)
                statement = " ".join(f"{dst}.w[{i}] = 0x{word:08x}u;" for i,word in enumerate(raycast_color_proof))
            elif (raycast_debug_proof and token==0x06000f3a and own_token=="0x0200041f"
                  and record.get("assembly")=="Assembly-CSharp.dll" and record.get("type")=="Debug"
                  and record.get("name")=="DrawLine" and record.get("signature_hex")=="000301112111211165"
                  and op=="call" and unity_layer_member(operand,"UnityEngine.Debug::DrawLine","000301112111211165")
                  and operand.get("rid")==0x6b2):
                vec, color = "val:" + BOUNDS_ABI["vec3"], "val:" + RAYCAST_COLOR
                drops, required = 3, (vec,vec,color)
                duration, depth = raycast_debug_proof[-2:]
                statement = (f"if (!cup_u_debug_draw_line({stack(3,vec)}.w, {stack(2,vec)}.w, "
                             f"{stack(1,color)}.w, 0x{duration:08x}u, {depth}u)) {{ __builtin_trap(); }}")
            elif (player_input_awake_proof and token==PLAYER_INPUT_BASE_AWAKE and op=="call"
                  and ins.get("offset")==player_input_awake_proof[0]
                  and record.get("assembly")=="Assembly-CSharp.dll" and own_token=="0x0200035c"
                  and unity_layer_member(operand,"UnityEngine.MonoBehaviour::set_useGUILayout","20010102")
                  and operand.get("rid")==0x429):
                drops, required = 2, ("self","value")
                statement = (f"if (!cup_u_set_monobehaviour_use_gui_layout(self, {stack(1)})) "
                             "{ __builtin_trap(); }")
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
            elif (token in (0x06003dae,0x06003db0) and isinstance(operand,dict)
                  and operand.get("table") == "MethodSpec" and operand.get("rid") == RAYCAST_PLATFORM_SITE_RID):
                grounded = token==0x06003db0
                method_name, key = ("OnGrounded","grounded_offset") if grounded else ("HandleRaycasts","offset")
                require(op=="callvirt" and raycast_platform_proof and ins.get("offset")==raycast_platform_proof.get(key)
                        and record.get("assembly")=="Assembly-CSharp.dll" and own_token=="0x02000a1f"
                        and record.get("type")=="LevelPlayerMotor" and record.get("name")==method_name
                        and record.get("signature_hex")=="200001"
                        and raycast_platform_operand_matches(operand,raycast_platform_proof),
                        f"{method_name} MethodSpec 0x88 requires exact fresh original raw metadata proof")
                receiver,target = "ref:"+RAYCAST_PLATFORM_OWNER,raycast_platform_proof["target"]
                result_kind = "ref:"+target
                expected = (tuple(locals_)==(result_kind,) and grounded_platform_site(items,i)) if grounded else (
                    len(locals_)>21 and locals_[20]==receiver and locals_[21]==result_kind)
                require(height and types[-1]==receiver and expected,
                        "original platform lookup requires exact GameObject receiver and LevelPlatform local")
                lookup_types.add(target)
                drops = adds = 1
                required,pushed = (receiver,),(result_kind,)
                src,dst = stack(1,receiver),stack(1,result_kind)
                statement = (f"if (!cup_u_is_registered_gameobject({src}, 0x02fffff9u)) {{ __builtin_trap(); }} "
                             f"{dst} = cup_u_get_component({src}, cup_match_{target[2:]});")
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
            elif op == "call" and unity_registry and unity_layer_member(
                    operand, "UnityEngine.LayerMask::NameToLayer", "0001080e"):
                kind = "ref:" + MANAGED_STRING_TAG
                require(height and types[-1] == kind, "LayerMask.NameToLayer requires a verified managed string")
                drops = adds = 1
                required, pushed = (kind,), ("value",)
                statement = (f"if (!cup_u_name_to_layer({stack(1, kind)}, &{stack(1)})) "
                             "{ __builtin_trap(); }")
            elif op == "callvirt" and unity_registry and unity_layer_member(
                    operand, "UnityEngine.GameObject::set_tag", "2001010e"):
                require(height >= 2 and is_ref(types[-2]) and types[-1] == "ref:" + MANAGED_STRING_TAG
                        and externals.get(types[-2][4:]) == "UnityEngine.GameObject",
                        "GameObject.set_tag requires an exact managed GameObject and string")
                drops, required = 2, types[-2:]
                statement = (f"if (!cup_u_set_gameobject_tag({stack(2, types[-2])}, {stack(1, types[-1])})) "
                             "{ __builtin_trap(); }")
            elif op == "callvirt" and unity_registry and unity_layer_member(
                    operand, "UnityEngine.GameObject::set_layer", "20010108"):
                require(height >= 2 and is_ref(types[-2]) and types[-1] == "value"
                        and externals.get(types[-2][4:]) == "UnityEngine.GameObject",
                        "GameObject.set_layer requires an exact managed GameObject and int32 layer")
                drops, required = 2, types[-2:]
                statement = (f"if (!cup_u_set_gameobject_layer({stack(2, types[-2])}, {stack(1)})) "
                             "{ __builtin_trap(); }")
            elif op == "callvirt" and unity_registry and (added := unity_add_boundary_component(operand, externals)):
                target, native = added
                require(height and is_ref(types[-1]) and externals.get(types[-1][4:]) == "UnityEngine.GameObject"
                        and ref_types.get(target) == native,
                        "boundary AddComponent requires the exact GameObject and component TypeRefs")
                kind = "ref:" + target
                drops = adds = 1
                required, pushed = (types[-1],), (kind,)
                helper = "cup_u_add_box_collider_2d" if native == "UnityEngine.BoxCollider2D" else "cup_u_add_rigidbody_2d"
                dest = stack(1, kind)
                statement = (f"{dest} = {helper}({stack(1, types[-1])}); if (!{dest}) {{ __builtin_trap(); }}")
            elif op == "callvirt" and unity_registry and (setter := unity_boundary_value_setter(operand, externals)):
                owner, marker, helper = setter
                require(height >= 2 and is_ref(types[-2]) and externals.get(types[-2][4:]) == owner
                        and types[-1] == marker and (not is_value(marker) or value_types.get(marker[4:]) == 8),
                        "boundary property requires exact typed receiver and value")
                drops, required = 2, types[-2:]
                expr = stack(1, marker)
                if is_value(marker):
                    expr += ".w"
                elif marker == "float":
                    expr = f"cup_u32({expr})"
                statement = f"if (!{helper}({stack(2, types[-2])}, {expr})) {{ __builtin_trap(); }}"
            elif op in {"call", "callvirt"} and unity_registry and isinstance(operand, dict) and unity_layer_member(
                    operand, "UnityEngine.GameObject::get_transform", operand.get("signature_hex")):
                sig = bytes.fromhex(operand.get("signature_hex") or "")
                require(sig.startswith(b"\x20\x00\x12"), "GameObject.get_transform signature changed")
                target, end = class_token_at(sig, 3, allow_external=True)
                require(end == len(sig) and externals.get(target) == "UnityEngine.Transform" and target in ref_types,
                        "GameObject.get_transform requires the scoped Transform return type")
                require(height and is_ref(types[-1]) and externals.get(types[-1][4:]) == "UnityEngine.GameObject",
                        "GameObject.get_transform requires an exact scoped owner")
                drops = adds = 1
                required, pushed = (types[-1],), ("ref:" + target,)
                statement = (f"{stack(1, 'ref:' + target)} = cup_u_get_transform("
                             f"{stack(1, types[-1])}, {UNITY_COMPONENT_TAGS['UnityEngine.Transform']});")
            elif (op == "callvirt" and transform_parent_property and unity_registry
                  and (parent_type := unity_transform_parent_setter(operand, externals))):
                require(record.get("assembly") == "Assembly-CSharp.dll" and own_token == "0x02000491"
                        and record.get("type") == "Level" and LEVEL_PARENT_CALLERS.get(token) ==
                        (record.get("name"), record.get("signature_hex")),
                        "Transform.parent property is scoped to original Level collider creation")
                ref = "ref:" + parent_type
                require(height >= 2 and types[-2] == ref and types[-1] in {ref, "null"},
                        "Transform.parent requires scoped Transform receiver and nullable Transform parent")
                child, parent = stack(2, ref), stack(1, types[-1])
                drops, required = 2, types[-2:]
                # The native wrapper tag alone does not prove the CLR receiver
                # is non-RectTransform. The provider must attest that identity.
                # Unity's property preserves world position, rotation and scale.
                statement = (f"if (!cup_u_is_registered_component({child}, 0x02fffffeu) "
                             f"|| cup_u_transform_is_plain({child}) != 1 "
                             f"|| ({parent} && (!cup_u_is_registered_component({parent}, 0x02fffffeu) "
                             f"|| cup_u_transform_is_plain({parent}) != 1)) "
                             f"|| cup_u_set_transform_parent_world({child}, {parent}, 1u) != 1) "
                             "{ __builtin_trap(); }")
            elif op == "callvirt" and unity_registry and (parent_type := unity_transform_parent(operand, externals)):
                pointer = "ref:" + parent_type
                require(height and types[-1] == pointer, "Transform.get_parent requires the exact scoped receiver")
                drops = adds = 1
                required = pushed = (pointer,)
                dest = stack(1, pointer)
                tag = UNITY_COMPONENT_TAGS["UnityEngine.Transform"]
                statement = f"{dest} = cup_u_get_transform_parent({dest}, {tag});"
            elif op == "callvirt" and unity_registry and unity_transform_rotation(
                    operand, camera_values.get("UnityEngine.Quaternion")):
                require(height and is_ref(types[-1]) and externals.get(types[-1][4:]) == "UnityEngine.Transform",
                        "Transform.get_rotation requires a scoped Unity Transform receiver")
                rotation = "val:" + camera_values["UnityEngine.Quaternion"]
                drops = adds = 1
                required, pushed = (types[-1],), (rotation,)
                transform = stack(1, types[-1])
                destination = stack(1, rotation)
                tag = UNITY_COMPONENT_TAGS["UnityEngine.Transform"]
                statement = (f"if (!cup_u_read_transform_rotation({transform}, {tag}, {destination}.w)) "
                             "{ __builtin_trap(); }")
            elif (op == "call" and scoped_raycast_owner_math
                  and ((scoped_mscorlib_member(operand,"System.Math::Abs","00010c0c")
                        and operand.get("rid")==0xac8)
                       or (raycast_owner_math_proof==(0x06000360,0x06003efe,0x060009ba)
                           and unity_layer_member(operand,"UnityEngine.Mathf::Abs","00010c0c")
                           and operand.get("rid")==0x252))):
                drops = adds = 1
                required = pushed = ("float",)
                word = stack(1,"float")
                # Original bge.un keeps both signed zero and all unordered
                # payloads. Integer representation avoids native fabs/NaN canonicalization.
                statement = (f"{{ u32 bits = cup_u32({word}), magnitude = bits & 0x7fffffffu; "
                             f"if ((bits >> 31) && magnitude && magnitude <= 0x7f800000u) bits = magnitude; "
                             f"{word} = cup_f32(bits); }}")
            elif (op == "callvirt" and scoped_raycast_owner_math
                  and unity_layer_member(operand,"UnityEngine.Component::get_gameObject","20001249")
                  and operand.get("rid")==0x15c):
                collider,owner = "ref:0x01000016","ref:0x01000012"
                require(height and types[-1]==collider, "original raycast owner read requires scoped Collider2D")
                drops = adds = 1
                required,pushed = (collider,),(owner,)
                src,dest = stack(1,collider),stack(1,owner)
                statement = (f"{{ unsigned char *owner = 0; "
                             f"if (cup_u_read_component_gameobject({src}, &owner) != 1 || !owner) {{ __builtin_trap(); }} "
                             f"{dest} = owner; }}")
            elif op == "call" and single_boxcast_proof and (one := unity_boxcast_single_abi(operand,hit_access)):
                vec, hit = one
                drops,adds = 6,1
                required,pushed = (vec,vec,"float",vec,"float","value"),(hit,)
                dest = stack(6,hit)
                args = ", ".join((f"{stack(6,vec)}.w",f"{stack(5,vec)}.w",stack(4,"float"),
                                  f"{stack(3,vec)}.w",stack(2,"float"),stack(1)))
                # Keep the provider's native reference separate from the
                # eight value words. Require a live typed component; an
                # already-destroyed/unknown provider hit does not become no-hit.
                stores = " ".join(f"{dest}.w[{i}] = payload[{i}];" for i in range(8))
                statement = (f"{{ u32 payload[8]; unsigned char *collider = 0; "
                             f"if (cup_u_boxcast_single({args}, payload, &collider) != 1) {{ __builtin_trap(); }} "
                             "if (collider) { u32 tag = cup_rt_typeof(collider); "
                             "if ((tag != 0x02fffffdu && tag != 0x02fffffcu) || !cup_u_is_registered_component(collider, tag)) "
                             "{ __builtin_trap(); } } "
                             "else { for (u32 j = 0; j < 8u; ++j) if (payload[j] != 0u) { __builtin_trap(); } } "
                             f"{stores} {dest}.w[8] = (u32)(__UINTPTR_TYPE__)collider; }}")
            elif op == "call" and boxcast_replay and (box := unity_boxcast_replay_abi(operand, externals, array_types)):
                require(height >= 7, "BoxCastNonAlloc requires seven typed arguments")
                vec, hit = box
                drops, adds = 7, 1
                required, pushed = (vec, vec, "float", vec, hit, "float", "value"), ("value",)
                statement = ("if (!cup_u_replay_boxcast_nonalloc("
                             f"{stack(7, vec)}.w, {stack(6, vec)}.w, {stack(5, 'float')}, "
                             f"{stack(4, vec)}.w, {stack(3, hit)}, {stack(2, 'float')}, "
                             f"{stack(1)}, &{stack(7)})) {{ __builtin_trap(); }}")
            elif op == "callvirt" and (query := rewired_button_query(operand)) is not None:
                require(len(types) >= 2 and is_ref(types[-2])
                        and externals.get(types[-2][4:]) == "Rewired.Player" and types[-1] == "value",
                        "Rewired.GetButton requires a scoped Rewired.Player receiver and int32 action")
                drops, adds = 2, 1
                required, pushed = types[-2:], ("value",)
                receiver, action = stack(2, types[-2]), stack(1)
                slot = stack(2)
                statement = (f"if (!{receiver} || cup_rt_typeof({receiver}) != 0x{REWIRED_PLAYER_TAG:08x}u "
                             f"|| !cup_rt_rewired_get_button({receiver}, {action}, {query}u, &{slot}) "
                             f"|| {slot} > 1u) {{ __builtin_trap(); }}")
            elif (op == "callvirt" and ref_types.get(MANAGED_STRING_TAG) == "System.String"
                  and (string_api := scoped_string_accessor(operand)) is not None):
                chars = string_api.endswith("::get_Chars")
                drops, adds = 2 if chars else 1, 1
                require(height >= drops and types[-drops] in (string_kind, "null"),
                        "System.String accessor requires the exact typed string receiver")
                required = (types[-drops], "value") if chars else (types[-1],)
                receiver = stack(drops, types[-drops])
                out = stack(drops)
                if chars:
                    statement = ("{ unsigned short unit; "
                        f"if (!cup_rt_string_char_at({receiver}, {stack(1)}, &unit)) {{ __builtin_trap(); }} "
                        f"{out} = (u32)unit; }}")
                else:
                    statement = f"if (!cup_rt_string_length({receiver}, &{out})) {{ __builtin_trap(); }}"
            elif (op == "call" and ascii_helper and
                  scoped_mscorlib_member(operand, "System.Char::IsUpper", "00010203")):
                drops = adds = 1
                required = ("value",)
                unit = stack(1)
                statement = (f"if ({unit} > 0x7fu) {{ __builtin_trap(); }} "
                             f"{unit} = {unit} >= 0x41u && {unit} <= 0x5au;")
            elif (op == "callvirt" and ascii_helper and
                  scoped_mscorlib_member(operand, "System.String::ToLower", "20000e")):
                # CurrentCulture and Unicode tables are not linked. No
                # guessed case mapping or identity success on this branch.
                drops = adds = 1
                required = pushed = (string_kind,)
                statement = "__builtin_trap();"
            elif op == "callvirt" and rewired_get_axis(operand):
                require(len(types) >= 2 and is_ref(types[-2])
                        and externals.get(types[-2][4:]) == "Rewired.Player"
                        and types[-1] == "value",
                        "Rewired.GetAxis requires a scoped Rewired.Player receiver and int32 action")
                drops, adds = 2, 1
                required, pushed = types[-2:], ("float",)
                receiver, action = stack(2, types[-2]), stack(1)
                slot = stack(2)
                statement = (f"if (!{receiver} || cup_rt_typeof({receiver}) != 0x{REWIRED_PLAYER_TAG:08x}u "
                             f"|| !cup_rt_rewired_get_axis({receiver}, {action}, &{slot})) {{ __builtin_trap(); }}\n    "
                             f"{stack(2, 'float')} = cup_f32({slot});")
            elif op == "call" and verified_object_base_call(operand):
                require(instance and record.get("name") == ".ctor", "base Object constructor requires a .ctor receiver")
                drops, required = 1, ("self",)
            elif (op=="callvirt" and token==0x06003b0f and player_find_proof and
                  ins.get("offset")==player_find_proof.get("factory_spawn_position",{}).get("offset")):
                kinds=("ref:0x01000003","val:0x01000008")
                require(record.get("assembly")=="Assembly-CSharp.dll" and
                        (own_token,record.get("type"),record.get("name"),record.get("signature_hex"))==
                        ("0x020009d2","AbstractPlayerController","Create","000312a74811ab20112d11ab40") and
                        unity_layer_member(operand,"UnityEngine.Transform::set_position","2001011121") and
                        operand.get("rid")==0x17c and height>=2 and types[-2:]==kinds,
                        "original player factory spawn setter requires exact Transform and Vector3")
                drops,required=2,kinds
                statement=(f"if (!cup_u_set_spawn_root_position({stack(2,kinds[0])}, {stack(1,kinds[1])}.w)) "
                           "{ __builtin_trap(); }")
            elif (op=="call" and token==0x06003b0f and player_find_proof and
                  ins.get("offset") in player_find_proof.get("factory_instantiate",{})):
                rid,tag=player_find_proof["factory_instantiate"][ins["offset"]]
                signature={0x282:"12a874",0x283:"12aa64",0x284:"12a774"}[rid]
                kind=f"ref:{tag:#010x}"
                require(record.get("assembly")=="Assembly-CSharp.dll" and
                        (own_token,record.get("type"),record.get("name"),record.get("signature_hex"))==
                        ("0x020009d2","AbstractPlayerController","Create","000312a74811ab20112d11ab40") and
                        isinstance(operand,dict) and
                        (operand.get("kind"),operand.get("table"),operand.get("rid"),operand.get("declaring_symbol"),
                         operand.get("scope_assembly"),operand.get("scope_public_key_token"),
                         operand.get("signature_hex"),operand.get("instantiation_hex"))==
                        ("metadata_token","MethodSpec",rid,"UnityEngine.Object::Instantiate","UnityEngine.CoreModule",
                         "","1001011e001e00","0a01"+signature) and height and types[-1]==kind,
                        "original player factory clone lacks typed prototype or raw scope")
                drops,adds,required,pushed=1,1,(kind,),(kind,)
                statement=(f"{{ unsigned char *instance; if (cup_u_instantiate_player({stack(1,kind)},"
                           f" {tag:#010x}u, &instance)!=1 || !instance) {{ __builtin_trap(); }} "
                           f"{stack(1,kind)}=instance; }}")
            elif (op=="callvirt" and token==0x06003db0 and own_token=="0x02000a1f"
                  and record.get("assembly")=="Assembly-CSharp.dll" and record.get("type")=="LevelPlayerMotor"
                  and record.get("name")=="OnGrounded" and record.get("signature_hex")=="200001"
                  and isinstance(operand,dict) and operand.get("kind")=="metadata_token"
                  and operand.get("table")=="MemberRef" and operand.get("symbol")=="System.Action::Invoke"
                  and operand.get("signature_hex")=="200001" and operand.get("rid")==0x3c4):
                require(ground_action_proof is not None and ins.get("offset")==ground_action_proof["invoke_offset"]
                        and operand.get("scope_assembly")==ground_action_proof["scope"]
                        and operand.get("scope_public_key_token")==ground_action_proof["public_key_token"],
                        "original OnGrounded Action.Invoke requires raw parameterless delegate proof")
                kind="ref:"+ground_action_proof["reference"]
                require(height and types[-1]==kind,"original OnGrounded Action.Invoke requires typed delegate")
                drops,required=1,(kind,)
                statement=(f"if (!cup_delegate_invoke({GROUND_ACTION_TAG}u, {stack(1,kind)}, 0)) "
                           "{ __builtin_trap(); }")
            elif (op=="callvirt" and token in (0x06000ff2,0x06003e01)
                  and isinstance(operand,dict) and operand.get("kind")=="metadata_token"
                  and operand.get("table")=="MemberRef" and operand.get("rid")==0x49e):
                expected={0x06000ff2:("0x0200043c","LevelPlatform","AddChild","200101120d"),
                          0x06003e01:("0x02000a2c","PlatformManager","Add","200101120d")}[token]
                require(transform_growth_proof is not None and record.get("assembly")=="Assembly-CSharp.dll"
                        and (own_token,record.get("type"),record.get("name"),record.get("signature_hex"))==expected
                        and ins.get("offset")==transform_growth_proof["original_add_sites"][token]
                        and operand.get("declaring_symbol")=="System.Collections.Generic.List`1::Add"
                        and operand.get("scope_assembly")=="mscorlib"
                        and operand.get("scope_public_key_token")=="b77a5c561934e089"
                        and operand.get("owner_type_spec_hex")==TRANSFORM_LIST_SPEC
                        and operand.get("signature_hex")=="2001011300",
                        "original Transform Add requires exact source growth and callsite proof")
                kind="ref:"+GROWING_TRANSFORM_LIST
                require(height>=2 and types[-2]==kind and types[-1] in {"ref:0x01000003","null"},
                        "original Transform Add requires verified growing list and typed reference")
                drops,required=2,types[-2:]
                statement=(f"if (!cup_transform_growth_add({stack(2,kind)},{stack(1,types[-1])})) "
                           "{ __builtin_trap(); }")
            elif (op=="callvirt" and token in (0x06000ff2,0x06003e03)
                  and isinstance(operand,dict) and operand.get("kind")=="metadata_token"
                  and operand.get("table")=="MemberRef" and operand.get("rid")==0x6fa):
                expected={0x06000ff2:("0x0200043c","LevelPlatform","AddChild","200101120d"),
                          0x06003e03:("0x02000a2c","PlatformManager","IsPlatformIgnored","200102120d")}[token]
                require(transform_contains_proof is not None
                        and record.get("assembly")=="Assembly-CSharp.dll"
                        and (own_token,record.get("type"),record.get("name"),record.get("signature_hex"))==expected
                        and ins.get("offset")==transform_contains_proof["contains_offsets"][token]
                        and operand.get("declaring_symbol")=="System.Collections.Generic.List`1::Contains"
                        and operand.get("scope_assembly")=="mscorlib"
                        and operand.get("scope_public_key_token")=="b77a5c561934e089"
                        and operand.get("owner_type_spec_hex")==TRANSFORM_LIST_SPEC
                        and operand.get("signature_hex")=="2001021300",
                        "original Transform Contains requires exact closed comparer and callsite proof")
                layout=closed_lists[TRANSFORM_LIST_SPEC]
                tag,cap=layout["tag"],layout["capacity"]
                list_kind="ref:"+tag
                require(height>=2 and types[-2]==list_kind and types[-1] in {"ref:0x01000003","null"},
                        "original Transform Contains needs a typed list and Transform reference")
                drops,adds=2,1
                required,pushed=types[-2:],("value",)
                base,value,result=stack(2,list_kind),stack(1,types[-1]),stack(2)
                if tag==GROWING_TRANSFORM_LIST:
                    statement=(f"if (!cup_transform_growth_contains({base},{value},&{result})) "
                               "{ __builtin_trap(); }")
                else:
                    statement=(f"if (!cup_transform_list_managed_contains({base},{tag}u,{cap}u,"
                               f" {value},&{result})) {{ __builtin_trap(); }}")
            elif op=="callvirt" and player_find_array and unity_layer_member(
                    operand,"UnityEngine.Component::get_gameObject","20001249") and operand.get("rid")==0x15c:
                require(ins.get("offset")==player_find_proof.get("owner_read_offset")
                        and externals.get("0x01000012")=="UnityEngine.GameObject"
                        and ref_types.get("0x01000012")=="UnityEngine.GameObject",
                        "original player owner read needs exact raw controller call proof")
                controller="ref:"+PLAYER_FIND_ELEMENT
                game_object="ref:0x01000012"
                require(height and types[-1]==controller,"original player owner read needs checked controller reference")
                drops,adds=1,1
                required,pushed=(controller,),(game_object,)
                dst,src=stack(1,game_object),stack(1,controller)
                statement=(f"{{ unsigned char *go=0; if (cup_u_read_component_gameobject({src}, &go)!=1 || !go) "
                           f"{{ __builtin_trap(); }} {dst}=go; }}")
            elif op=="call" and player_find_array and unity_layer_member(
                    operand,"UnityEngine.Object::Destroy","000101128205") and operand.get("rid")==0x16e:
                require(deferred_destroy_proof is not None
                        and ins.get("offset")==deferred_destroy_proof["destroy_call_offset"],
                        "original Destroy needs the proved zero-delay deferred wrapper")
                kind="ref:0x01000012"
                require(height and types[-1]==kind and externals.get("0x01000012")=="UnityEngine.GameObject",
                        "original Destroy requires the exact startup GameObject")
                drops,required=1,(kind,)
                statement=(f"if (!cup_u_schedule_gameobject_destroy_zero_delay({stack(1,kind)})) "
                           "{ __builtin_trap(); }")
            elif (op=="call" and player_find_array and isinstance(operand,dict)
                  and operand.get("kind")=="metadata_token" and operand.get("table")=="MethodSpec"
                  and operand.get("rid")==0xb2):
                require(ins.get("offset")==player_find_proof["call_offset"]
                        and operand.get("declaring_symbol")=="UnityEngine.Object::FindObjectsOfType"
                        and operand.get("scope_assembly")=="UnityEngine.CoreModule"
                        and operand.get("scope_public_key_token")==""
                        and operand.get("instantiation_hex")=="0a0112a748"
                        and operand.get("signature_hex")=="1001001d1e00",
                        "unproved original FindObjectsOfType specialized call")
                kind="ref:"+PLAYER_FIND_ARRAY
                adds,pushed=1,(kind,)
                lookup_types.add(PLAYER_FIND_ELEMENT)
                statement=(f"if (!cup_u_find_active_components(cup_match_{PLAYER_FIND_ELEMENT[2:]},"
                           f" {PLAYER_FIND_ARRAY}u, &{stack(0,kind)})) {{ __builtin_trap(); }}")
            elif (op=="callvirt" and token==0x06003b0f and player_find_proof and
                  ins.get("offset")==player_find_proof.get("factory_levelinit",{}).get("offset")):
                base="ref:0x020009d2"
                require(record.get("assembly")=="Assembly-CSharp.dll" and
                        (own_token,record.get("type"),record.get("name"),record.get("signature_hex"))==
                        ("0x020009d2","AbstractPlayerController","Create","000312a74811ab20112d11ab40") and
                        isinstance(operand,dict) and (operand.get("kind"),operand.get("table"),operand.get("rid"),
                        operand.get("symbol"))==("metadata_token","MethodDef",0x3b31,"AbstractPlayerController::LevelInit")
                        and height>=2 and types[-2:]==(base,"value"),
                        "original LevelInit requires the typed factory actor and PlayerId")
                drops,required=2,(base,"value")
                actor,player_id=stack(2,base),stack(1)
                targets=player_find_proof["factory_levelinit"]["targets"]
                dependencies.update(targets.values())
                cases=" ".join(f"case {tag:#010x}u: {export_name(method)}({actor}, {player_id}); break;"
                               for tag,method in sorted(targets.items()))
                statement=(f"{{ u32 tag=cup_rt_typeof({actor}); "
                           f"if (!tag || !cup_u_is_registered_component({actor},tag)) {{ __builtin_trap(); }} "
                           f"switch (tag) {{ {cases} default: __builtin_trap(); }} }}")
            elif (op=="callvirt" and token==0x06003db0 and own_token=="0x02000a1f"
                  and record.get("assembly")=="Assembly-CSharp.dll" and record.get("type")=="LevelPlayerMotor"
                  and record.get("name")=="OnGrounded" and record.get("signature_hex")=="200001"
                  and isinstance(operand,dict) and operand.get("kind")=="metadata_token"
                  and operand.get("table")=="MethodDef" and operand.get("rid")==0xff2
                  and operand.get("symbol")=="LevelPlatform::AddChild"):
                require(platform_addchild_dispatch is not None
                        and ins.get("offset")==platform_addchild_dispatch["offset"],
                        "original AddChild requires raw virtual slot dispatch proof")
                required=("ref:0x0200043c","ref:0x01000003")
                require(height>=2 and types[-2:]==required,"original AddChild received wrong managed types")
                drops=2
                receiver,argument=(stack(drops-j,k) for j,k in enumerate(required))
                choices=platform_addchild_dispatch["targets"]
                dependencies.update(choices.values())
                cases=" ".join(f"case {tag:#010x}u: {export_name(method)}({receiver}, {argument}); break;"
                               for tag,method in sorted(choices.items()))
                statement=(f"if (!{receiver}) {{ __builtin_trap(); }} "
                           f"switch (cup_rt_typeof({receiver})) {{ {cases} default: __builtin_trap(); }}")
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
                if height and is_borrow(types[-1]):
                    kind = types[-1]
                    place, index, owner = borrow_parts(kind)
                    if place == "local":
                        reads[i] = index
                    target = methods[callee]
                    body = target.get("instructions") or []
                    require(op == "call" and receiver and callee_args == 0
                            and nonvirtual_instance(target) and target.get("exception_handlers") == []
                            and declaring_type(callee, target, method_owners) == owner
                            and [ins.get("opcode") for ins in body] == ["ldarg.0", "ldfld", "ret"]
                            and isinstance(body[1].get("operand"), dict)
                            and body[1]["operand"].get("declaring_type_token") == owner
                            and not is_ref(callee_return) and callee_result != 1,
                            "value address call requires an audited read-only field getter on the same value type")
                    receivers, native_args = (kind,), [stack(1, kind)]
                elif op == "callvirt":
                    require(receiver and nonvirtual_instance(methods[callee]),
                            "callvirt requires a verified nonvirtual instance MethodDef")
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
                dependencies.add(callee)
                native_args += [stack(callee_args-i, kind)
                                for i, kind in enumerate(types[height-callee_args:])]
                assignment = stack(drops, callee_return) + " = " if adds else ""
                statement = f"{guard}{assignment}{export_name(callee)}({', '.join(native_args)});"
            elif op == "ret":
                drops = int(returns)
                require(height == drops, "incorrect stack height at return")
                successors = []
                required = (value_kind(result),) if returns else ()
                if first_start_factory:
                    require(required==("ref:0x01000014",) and types==("ref:0x02000e8e",),
                            "original startup factory requires its concrete IEnumerator")
                    required=types
                statement = f"return {stack(1, types[-1])};" if returns else "return;"
                if dlc_writes:
                    statement="if (!cup_u_dlc_finish()) { __builtin_trap(); } return;"
                if triggers_cctor:
                    statement="if (!cup_u_triggers_finish()) { __builtin_trap(); } return;"
                if dice_palace_cctor:
                    statement="if (!cup_u_dice_palace_static_finish(cup_rt_generation())) { __builtin_trap(); } return;"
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
                return reachable_base(token, expected[4:], base_prefixes) or (
                    externals.get(token) == "UnityEngine.BoxCollider2D"
                    and externals.get(expected[4:]) == "UnityEngine.Collider2D"
                )

            require(all(compatible(x, y) for x, y in zip(types[height-drops:], required))
                    and len(required) == drops, "evaluation stack type mismatch")
            next_types = types[:height-drops] + (pushed if pushed is not None else ("value",) * adds)
            require(len(next_types) <= 1024, "evaluation stack exceeds supported bound")
            max_height = max(max_height, len(next_types))
            float_slots.update(i for i, kind in enumerate(next_types) if kind == "float")
            ref_slots.update(i for i, kind in enumerate(next_types) if is_ref(kind) or is_hit_address(kind))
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
    labels = switch_labels | {positions[x["operand"]] for x in items if normalize(x["opcode"]) in BRANCH}
    lines = [declaration(token, get_sig(token)) + " {"]
    if (bounds_positions and token == 0x06001312) or bounds_slots_setup:
        size = fields[f"0x04{BOUNDS_FIELDS['colliders'][0]:06x}"]["object_size"]
        lines.append(f"    if (!cup_rt_matches_payload(self, {BOUNDS_ABI['owner']}u, {size}u)) __builtin_trap();")
    if instance:
        lines.append("    if (!self) __builtin_trap();")
    if revive and any("cup_player_revive_resolve(" in ins for ins in code.values()):
        lines.append("    CupPlayerReviveBinding revive_binding = {0};")
    if player_death and any("cup_player_death_resolve(" in ins for ins in code.values()):
        lines.append("    CupPlayerDeathBinding death_binding = {0};")
    lines.extend(f"    (void)arg{i};" for i in range(nargs))
    lines.extend(f"    {ctype(m)} local_{i} = {'{0}' if is_value(m) else '0'}; (void)local_{i};"
                 for i, m in enumerate(locals_))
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


def field_layout(owner_name, owner_token, operand, fields, enum32, ref_types, through_reference, value_types, closed_lists, externals, array_types, bounds_dict=False, ground_action_proof=None, player_arrays=None, chalice_field=None):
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
    if blob.hex()=="061d02" and chalice_field is not None and rid==chalice_field:
        require(owner_token==metadata_owner=="0x02000491" and owner_name=="Level"
                and binding.get("symbol")=="Level::<BlockChaliceCharm>k__BackingField",
                "original Boolean array field requires the exact proved Level property")
        marker="ref:"+PLAYER_BOOL_ARRAY
    elif blob[1:3] == b"\x1d\x11" or (player_arrays and blob[1:3]==b"\x1d\x12"):
        coded, end = compressed_uint(blob, 3)
        table = {0: 0x02000000, 1: 0x01000000}.get(coded & 3)
        require(table is not None and 0 < coded >> 2 <= 0xffffff and end == len(blob),
                "invalid single-dimensional value-array field signature")
        elem = f"0x{table | (coded >> 2):08x}"
        require(owner_token in ref_types and ref_types[owner_token] == owner_name, "unbound array field receiver")
        if (player_arrays and rid==player_arrays.get("controller_field") and owner_token=="0x02000491"
                and owner_name=="Level" and elem==PLAYER_FIND_ELEMENT
                and binding.get("symbol")=="Level::players" and blob.hex()=="061d12a748"):
            marker="ref:"+PLAYER_FIND_ARRAY
        else:
            require(blob[2]==0x11 and elem in array_types, f"array field element {elem} has no verified array ABI")
            marker = "ref:" + array_types[elem]["tag"]
    elif blob[1] == 0x15:  # GENERICINST, closed verified reference-list binding only.
        spec = blob[1:].hex()
        if bounds_dict:
            require(rid == 0x1c3c and metadata_owner == owner_token == BOUNDS_ABI["owner"]
                    and spec == BOUNDS_ABI["spec"] and owner_name == "Bounds",
                    "unverified original Bounds collider dictionary field")
            marker = "ref:" + BOUNDS_ABI["tag"]
        else:
            require(spec in closed_lists, "unbound closed generic field")
            marker = "ref:" + closed_lists[spec]["tag"]
    elif blob[1] == 0x12:  # ELEMENT_TYPE_CLASS
        target, end = class_token_at(blob, 2, allow_external=True)
        require(end == len(blob), "trailing reference field signature")
        ext = externals.get(target)
        require(not target.startswith("0x01") or ext in EXTERNAL_REF_NAMES,
                "unsupported external reference field type")
        if ext == "System.Action":
            require(ground_action_proof is not None and target==ground_action_proof["reference"]
                    and rid==0x44d2 and metadata_owner==owner_token=="0x02000a1f"
                    and owner_name=="LevelPlayerMotor" and binding.get("symbol")=="LevelPlayerMotor::OnGroundedEvent"
                    and blob.hex()==ground_action_proof["field_signature"],
                    "System.Action needs exact original OnGroundedEvent field proof")
        if ext == "Rewired.Player":
            require(owner_name == "PlayerInput" and operand.get("symbol") == "PlayerInput::<actions>k__BackingField"
                    and metadata_owner == owner_token, "Rewired.Player field must be the audited PlayerInput actions field")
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
        # This path also serves borrowed stack aggregates and value-type
        # instance getter self fields. The automatic C object has precisely
        # the verified aggregate width, independent of the proposed layout.
        aggregate_bytes = value_types[owner_token]
        require(type(offset) is int and 0 <= offset and width <= aggregate_bytes
                and offset <= aggregate_bytes - width,
                "field exceeds the bound value-type aggregate")
        require(type(size) is int and size == aggregate_bytes,
                "value-type field size conflicts with its receiver layout")
    require(type(offset) is int and type(size) is int and 0 <= offset <= size - width
            and offset % min(4, width) == 0 and size <= 0x7fffffff, "field is outside the supplied layout or unaligned")
    return offset, width, marker


def emit_c(methods, roots, fields=None, enum32=None, ref_types=None, method_owners=None, local_signatures=None, factories=(), object_sizes=None, arena_ref_writes=False, base_prefixes=None, unity_registry=False, value_types=None, closed_lists=None, external_types=None, array_types=None, proven_collision_arrays=None, fixed_time=None, vector2_math=None, camera_values=None, core_quat=None, settings_hot=None, boxcast_replay=False, hit_access=None, managed_strings=False, managed_ascii_casing=False, core_rect=None, bounds_positions=False, bounds_slots_setup=False, nullable_float=False, setup_layer_names=None, transform_helpers=None, transform_parent_property=False, level_bounds_insert=False, level_world_activation=False, raycast_geometry=None, single_boxcast_proof=None, raycast_world_position_proof=None, raycast_owner_math_proof=None, raycast_platform_proof=None, player_input_awake_proof=None, raycast_color_proof=None, raycast_debug_proof=None, platform_addchild_dispatch=None, player_find_proof=None, ground_action_proof=None, transform_contains_proof=None, deferred_destroy_proof=None, transform_growth_proof=None, map_progress_proof=None, coin_progress_binding=None, level_progress_binding=None, dialogue_progress_proof=None):
    """Lower selected methods and their same-module call closure."""
    signatures = {}
    definitions = {}
    enum32 = enum32 or {}
    ref_types, method_owners = ref_types or {}, method_owners or {}
    require(type(managed_strings) is bool and MANAGED_STRING_TAG not in ref_types,
            "managed strings require their reserved native type tag")
    require(type(managed_ascii_casing) is bool and (not managed_ascii_casing or managed_strings),
            "bounded ASCII casing requires the checked native string ABI")
    if managed_strings:
        ref_types = {**ref_types, MANAGED_STRING_TAG: "System.String"}
    require(type(transform_parent_property) is bool, "transform_parent_property must be Boolean")
    if transform_parent_property:
        require(unity_registry and (external_types or {}).get(BOUNDS_ABI["transform"]) == "UnityEngine.Transform"
                and ref_types.get(BOUNDS_ABI["transform"]) == "UnityEngine.Transform",
                "parent property requires the audited Transform receiver binding")
    if transform_helpers is not None:
        require(isinstance(transform_helpers, dict) and set(transform_helpers) == {"zero", "one"}
                and transform_helpers["zero"] == (0, 0, 0)
                and transform_helpers["one"] == (0x3f800000, 0x3f800000, 0x3f800000)
                and unity_registry and (external_types or {}).get(BOUNDS_ABI["vec3"]) == "UnityEngine.Vector3"
                and (value_types or {}).get(BOUNDS_ABI["vec3"]) == 12,
                "Transform helpers need audited CoreModule constants and registered Vector3 ABI")
    if setup_layer_names is not None:
        require(managed_strings and unity_registry and enum32.get(LAYER_ENUM) == "08"
                and SETUP_COLLIDER in methods and isinstance(setup_layer_names, dict),
                "scoped original Layers names require managed strings and signed Layers enum")
        sites = setup_layer_sites(methods[SETUP_COLLIDER])
        require(set(setup_layer_names) == {value for _, value in sites.values()}
                and all(type(v) is str and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", v) for v in setup_layer_names.values())
                and len(set(setup_layer_names.values())) == len(setup_layer_names),
                "incomplete, aliased, or unresolved scoped Layers names")
    local_signatures = local_signatures or {}
    base_prefixes = base_prefixes or {}
    value_types = value_types or {}
    closed_lists = closed_lists or {}
    externals = external_types or {}
    if raycast_color_proof is not None:
        require(raycast_color_proof==(0x3f800000,0,0,0x3f800000)
                and RAYCAST_COLOR not in value_types and RAYCAST_COLOR not in ref_types
                and externals.get(RAYCAST_COLOR,"UnityEngine.Color")=="UnityEngine.Color",
                "raycast Color needs exact audited red constructor/ABI")
        value_types = {**value_types,RAYCAST_COLOR:16}
        externals = {**externals,RAYCAST_COLOR:"UnityEngine.Color"}
    if transform_contains_proof is not None:
        require(unity_registry and isinstance(transform_contains_proof,dict)
                and transform_contains_proof.get("original_transform_list_comparer_verified") is True
                and isinstance(transform_contains_proof.get("contains_offsets"),dict)
                and set(transform_contains_proof["contains_offsets"])=={0x06000ff2,0x06003e03}
                and all(type(offset) is int and offset>=0 for offset in transform_contains_proof["contains_offsets"].values())
                and TRANSFORM_LIST_SPEC in closed_lists and externals.get("0x01000003")=="UnityEngine.Transform",
                "invalid original Transform list comparer proof")
    if transform_growth_proof is not None:
        sites=transform_growth_proof.get("original_add_sites",{}) if isinstance(transform_growth_proof,dict) else {}
        require(transform_contains_proof is not None and isinstance(transform_growth_proof,dict)
                and transform_growth_proof.get("exact_growth_policy_proven") is True
                and transform_growth_proof.get("verified_empty_initial_capacity")==0
                and transform_growth_proof.get("minimum_growth_capacity")==4
                and transform_growth_proof.get("capacity_multiplier")==2
                and transform_growth_proof.get("add_increments_version_after_store") is True
                and transform_growth_proof.get("verified_array_resize_dispatch") is True
                and isinstance(sites,dict) and set(sites)=={0x06000ff2,0x06003e01}
                and all(type(v) is int and v>=0 for v in sites.values())
                and closed_lists.get(TRANSFORM_LIST_SPEC)=={"tag":GROWING_TRANSFORM_LIST,"capacity":0},
                "original growing Transform list requires the proved empty constructor and capacity policy")
    if ground_action_proof is not None:
        require(unity_registry and isinstance(ground_action_proof,dict)
                and set(ground_action_proof)=={"reference","field_signature","invoke_offset","field_offsets",
                                               "scope","public_key_token"}
                and ground_action_proof["scope"] in ("mscorlib","System.Core")
                and ground_action_proof["public_key_token"] in ("b77a5c561934e089","7cec85d7bea7798e")
                and isinstance(ground_action_proof["reference"],str)
                and re.fullmatch(r"0x01[0-9a-f]{6}",ground_action_proof["reference"])
                and ref_types.get(ground_action_proof["reference"])=="System.Action"
                and externals.get(ground_action_proof["reference"])=="System.Action"
                and GROUND_ACTION_TAG not in ref_types and 0x06003db0 in methods
                and type(ground_action_proof["invoke_offset"]) is int,
                "invalid original OnGrounded action proof")
        action_field=(fields or {}).get("0x040044d2",{})
        require(action_field.get("owner_token")=="0x02000a1f"
                and action_field.get("symbol")=="LevelPlayerMotor::OnGroundedEvent"
                and action_field.get("signature_hex")==ground_action_proof["field_signature"],
                "missing exact original OnGrounded event field")
    if player_find_proof is not None:
        require(unity_registry and isinstance(player_find_proof,dict) and
                player_find_proof.get("original_find_player_controllers_verified") is True and
                type(player_find_proof.get("call_offset")) is int and player_find_proof["call_offset"]>=0
                and player_find_proof.get("controller_type")==int(PLAYER_FIND_ELEMENT,16)
                and ref_types.get(PLAYER_FIND_ELEMENT)=="AbstractPlayerController"
                and PLAYER_FIND_ARRAY not in ref_types and 0x060012c4 in methods,
                "invalid original player scene query proof")
    if deferred_destroy_proof is not None:
        require(isinstance(deferred_destroy_proof,dict)
                and set(deferred_destroy_proof)=={"destroy_call_offset","owner_read_offset","delay_binary32","must_defer"}
                and player_find_proof is not None
                and deferred_destroy_proof["delay_binary32"]==0 and deferred_destroy_proof["must_defer"] is True
                and type(deferred_destroy_proof["owner_read_offset"]) is int
                and deferred_destroy_proof["owner_read_offset"]==player_find_proof.get("owner_read_offset")
                and type(deferred_destroy_proof["destroy_call_offset"]) is int
                and deferred_destroy_proof["destroy_call_offset"]>deferred_destroy_proof["owner_read_offset"]
                and ref_types.get("0x01000012")=="UnityEngine.GameObject"
                and externals.get("0x01000012")=="UnityEngine.GameObject",
                "invalid original deferred GameObject cleanup proof")
    if player_find_proof is not None and "arrays" in player_find_proof:
        shape=player_find_proof["arrays"]
        require(isinstance(shape,dict) and set(shape)=={"new_controller","new_bool","controller_field",
                "stelem.ref","stelem.i1","ldelem.i1","ldelem.u1"}
                and type(shape["controller_field"]) is int and 0<shape["controller_field"]<0x1000000
                and all(isinstance(v,tuple) and all(type(off) is int and off>=0 for off in v)
                        for k,v in shape.items() if k!="controller_field")
                and not (set(shape["new_controller"])&set(shape["new_bool"])),
                "invalid original player array site bindings")
    if player_find_proof is not None and "player_mugman_flag" in player_find_proof:
        proof=player_find_proof["player_mugman_flag"]
        require(isinstance(proof,dict) and tuple(proof.get(k) for k in
                ("field","owner","field_signature","cctor","default_zero","levelinit_reads","sole_writer",
                 "writer_value_getter","writer_value_field","writer_read","covers_cross_assembly_writes"))==
                (0x040048ca,0x02000acb,"0602",0x06004280,True,
                 {k:v for k,v in PLAYER_MUGMAN_READS.items() if k!=PLAYER_MUGMAN_WRITE[0]},
                 PLAYER_MUGMAN_WRITE,0x06003a1a,0x04004258,(0x06003a10,0x20e6f1),False),
                "invalid original PlayerManager character choice proof")
    if player_find_proof is not None and "player_manager_store" in player_find_proof:
        proof=player_find_proof["player_manager_store"]
        require(unity_registry and arena_ref_writes and ref_types.get("0x020009d2")=="AbstractPlayerController"
                and enum32.get("0x02000ac8")=="08" and PLAYER_MANAGER_DICT_TAG not in ref_types
                and PLAYER_MANAGER_DICT_TAG not in value_types and
                all(a.get("tag")!=PLAYER_MANAGER_DICT_TAG for a in (array_types or {}).values()) and
                all(a.get("tag")!=PLAYER_MANAGER_DICT_TAG for a in closed_lists.values()) and
                isinstance(proof,dict) and tuple(proof.get(k) for k in ("field","closed_spec","key_type","value_type",
                    "awake_method","construct_site","publish_site","seed_add_sites","seed_keys","set_sites","get_sites",
                    "live_value_view_site","signed_key_equality","signed_key_hash","covers_rewired","covers_runtime_dictionary"))==
                (0x040048cd,PLAYER_MANAGER_DICT_SPEC,"signed_int32",0x020009d2,0x06004255,0x23aac6,0x23aacb,
                 (0x23aad7,0x23aae3),(0,1),{0x06004270:(0x23bd52,),0x06004271:(0x23bd60,),
                 0x06004272:(0x23bd74,0x23bd80)},{0x06004273:(0x23bd8d,)},(0x0600427a,0x23bec0),
                 "exact_bits","original_int32_word",False,False),
                "invalid original PlayerManager players dictionary proof")
        field_access=proof.get("direct_field_uses",{})
        require(isinstance(field_access,dict) and all(
                (site,"ldsfld") in field_access.get(t,()) for t,sites in PLAYER_MANAGER_DICT_READS.items() for site in sites)
                and (0x23aacb,"stsfld") in field_access.get(0x06004255,()),
                "invalid original PlayerManager players dictionary field provenance")
    if player_find_proof is not None and "playerid_names" in player_find_proof:
        receipt=player_find_proof["playerid_names"]
        names=receipt.get("names") if isinstance(receipt,dict) else None
        method=methods.get(0x06003b31,{})
        require(managed_strings and isinstance(names,tuple) and len(names)==4 and
                all(isinstance(entry,tuple) and len(entry)==2 and type(entry[0]) is int and
                    -(1<<31)<=entry[0]<(1<<31) for entry in names) and
                tuple(n for _,n in names)==("PlayerOne","PlayerTwo","Any","None") and
                len({v for v,_ in names})==4 and
                (receipt.get("caller"),receipt.get("sites"),receipt.get("default_numeric_implemented"))==
                (0x06003b31,(0x21218c,0x21218e,0x212194,0x212199),False) and
                tuple(method.get(k) for k in ("assembly","declaring_type_token","type","name","signature_hex","is_static"))==
                ("Assembly-CSharp.dll","0x020009d2","AbstractPlayerController","LevelInit","20010111ab20",False),
                "invalid original PlayerId named formatting proof")
    if player_find_proof is not None and "player_object_name" in player_find_proof:
        require(unity_registry and "playerid_names" in player_find_proof and player_find_proof["player_object_name"]==
                {"caller":0x06003b31,"site":0x212199,"member":0x0a00042b,"engine":0x06000f90},
                "invalid original controller Object.set_name proof")
    if player_find_proof is not None and "player_death_factory" in player_find_proof:
        p=player_find_proof["player_death_factory"]
        require(isinstance(p,dict) and ref_types.get("0x02000a09")=="PlayerDeathEffect" and
                tuple(p.get(k) for k in ("factory","type","template_field","instantiate_site","method_spec",
                    "wrapper","null_check","native_clone","name_get","name_set","name_replace","name_empty",
                    "init","init_site","covers_prefab_materialization","covers_factory_execution"))==
                (0x06003cab,0x02000a09,0x040044af,0x1c8b05,0x2b000293,0x06000fa7,0x06000fae,0x06000f82,
                    0x0a000160,0x0a00042b,0x0a00042a,0x0a00000e,0x06003cb3,0x1c8b30,False,False),
                "invalid original death effect typed clone proof")
    if player_find_proof is not None and "player_sprite_links" in player_find_proof:
        p=player_find_proof["player_sprite_links"]
        require(isinstance(p,dict) and unity_registry and arena_ref_writes and
                ref_types.get("0x02000a11")=="LevelPlayerAnimationController" and
                all(ref_types.get(t)==externals.get(t)==n for t,n in
                    (("0x01000010","UnityEngine.SpriteRenderer"),("0x01000012","UnityEngine.GameObject"),
                     ("0x01000013","UnityEngine.Material"))) and
                tuple(p.get(k) for k in ("caller","set_active_member","set_active_sites","set_active_icall",
                    "component_spec","component_sites","component_wrapper","component_icall","sprite_renderer_type",
                    "renderer_get","renderer_set","renderer_field","get_material_site","get_material_member",
                    "get_material_wrapper","get_material_icall","material_type","material_field","material_semantics"))==
                (0x06003d0b,0x0a00015d,((0x21b0df,0x04004437,"argument"),(0x21b0ee,0x04004438,"not_argument"),
                    (0x21b0fa,0x04004439,"false")),0x06000489,0x2b00001b,((0x21b10c,0x04004437),(0x21b122,0x04004438)),
                    0x0600046a,0x06000469,0x01000010,0x06003ce5,0x06003ce6,0x04004452,
                    0x21b133,0x0a0002f4,0x060005d5,0x0600059f,0x01000013,0x0400445b,"renderer_instance_not_shared"),
                "invalid original SetSprites renderer and material proof")
    if player_find_proof is not None and "plane_player_activation" in player_find_proof:
        require(unity_registry and arena_ref_writes and ref_types.get("0x02000a91")=="PlanePlayerAnimationController"
                and all(ref_types.get(t)==externals.get(t)==n for t,n in
                        (("0x01000003","UnityEngine.Transform"),("0x01000012","UnityEngine.GameObject")))
                and player_find_proof["plane_player_activation"]=={
                    "caller":0x060040b8,"owner":0x02000a91,
                    "sites":((0x231470,0x231476,0x04004764,0),(0x231481,0x231487,0x04004765,0),
                             (0x231492,0x231498,0x04004766,0),(0x2314b2,0x2314b8,0x04004775,1)),
                    "engine":(0x06000360,0x06000489)},"invalid original plane player activation proof")
    if player_find_proof is not None and "player_startdead" in player_find_proof:
        require(ref_types.get("0x02000a1d")=="LevelPlayerController"
                and ref_types.get("0x01000012")=="UnityEngine.GameObject"
                and externals.get("0x01000012")=="UnityEngine.GameObject"
                and player_find_proof["player_startdead"]=={
                    "method":0x06003d66,"owner":0x02000a1d,"sites":(0x21d205,0x21d20b),
                    "core":(0x06000360,0x06000489),"disabled":0,"covers_original_death_effect":False},
                "invalid original StartDead owner and activation proof")
    if player_find_proof is not None and "pause_children" in player_find_proof:
        require("pause_state" in player_find_proof and unity_registry and arena_ref_writes
                and ref_types.get("0x020009c8")=="AbstractPausableComponent"
                and {0x06003aed,0x06003ae7}<=methods.keys()
                and "0x02b00010" not in ref_types and "0x02d00010" not in ref_types
                and all(x.get("tag") not in ("0x02b00010","0x02d00010") for x in (array_types or {}).values())
                and player_find_proof["pause_children"]=={
                    "class":0x020009ca,"base":0x020009c8,"field":0x040042a6,"closed":"1512050112a720",
                    "cctor":0x06003aed,"add":0x06003ae7,
                    "body_sha":("b76ca4cc70e13de75be9a057629cf54d9e45d4372863bb50c0ac2b2f05405dd8",
                                "6196b38dffc0f3917da78362585e3a37005b5c24af09d50e59d1c42813d6b821"),
                    "sites":(0x210b5c,0x210b61,0x210993,0x210999),
                    "beforefieldinit":True,"covers_remove_or_event_dispatch":False},
                "invalid original PauseManager closed children receipt")
    if player_find_proof is not None and "pause_state" in player_find_proof:
        require(enum32.get("0x020009cb")=="08" and player_find_proof["pause_state"]=={
                    "field":0x040042a4,"owner":0x020009ca,"enum":0x020009cb,"values":(0,1),"cctor":0x06003aed,
                    "reads":PAUSE_STATE_READS,"writes":PAUSE_STATE_WRITES,"requires_real_cctor":True,
                    "covers_cross_assembly_writes":False,"covers_unpause_execution":False},
                "invalid original PauseManager.state linked receipt")
    if player_find_proof is not None and "ground_center_components" in player_find_proof:
        p=player_find_proof["ground_center_components"]
        require("ground_center_offset" in player_find_proof and unity_registry and arena_ref_writes and
                isinstance(p,dict) and p.get("wrapper")==0x06000363 and p.get("fast")==0x06000362
                and p.get("covers_original_registry_materialization") is False and
                ref_types.get("0x02000a1f")=="LevelPlayerMotor" and
                isinstance(p.get("slots"),dict) and isinstance(p.get("fields"),dict) and
                set(p["slots"])=={0x06003b1d,0x06003d58} and
                set(p["fields"])=={"0x040042d0","0x040044aa","0x040044bb"},
                "invalid original ground center cached component proof")
        for method,key,site,spec,target in ((0x06003b1d,"0x040042d0",0x211e06,0x2b000087,0x0100000a),
                                            (0x06003d58,"0x040044aa",0x21cd4c,0x2b000015,0x02000a1f)):
            f=p["fields"][key]
            require(p["slots"][method]==dict(site=site,spec=spec,field=int(key,16),result=target,
                       offset=f.get("offset"),payload_bytes=f.get("object_size")),
                    "invalid original ground center cached component site")
        require(all((fields or {}).get(k)==v for k,v in p["fields"].items()),
                "invalid original ground center cached component field layout")
    if player_find_proof is not None and "ground_center_offset" in player_find_proof:
        require("player_startdead_position" in player_find_proof and unity_registry and
                externals.get("0x0100000a")==ref_types.get("0x0100000a")=="UnityEngine.BoxCollider2D" and
                value_types.get("0x01000008")==12 and value_types.get("0x0100000b")==8 and vector2_math=="0x0100000b" and
                player_find_proof["ground_center_offset"]=={
                    "method":0x06003d5d,"sites":(0x21ce28,0x21ce3b),"member":0x0a0003b8,
                    "collider_getter":0x06003b1d,"wrapper":0x060001e5,"injected":0x060001f9,
                    "gravity_getter":0x06003d8c,"vector_bytes":8,"covers_runtime_geometry":False} and
                player_find_proof.get("ground_center_vector3")=={
                    "zero":0x060008f2,"zero_bits":(0,0,0),"cctor":0x06000908,"ctor":0x060008c4,"add":0x060008fc},
                "invalid original ground center offset/vector proof")
    if player_find_proof is not None and "level_player_death" in player_find_proof:
        center=methods.get(0x06003d5d,{})
        require(all(k in player_find_proof for k in ("player_startdead","player_startdead_position","player_revive_slots"))
                and ref_types.get("0x02000a1d")=="LevelPlayerController" and
                tuple(center.get(k) for k in ("assembly","declaring_type_token","name","signature_hex","is_virtual"))==
                ("Assembly-CSharp.dll","0x02000a1d","get_center","20001121",True)
                and player_find_proof["level_player_death"]=={
                    "method":0x06003d64,"owner":0x02000a1d,"world":(0x21d0ba,0x21d0ec),
                    "y_read":(0x21d0d3,0x21d0e1,0x21d0f4),"y_store":0x21d101,"project":0x21d119,
                    "center_site":0x21d0d9,"center_declaration":0x06003b1f,"center_method":0x06003d5d,
                    "revive_delta":-0x129},"invalid original ground LevelPlayerController.OnDeath proof")
    if player_find_proof is not None and "plane_player_death" in player_find_proof:
        require(all(k in player_find_proof for k in ("player_startdead","player_startdead_position",
                                                   "player_revive_slots","pause_state"))
                and ref_types.get("0x02000a99")=="PlanePlayerController"
                and player_find_proof["plane_player_death"]=={
                    "method":0x06004105,"owner":0x02000a99,"world_site":0x233a30,"project_site":0x233a35,
                    "field":0x040047a4,"factory_flags":(1,1),"revive_delta":0x167f3,
                    "pause_site":0x233a73,"unpause_site":0x233a7e},
                "invalid original normal PlanePlayerController.OnDeath proof")
    if player_find_proof is not None and "arcade_player_death" in player_find_proof:
        require(all(k in player_find_proof for k in ("player_startdead","player_startdead_position","player_revive_slots"))
                and ref_types.get("0x020009dd")=="ArcadePlayerController"
                and player_find_proof["arcade_player_death"]=={
                    "method":0x06003b90,"owner":0x020009dd,"world_site":0x2139b0,"project_site":0x2139b5,
                    "field":0x04004317,"factory_flags":(0,1),"revive_delta":-0x988d},
                "invalid original ArcadePlayerController.OnDeath proof")
    if player_find_proof is not None and "plane_player_startdead" in player_find_proof:
        require(all(k in player_find_proof for k in ("player_startdead","player_startdead_position","player_revive_slots"))
                and ref_types.get("0x02000a99")=="PlanePlayerController"
                and player_find_proof["plane_player_startdead"]=={
                    "method":PLANE_STARTDEAD,"owner":0x02000a99,"site_delta":PLANE_STARTDEAD_DELTA,
                    "death_effect_field":0x040047a4,"factory_plane_flag":True,
                    "requires_ground_shared_engine_and_slot_proofs":True},
                "invalid original PlanePlayerController.StartDead proof")
    if player_find_proof is not None and "player_startdead_position" in player_find_proof:
        proof=player_find_proof["player_startdead_position"]
        require("player_startdead" in player_find_proof and isinstance(proof,dict) and
                tuple(proof.get(k) for k in ("method","world_site","y_sites","conversion_site","offset_bits","local"))==
                (0x06003d66,0x21d216,(0x21d21f,0x21d22a),0x21d242,0x447a0000,0) and
                (camera_values or {}).get("UnityEngine.Vector3")=="0x01000008" and
                vector2_math=="0x0100000b" and ref_types.get("0x01000003")=="UnityEngine.Transform",
                "invalid original StartDead position proof")
    if player_find_proof is not None and "player_revive_field" in player_find_proof:
        p=player_find_proof["player_revive_field"]
        require(isinstance(p,dict) and ref_types.get("0x02000a09")=="PlayerDeathEffect" and
                ref_types.get("0x020009d3")=="OnReviveHandler" and value_types.get("0x01000008")==12 and
                tuple(p.get(k) for k in ("owner","delegate","invoke","cas","native_cas","payload_bytes",
                    "covers_field_layout","covers_event_execution","covers_runtime_instantiation"))==
                (0x02000a09,0x020009d3,0x06003b3d,0x2b000288,0x060038c4,92,True,False,False) and
                p.get("field_abi")=={0x0400440c:{"name":"OnPreReviveEvent","offset":84,"width":4},
                                     0x0400440d:{"name":"OnReviveEvent","offset":88,"width":4}} and
                isinstance(p.get("assembly_sha256"),str) and re.fullmatch(r"[0-9a-f]{64}",p["assembly_sha256"]) and
                p.get("dispatch")=={m:dict(field=row[1],first_read=row[2],reload=row[3],invoke=row[4],explicit_clear=row[6],
                   argument="controller_center" if row[0]=="ReviveOutOfFrame" else "effect_world_position")
                   for m,row in PLAYER_REVIVE_DISPATCH.items()},
                "invalid original player revive field proof")
    if player_find_proof is not None and "weapon_prefabs_enum" in player_find_proof:
        p=player_find_proof["weapon_prefabs_enum"]
        require(isinstance(p,dict) and ref_types.get("0x02000a40")=="WeaponPrefabs" and enum32.get("0x02000357")=="08" and
                tuple(p.get(k) for k in ("method","owner","local_signature","enum","array_site","array_local","array_brand",
                    "enum_storage","enum_order","enum_count","enum_wrapper","enum_methodspec","array_element_site",
                    "array_length_site","covers_culture_sensitive_filter"))==
                (0x06003e93,0x02000a40,WEAPON_PREFABS_LOCALS,0x02000357,0x223bb9,1,"Weapon[]","signed_int32",
                    "unsigned_word_order",24,0x06000aff,0x2b00029b,0x223bc8,0x223bfd,False) and
                WEAPON_ENUM_ARRAY not in ref_types and WEAPON_ENUM_ARRAY not in value_types and
                all(v.get("tag")!=WEAPON_ENUM_ARRAY for v in (array_types or {}).values()),
                "invalid original WeaponPrefabs enum-array proof")
    if player_find_proof is not None and "weapon_prefabs_dictionary" in player_find_proof:
        p=player_find_proof["weapon_prefabs_dictionary"]
        require(isinstance(p,dict) and unity_registry and arena_ref_writes and
                ref_types.get("0x02000a40")=="WeaponPrefabs" and ref_types.get("0x02000a5d")=="AbstractLevelWeapon" and
                enum32.get("0x02000357")=="08" and
                tuple(p.get(k) for k in ("owner","field","field_signature","closed_signature","key_type","value_type",
                    "serial_owner_ctor","alloc","publish","get","set","direct_uses","covers_dictionary_runtime"))==
                (0x02000a40,0x040045a8,"0615122502118d5c12a974","15122502118d5c12a974",0x02000357,0x02000a5d,
                    0x06003e92,(0x06003e93,0x223baf,0x0a000ae3,0x06000c6f),(0x06003e93,0x223bb4),
                    (0x06003e94,0x223c0d,0x0a000ae4,0x06000c8d),(0x06003e95,0x223d8b,0x0a000ae5,0x06000c8e),
                    {0x06003e93:((0x223bb4,"stfld"),),0x06003e94:((0x223c07,"ldfld"),),
                     0x06003e95:((0x223d84,"ldfld"),)},False) and
                WEAPON_DICTIONARY not in ref_types and WEAPON_DICTIONARY not in value_types and
                all(v.get("tag")!=WEAPON_DICTIONARY for v in (closed_lists or {}).values()),
                "invalid original WeaponPrefabs dictionary proof")
    if player_find_proof is not None and "player_weapon_levelinit" in player_find_proof:
        p=player_find_proof["player_weapon_levelinit"]
        require(isinstance(p,dict) and ref_types.get("0x0200040f")=="PlayerLoadout" and
                ref_types.get("0x02000a39")=="LevelPlayerWeaponManager" and
                tuple(p.get(k) for k in ("method","local_signature","array_local","array_field","cctor","length","sites"))==
                (WEAPON_LEVELINIT,WEAPON_LEVELINIT_LOCALS,1,0x04001216,0x06000887,9,CURSE_WEAPON_SITES) and
                CURSE_WEAPON_ARRAY not in ref_types and CURSE_WEAPON_ARRAY not in value_types and
                all(v.get("tag")!=CURSE_WEAPON_ARRAY for v in (array_types or {}).values()),
                "invalid original WeaponManager Curse weapon array proof")
    if player_find_proof is not None and "player_revive_position" in player_find_proof:
        require(player_find_proof["player_revive_position"]=={
                    "sites":{m:r[0] for m,r in PLAYER_REVIVE_POSITION.items()},"member":0x17c,
                    "core_wrapper":0x0600113b,"core_native":0x0600113d,"covers_live_physics":False} and
                ref_types.get("0x01000003")=="UnityEngine.Transform" and value_types.get("0x01000008")==12,
                "invalid original player revive position proof")
    if player_find_proof is not None and "player_revive_slots" in player_find_proof:
        p=player_find_proof["player_revive_slots"]
        require(isinstance(p,dict) and "player_startdead" in player_find_proof and
                ref_types.get("0x020009d3")=="OnReviveHandler" and
                ref_types.get("0x02000a09")=="PlayerDeathEffect" and
                tuple(p.get(k) for k in ("caller","effect","delegate","ctor","invoke","signature_hex","sites",
                    "event_add","covers_event_slot_runtime","covers_callback_execution"))==
                (0x06003d66,0x02000a09,0x020009d3,0x06003b3c,0x06003b3d,"2001011121",
                    PLAYER_REVIVE_SITES,PLAYER_REVIVE_EVENTS,False,False) and
                p.get("targets")=={slot:{receiver:slot for receiver in (0x02000a1d,0x02000a99,0x020009dd)}
                    for slot in PLAYER_REVIVE_SITES} and
                all(tuple(methods.get(slot,{}).get(k) for k in ("assembly","declaring_type_token","name","signature_hex","is_static"))==
                    ("Assembly-CSharp.dll","0x020009d2",name,"2001011121",False) for slot,name in PLAYER_REVIVE_NAMES.items()),
                "invalid original player revive slot proof")
    if player_find_proof is not None and "player_death_field" in player_find_proof:
        proof=player_find_proof["player_death_field"]
        require(isinstance(proof,dict) and
                ref_types.get("0x02000ad3")=="PlayerStatsManager" and
                ref_types.get("0x02000ada")=="OnPlayerDeathHandler" and enum32.get("0x02000ac8")=="08" and
                tuple(proof.get(k) for k in ("owner","field","delegate","accesses"))==
                (0x02000ad3,0x04004919,0x02000ada,PLAYER_DEATH_FIELD_ACCESSES) and
                type(proof.get("payload_bytes")) is int and 4<=proof["payload_bytes"]<=65532 and
                not proof["payload_bytes"]&3 and type(proof.get("offset")) is int and
                0<=proof["offset"]<=proof["payload_bytes"]-4 and not proof["offset"]&3,
                "invalid original player death backing field proof")
    if player_find_proof is not None and "player_death_slot" in player_find_proof:
        proof=player_find_proof["player_death_slot"]
        targets=proof.get("targets") if isinstance(proof,dict) else None
        require(unity_registry and enum32.get("0x02000ac8")=="08" and isinstance(targets,dict)
                and set(targets)=={0x020009dd,0x02000a1d,0x02000a99}
                and ref_types.get("0x02000ada")=="OnPlayerDeathHandler"
                and ref_types.get("0x02000ad3")=="PlayerStatsManager"
                and tuple(proof.get(k) for k in ("caller","sites","declaration","delegate","ctor","invoke","event_add",
                    "signature_hex","covers_event_slot_runtime","covers_callback_execution"))==
                (0x06003b31,(0x2121d4,0x2121da,0x2121df),0x06003b35,0x02000ada,0x06004307,0x06004308,
                 0x060042bd,"20010111ab20",False,False)
                and all(reachable_base(f"0x{receiver:08x}",methods.get(method,{}).get("declaring_type_token"),
                                       base_prefixes)
                        and tuple(methods[method].get(k) for k in ("assembly","name","signature_hex","is_static"))==
                        ("Assembly-CSharp.dll","OnDeath","20010111ab20",False)
                        for receiver,method in targets.items()),
                "invalid original controller PlayerId death-slot proof")
    if player_find_proof is not None and "factory_levelinit" in player_find_proof:
        levelinit=player_find_proof["factory_levelinit"]
        require(levelinit=={"offset":0x211cf3,"declaration":0x06003b31,
                    "targets":{0x02000a1d:0x06003d63,0x02000a99:0x06004102,0x020009dd:0x06003b8f}}
                and {0x06003b0f,0x06003b31,*levelinit["targets"].values()}<=methods.keys()
                and "factory_instantiate" in player_find_proof,
                "invalid original player factory LevelInit virtual slot")
    if player_find_proof is not None and "factory_spawn_position" in player_find_proof:
        require(player_find_proof["factory_spawn_position"]=={"offset":0x211ce5,"member":0x17c,
                "core_wrapper":0x0600113b,"core_native":0x0600113d} and 0x06003b0f in methods and
                ref_types.get("0x01000003")==externals.get("0x01000003")=="UnityEngine.Transform" and
                externals.get("0x01000008")=="UnityEngine.Vector3" and value_types.get("0x01000008")==12,
                "invalid original player factory spawn position proof")
    if player_find_proof is not None and "puzzle_layout" in player_find_proof:
        puzzle=player_find_proof["puzzle_layout"]
        require("save_slot" in player_find_proof and isinstance(puzzle,dict) and
                puzzle.get("playerdata_puzzle_layout_verified") is True and
                tuple(puzzle.get(k) for k in ("owner","field","offset","payload_bytes","int32_array_stride")) ==
                (0x0200040b,0x040017cf,16,104,4) and "0x02e00007" not in ref_types and
                "0x02e00007" not in (value_types or {}) and
                all(a.get("tag")!="0x02e00007" for a in (array_types or {}).values()),
                "invalid original PlayerData puzzle layout")
    if coin_progress_binding is not None:
        require(arena_ref_writes,"coin progression requires checked arena writes")
        validate_coin_progress_binding(coin_progress_binding,methods,fields,object_sizes,ref_types)
    if player_find_proof is not None and "dialoguer_initialize" in player_find_proof:
        expected={"method":0x060045f7,
                  "body_sha256":"92fb0458eed103ec24f55a3880f5244b2dfbd1159fde2bbc63becc55a840506d",
                  "verified_native_initialize_shape":True,"event_instance_bytes":32,"data_instance_bytes":12,
                  "subscriptions":tuple((0x0600460d+3*i,0x06004665+4*i,0x0600464d+3*i,0x02000b63+i,
                                         0x04004c62+i) for i in range(8)),
                  "requires_original_resources":True,"requires_delegate_binding":True,"runs_handler_bodies":False}
        require(arena_ref_writes and player_find_proof["dialoguer_initialize"]==expected,
                "invalid original Dialoguer.Initialize native receipt")
    if dialogue_progress_proof is not None:
        require(arena_ref_writes and managed_strings,"dialogue statics require the checked string arena")
        validate_playerdata_dialogue_receipt(dialogue_progress_proof,methods,fields,object_sizes,ref_types)
    if level_progress_binding is not None:
        require(arena_ref_writes,"original level manager requires typed arena reference stores")
        validate_level_progress_binding(level_progress_binding,methods,fields,object_sizes,ref_types)
    if map_progress_proof is not None:
        require(arena_ref_writes,"map progression requires checked arena writes")
        validate_map_progress_proof(map_progress_proof,methods,fields,object_sizes,ref_types,
                                    closed_lists,array_types,value_types)
    if player_find_proof is not None and "inventory" in player_find_proof:
        require(arena_ref_writes,"inventory layout requires checked arena writes")
        validate_player_inventory_proof(player_find_proof["inventory"],methods,fields,object_sizes,
                                        ref_types,closed_lists,array_types,value_types)
    if player_find_proof is not None and "playerdata_lists" in player_find_proof:
        require(arena_ref_writes,"PlayerData list proof needs checked arena writes")
        validate_playerdata_list_proof(player_find_proof["playerdata_lists"],fields,object_sizes,ref_types,
                                       closed_lists,array_types,value_types)
        puzzle_array=player_find_proof["playerdata_lists"].get("puzzle_array")
        if puzzle_array is not None:
            require("puzzle_layout" in player_find_proof and puzzle_array=={
                "element":0x01000090,"field":0x040017cf,"count":3,"sites":tuple(PLAYERDATA_PUZZLE_ARRAY)},
                "invalid original PlayerData puzzle array proof")
    if player_find_proof is not None and "puzzle_random" in player_find_proof:
        require("puzzle_array" in player_find_proof.get("playerdata_lists",{}) and
                player_find_proof["puzzle_random"]=={"caller":0x06000e89,"callsite":0x92708,
                    "member":0x0a000172,"wrapper":0x06000b40,"native_draw":0x06000b41,"draw_count":3,
                    "min_inclusive":0,"max_exclusive":"current_closed_int32_list_size",
                    "state_word_count":4,"covers_native_state_transitions":False},
                "invalid original PlayerData puzzle native RNG proof")
    if player_find_proof is not None and "save_slot" in player_find_proof:
        shape=player_find_proof["save_slot"]
        slot=methods.get(0x06000e88,{})
        require(shape.get("original_playerdata_slot_verified") is True and
                (shape.get("method"),shape.get("save_files_reads"),shape.get("key_array_reads"),
                 shape.get("new_typed_array"),shape.get("save_files_publish")) ==
                (0x06000e88,(0x92614,0x9261e,0x92649,0x92666,0x92677,0x9268a,0x92696),
                 (0x92625,0x92631,0x9265a),0x92638,0x9263d) and "save_index" in player_find_proof and
                (slot.get("assembly"),slot.get("declaring_type_token"),slot.get("type"),
                 slot.get("name"),slot.get("signature_hex"),slot.get("is_static")) ==
                ("Assembly-CSharp.dll","0x0200040b","PlayerData","GetDataForSlot","000112902c08",True)
                and ref_types.get("0x0200040b")=="PlayerData" and
                "0x02d00003" not in ref_types and "0x02d00003" not in (value_types or {}),
                "invalid original PlayerData save-slot static layout proof")
    if player_find_proof is not None and "save_index" in player_find_proof:
        save_get = methods.get(0x06000e83, {})
        steps = save_get.get("instructions") or []
        owner = "0x0200040b"
        require(player_find_proof["save_index"] == {"getter":0x06000e83,"setter":0x06000e84,
                "cctor":0x06000edc,"index_field":0x040017bb,"keys_field":0x040017b7,
                "clamp_member":0x0a0001f9,"key_count":3} and
                (save_get.get("assembly"),save_get.get("declaring_type_token"),
                 save_get.get("type"),save_get.get("name"),save_get.get("signature_hex"),
                 save_get.get("is_static"),save_get.get("body_status"),save_get.get("exception_handlers")) ==
                ("Assembly-CSharp.dll",owner,"PlayerData","get_CurrentSaveFileIndex","000008",True,"decoded",[])
                and [(x.get("offset"),x.get("opcode")) for x in steps] ==
                [(0x925b4,"ldsfld"),(0x925b9,"ldc.i4.0"),(0x925ba,"ldsfld"),(0x925bf,"ldlen"),
                 (0x925c0,"conv.i4"),(0x925c1,"ldc.i4.1"),(0x925c2,"sub"),(0x925c3,"call"),(0x925c8,"ret")],
                "invalid original PlayerData save-index getter")
        for index,rid,name in ((0,0x17bb,"_CurrentSaveFileIndex"),(2,0x17b7,"SAVE_FILE_KEYS")):
            field=steps[index].get("operand") or {}
            require((field.get("kind"),field.get("table"),field.get("rid"),field.get("declaring_type_token"),
                     field.get("symbol")) == ("metadata_token","Field",rid,owner,"PlayerData::"+name),
                    "invalid original PlayerData static field")
        clamp=steps[7].get("operand") or {}
        require((clamp.get("kind"),clamp.get("table"),clamp.get("rid"),clamp.get("symbol"),
                 clamp.get("signature_hex"),clamp.get("scope_assembly"),clamp.get("scope_public_key_token")) ==
                ("metadata_token","MemberRef",0x1f9,"UnityEngine.Mathf::Clamp","000308080808",
                 "UnityEngine.CoreModule",""),"invalid original PlayerData Mathf.Clamp overload")
    if player_find_proof is not None and "stats_chalice_history" in player_find_proof:
        from tools.cuphead_builder.cuphead_chalice_history_proof import receipt
        require(player_find_proof["stats_chalice_history"]==receipt() and
                ref_types.get("0x02000acb")=="PlayerManager" and
                all(t in methods for t in (0x06004280,0x06001290,0x0600425b,0x060042c8)),
                "invalid original Chalice history storage proof")
    if player_find_proof is not None and "persistent_awake" in player_find_proof:
        from tools.cuphead_builder.cuphead_persistent_awake_proof import receipt
        require(player_find_proof["persistent_awake"]==receipt() and {0x06000d96,0x0600443c}<=methods.keys() and
                ref_types.get("0x020003ed")=="Cuphead" and ref_types.get("0x02000afc")=="SceneLoader" and
                ref_types.get("0x01000012")=="UnityEngine.GameObject" and unity_registry,
                "invalid original persistent Awake proof")
    if player_find_proof is not None and "boot_resource" in player_find_proof:
        from tools.cuphead_builder.cuphead_startup_prefab_source import resource_receipt
        require(player_find_proof["boot_resource"]==resource_receipt() and 0x06000d92 in methods and
                ref_types.get("0x020003ed")=="Cuphead" and ref_types.get("0x01000012")=="UnityEngine.GameObject"
                and managed_strings and unity_registry,"invalid original Cuphead.Init resource proof")
    if player_find_proof is not None and "first_start_factory" in player_find_proof:
        from tools.cuphead_builder.cuphead_first_start_proof import (
            BODIES,CAPTURE,ENUMERATOR_TAG,ITERATOR_NAME,ITERATOR_TAG,factory_receipt,verify_archive)
        require(player_find_proof["first_start_factory"]==factory_receipt() and
                set(roots)=={0x06000d9d} and not factories and BODIES.keys()<=methods.keys() and arena_ref_writes and
                ref_types.get(ITERATOR_TAG)==ITERATOR_NAME and
                ref_types.get(ENUMERATOR_TAG)=="System.Collections.IEnumerator" and
                ref_types.get("0x020003ee")=="CupheadStartScene" and
                (object_sizes or {}).get(ITERATOR_TAG)==92 and
                (fields or {}).get(CAPTURE)=={"owner":ITERATOR_NAME,"owner_token":ITERATOR_TAG,
                    "symbol":ITERATOR_NAME+"::$this","signature_hex":"06128fb8","offset":76,"object_size":92},
                "invalid original first Start factory proof")
        try:
            verify_archive(methods)
        except ValueError as exc:
            raise Unsupported("invalid original first Start factory source") from exc
    if player_find_proof is not None and "first_awake" in player_find_proof:
        from tools.cuphead_builder.cuphead_first_awake_proof import receipt
        require(player_find_proof["first_awake"]==receipt() and {0x06000d9b,0x06000d92}<=methods.keys()
                and ref_types.get("0x020003ee")=="CupheadStartScene" and unity_registry,
                "invalid original first Awake scene proof")
    if player_find_proof is not None and "boot_statics" in player_find_proof:
        from tools.cuphead_builder.cuphead_boot_statics_proof import receipt, SOURCES
        require(player_find_proof["boot_statics"]==receipt() and SOURCES.keys()<=methods.keys() and
                ref_types.get("0x020003ed")=="Cuphead" and unity_registry,
                "invalid original Cuphead bootstrap static fields")
    if player_find_proof is not None and "dlc_statics" in player_find_proof:
        from tools.cuphead_builder.cuphead_dlc_statics_proof import receipt
        dlc=player_find_proof["dlc_statics"]
        late=dlc.get("before_field_init")
        require(type(late) is bool and dlc==receipt(late) and {0x06003a6c,0x060042c8,0x060042e6}<=methods.keys()
                and ref_types.get("0x020009ba")=="DLC" and managed_strings,
                "invalid original DLC readonly string proof")
    if player_find_proof is not None and "triggers_statics" in player_find_proof:
        from tools.cuphead_builder.cuphead_triggers_static_proof import receipt
        trigger=player_find_proof["triggers_statics"]
        late=trigger.get("before_field_init")
        require(type(late) is bool and trigger==receipt(late) and {0x06003a6d,0x060042c8,0x060042e6}<=methods.keys()
                and ref_types.get("0x020009bb")=="Triggers",
                "invalid original Triggers static field proof")
    if player_find_proof is not None and "dice_palace_statics" in player_find_proof:
        from tools.cuphead_builder.cuphead_dice_palace_static_proof import receipt
        dice=player_find_proof["dice_palace_statics"]
        late=dice.get("before_field_init")
        require(type(late) is bool and dice==receipt(late) and {0x060042c8,0x06001d5f}<=methods.keys() and
                ref_types.get("0x020005d4")=="DicePalaceMainLevelGameInfo" and
                "0x02e00007" not in ref_types and "0x02e00007" not in (value_types or {}) and
                all(a.get("tag")!="0x02e00007" for a in (array_types or {}).values()),
                "invalid original Dice Palace static field proof")
    if player_find_proof is not None and "stats_invincibility" in player_find_proof:
        require(player_find_proof["stats_invincibility"]=={
                    "field":0x040048fd,"get":0x0600428d,"set":0x0600428e,
                    "zero_initialized":True,"byte_width":1} and
                {0x0600428d,0x0600428e}<=methods.keys() and
                ref_types.get("0x02000ad3")=="PlayerStatsManager",
                "invalid original invincibility storage proof")
    if player_find_proof is not None and "veggies_stats_loss" in player_find_proof:
        require(player_find_proof["veggies_stats_loss"]=={
                    "receiver":0x020002ed,"target":0x06001302,"caller":0x060012f3,"site":0x4da99} and
                {"stats_level_events","stats_invincibility"}<=player_find_proof.keys() and
                {0x060012f3,0x06001302,0x060042ce}<=methods.keys() and unity_registry and
                base_prefixes.get("0x020002ed")=="0x02000491" and
                tuple(methods[0x06001302].get(k) for k in ("assembly","declaring_type_token","name",
                        "signature_hex","is_static","is_virtual","exception_handlers"))==
                ("Assembly-CSharp.dll","0x02000491","OnLose","200001",False,True,[]) and
                [(i.get("opcode"),i.get("bytes")) for i in methods[0x06001302].get("instructions",())]
                ==[("ret","2a")],
                "invalid original Root Pack loss dispatch receipt")
    if player_find_proof is not None and "stats_level_events" in player_find_proof:
        require(player_find_proof["stats_level_events"]=={
                    "verified_closed_action_subscriptions":2,"verified_symmetric_cleanup":2,
                    "covers_levelinit_execution":False,"covers_callback_execution":False} and
                "level_current" in player_find_proof and unity_registry and
                ref_types.get("0x02000ad3")=="PlayerStatsManager" and
                ref_types.get("0x02000491")=="Level" and PLAYER_STATS_ACTION[4:] not in ref_types,
                "invalid original stats Level event proof")
    if player_find_proof is not None and "level_current" in player_find_proof:
        require(player_find_proof["level_current"]=={"getter":0x06001269,"setter":0x0600126a,"field":0x04001bda}
                and {0x06001269,0x0600126a}<=methods.keys() and ref_types.get("0x02000491")=="Level",
                "invalid original Level.Current static field proof")
    if player_find_proof is not None and "factory_instantiate" in player_find_proof:
        require(player_find_proof["factory_instantiate"]=={
                0x211c9a:(0x282,0x02000a1d),0x211cb4:(0x283,0x02000a99),0x211cce:(0x284,0x020009dd)}
                and 0x06003b0f in methods and
                all(ref_types.get(tok)==name and reachable_base(tok,PLAYER_FIND_ELEMENT,base_prefixes)
                    for tok,name in (("0x02000a1d","LevelPlayerController"),("0x02000a99","PlanePlayerController"),
                                     ("0x020009dd","ArcadePlayerController"))),
                "invalid original player factory instantiation proof")
    if player_find_proof is not None and "factory_retro_cast" in player_find_proof:
        require(player_find_proof["factory_retro_cast"]=={"offset":0x211cc4,"type":0x02000251} and
                ref_types.get("0x02000251")=="RetroArcadeLevel" and ref_types.get("0x02000491")=="Level" and
                base_prefixes.get("0x02000251")=="0x02000491" and 0x06003b0f in methods,
                "invalid original factory castclass proof")
    if player_find_proof is not None and "random_range" in player_find_proof:
        require(player_find_proof["random_range"]=={"offset":0x7dd74,"member":0x0a000172}
                and 0x06000aa3 in methods,"invalid original Rand.Bool integer Range proof")
    if player_find_proof is not None and "camera_levelinit" in player_find_proof:
        require(player_find_proof["camera_levelinit"]==dict(method=0x06004228,managed_getter=0x06000956,
                field="0x040048a5",position_reads=(0x239eeb,0x239f1f))
                and all(t in methods for t in (0x06004228,0x06000956)),
                "invalid original camera LevelInit receipt")
    if player_find_proof is not None and "multiplayer_read" in player_find_proof:
        require(player_find_proof["multiplayer_read"]=={"offset":0x4b79d,"field":0x040048c2,"solo_branch":0x4b8b1},
                "invalid original PlayerManager.Multiplayer read proof")
    if player_find_proof is not None and "chalice_accessors" in player_find_proof:
        require(player_find_proof["chalice_accessors"]=={"field":0x1c11,"getter":0x0600129d,"setter":0x0600129e}
                and "arrays" in player_find_proof and 0x0600129d in methods and 0x0600129e in methods,
                "invalid original packed Boolean array accessors")
    if platform_addchild_dispatch is not None:
        require(unity_registry and isinstance(platform_addchild_dispatch,dict)
                and set(platform_addchild_dispatch)=={"offset","declaration","targets","abstract_receiver_types"}
                and platform_addchild_dispatch["offset"]==0x21e5d0
                and platform_addchild_dispatch["declaration"]==0x06000ff2
                and ref_types.get("0x0200043c")=="LevelPlatform"
                and ref_types.get("0x01000003")=="UnityEngine.Transform"
                and externals.get("0x01000003")=="UnityEngine.Transform",
                "invalid original platform AddChild dispatch proof")
        routes=platform_addchild_dispatch["targets"]
        abstract=platform_addchild_dispatch["abstract_receiver_types"]
        require(isinstance(routes,dict) and isinstance(abstract,tuple) and len(routes)+len(abstract)<=32
                and (routes.get(0x0200043c)==0x06000ff2 or 0x0200043c in abstract)
                and bool(routes) and len(abstract)==len(set(abstract)) and not (set(routes)&set(abstract)),
                "original platform dispatch proof lacks a unique concrete receiver map")
        for receiver in (*routes,*abstract):
            require(type(receiver) is int and 0x02000001<=receiver<=0x02ffffff,
                    "invalid original platform receiver token")
            tag=f"{receiver:#010x}"
            require(tag in ref_types and reachable_base(tag,"0x0200043c",base_prefixes),
                    "original platform dispatch receiver does not inherit the verified base")
        for receiver,method in routes.items():
            row=methods.get(method,{})
            owner=row.get("declaring_type_token")
            require(type(method) is int and 0x06000001<=method<=0x06ffffff
                    and row.get("assembly")=="Assembly-CSharp.dll" and row.get("name")=="AddChild"
                    and row.get("signature_hex")=="200101120d" and row.get("is_virtual") is True
                    and row.get("is_static") is False and row.get("body_status")=="decoded"
                    and owner in ref_types and ref_types[owner]==row.get("type")
                    and reachable_base(f"{receiver:#010x}",owner,base_prefixes)
                    and reachable_base(owner,"0x0200043c",base_prefixes),
                    "original platform dispatch target has unverified method or owner")
    if raycast_debug_proof is not None:
        try:
            from .cuphead_raycast_debug import PROOF, WRAPPER, exact_record
        except ImportError:
            from cuphead_raycast_debug import PROOF, WRAPPER, exact_record
        require(raycast_debug_proof == PROOF and WRAPPER in methods and raycast_color_proof is not None
                and externals.get(BOUNDS_ABI["vec3"])=="UnityEngine.Vector3"
                and value_types.get(BOUNDS_ABI["vec3"])==12,
                "raycast Debug.DrawLine needs original overload, Color and Vector3 ABI")
        exact_record(methods[WRAPPER])
    require(type(nullable_float) is bool and NULLABLE_F32_TAG not in value_types and NULLABLE_F32_TAG not in ref_types,
            "invalid reserved Nullable<Single> compiler type")
    if nullable_float:
        value_types = value_types | {NULLABLE_F32_TAG: 8}
        require(all(methods[t].get("assembly") == "Assembly-CSharp.dll" for t in roots),
                "Nullable<Single> lowering only accepts the audited game module's TypeSpec")
    require(vector2_math is None or (externals.get(vector2_math) == "UnityEngine.Vector2"
                                     and value_types.get(vector2_math) == 8),
            "invalid verified Vector2 math ABI")
    if player_input_awake_proof is not None:
        require(isinstance(player_input_awake_proof,tuple) and len(player_input_awake_proof)==2
                and all(type(n) is int and n>=0 for n in player_input_awake_proof)
                and tuple(roots)==(PLAYER_INPUT_AWAKE,) and unity_registry and arena_ref_writes
                and ref_types.get("0x02000ac9")=="PlayerInput"
                and ref_types.get("0x0200035c")=="AbstractMonoBehaviour"
                and ref_types.get("0x020009d2")=="AbstractPlayerController"
                and base_prefixes.get("0x02000ac9")=="0x0200035c",
                "original PlayerInput.Awake requires exact root, raw proof, and typed registry prefix")
        check_player_input_awake_sites(methods,ref_types,player_input_awake_proof)
        binding = (fields or {}).get("0x040048b7",{})
        require(binding.get("owner_token")=="0x02000ac9" and binding.get("owner")=="PlayerInput"
                and binding.get("symbol")=="PlayerInput::player" and binding.get("signature_hex")=="0612a748",
                "original PlayerInput.Awake requires exact managed player field")
    if raycast_platform_proof is not None:
        require(isinstance(raycast_platform_proof,dict)
                and set(raycast_platform_proof) in ({"offset","target","instantiation_hex"},
                                                    {"offset","target","instantiation_hex","grounded_offset"})
                and ("grounded_offset" not in raycast_platform_proof
                     or type(raycast_platform_proof["grounded_offset"]) is int
                     and raycast_platform_proof["grounded_offset"]>=0)
                and raycast_platform_proof["target"]==RAYCAST_PLATFORM_TARGET
                and type(raycast_platform_proof["offset"]) is int and raycast_platform_proof["offset"]>=0
                and isinstance(raycast_platform_proof["instantiation_hex"],str)
                and unity_registry and ref_types.get(RAYCAST_PLATFORM_TARGET)=="LevelPlatform"
                and ref_types.get(RAYCAST_PLATFORM_OWNER)==externals.get(RAYCAST_PLATFORM_OWNER)=="UnityEngine.GameObject",
                "raycast platform requires exact raw proof and typed GameObject/LevelPlatform ABI")
        inst = bytes.fromhex(raycast_platform_proof["instantiation_hex"])
        require(inst[:3]==b"\x0a\x01\x12", "invalid raw platform signature")
        target,end = class_token_at(inst,3,allow_external=False)
        require(end==len(inst) and target==RAYCAST_PLATFORM_TARGET, "invalid raw platform type identity")
    if raycast_owner_math_proof is not None:
        require(raycast_owner_math_proof in ((0x06000360,0x06003efe),(0x06000360,0x06003efe,0x060009ba)) and unity_registry
                and all(externals.get(t)==ref_types.get(t)==n for t,n in (
                    ("0x01000016","UnityEngine.Collider2D"),("0x01000012","UnityEngine.GameObject"))),
                "raycast owner/Abs requires exact original Collider2D and GameObject ABI")
    if raycast_world_position_proof is not None:
        require(raycast_world_position_proof == (0x0600113a,0x0600113c) and unity_registry
                and externals.get(BOUNDS_ABI["transform"]) == ref_types.get(BOUNDS_ABI["transform"]) == "UnityEngine.Transform"
                and externals.get(BOUNDS_ABI["vec3"]) == "UnityEngine.Vector3" and value_types.get(BOUNDS_ABI["vec3"]) == 12,
                "raycast world snapshot requires exact registered Transform, original wrapper and Vector3 ABI")
    if raycast_geometry is not None:
        require(vector2_math == "0x0100000b" and isinstance(raycast_geometry,dict)
                and set(raycast_geometry) == (RAYCAST_DIRECTIONS.keys() | {"addition"})
                and raycast_geometry["addition"] == (0,1)
                and all(isinstance(words,tuple) and len(words)==2
                        and all(type(w) is int and 0 <= w <= 0xffffffff for w in words)
                        for words in raycast_geometry.values()), "invalid audited raycast direction ABI")
        require(all(methods[t].get("assembly")=="Assembly-CSharp.dll" for t in roots),
                "raycast geometry needs exact game assembly scopes")
    require(type(level_world_activation) is bool, "level_world_activation must be Boolean")
    if level_world_activation:
        require(unity_registry and SETUP_COLLIDER in methods and ref_types.get("0x01000012") ==
                externals.get("0x01000012") == "UnityEngine.GameObject" and ref_types.get("0x02000491") == "Level"
                and ref_types.get(BOUNDS_ABI["owner"]) == "Bounds",
                "world activation requires exact Level, Bounds and GameObject bindings")
        setup_activation_site(methods[SETUP_COLLIDER])
    require(type(level_bounds_insert) is bool, "level_bounds_insert must be Boolean")
    if level_bounds_insert:
        require(unity_registry and SETUP_COLLIDER in methods and enum32.get("0x02000495") == "08"
                and ref_types.get("0x02000491") == "Level" and ref_types.get(BOUNDS_ABI["owner"]) == "Bounds"
                and ref_types.get(BOUNDS_ABI["box"]) == externals.get(BOUNDS_ABI["box"]) == "UnityEngine.BoxCollider2D"
                and BOUNDS_ABI["tag"] not in ref_types and BOUNDS_ABI["tag"] not in value_types,
                "Level Bounds insertion requires exact Side, Bounds and BoxCollider2D bindings")
        setup_bounds_add_site(methods[SETUP_COLLIDER])
        binding = (fields or {}).get("0x04001c3c", {})
        require(binding.get("owner") == "Bounds" and binding.get("owner_token") == BOUNDS_ABI["owner"]
                and binding.get("symbol") == "Bounds::colliders" and binding.get("signature_hex") == "06"+BOUNDS_ABI["spec"],
                "Level Bounds insertion requires the exact colliders field binding")
    require(type(bounds_positions) is bool, "invalid Bounds positions switch")
    if bounds_positions:
        slots = [(fields or {}).get(f"0x04{rid:06x}", {}) for rid, _ in BOUNDS_FIELDS.values()]
        require(all(type(f.get("object_size")) is int and type(f.get("offset")) is int for f in slots)
                and len({f["object_size"] for f in slots}) == 1
                and len({f["offset"] for f in slots}) == len(slots)
                and all(f.get("signature_hex") == sig for f, (_, sig) in zip(slots, BOUNDS_FIELDS.values())),
                "Bounds field layout must use distinct slots of one object")
        require(not factories and (tuple(roots) == (0x06001312,)
                or (level_bounds_insert and set(roots) <= {SETUP_COLLIDER,SETUP_COLLIDER-1,0x06001312})),
                "Bounds positions opt-in only lowers its original method or verified Level collider setup")
        require(unity_registry and ref_types.get(BOUNDS_ABI["owner"]) == "Bounds"
                and all(externals.get(BOUNDS_ABI[key]) == name for key, name in
                        (("rect", "UnityEngine.Rect"), ("box", "UnityEngine.BoxCollider2D"),
                         ("vec2", "UnityEngine.Vector2"), ("vec3", "UnityEngine.Vector3"),
                         ("transform", "UnityEngine.Transform")))
                and ref_types.get(BOUNDS_ABI["box"]) == "UnityEngine.BoxCollider2D"
                and ref_types.get(BOUNDS_ABI["transform"]) == "UnityEngine.Transform"
                and value_types.get(BOUNDS_ABI["rect"]) == 16 and vector2_math == BOUNDS_ABI["vec2"]
                and value_types.get(BOUNDS_ABI["vec3"]) == 12
                and BOUNDS_ABI["tag"] not in ref_types,
                "Bounds positions require exact original scoped Rect, Vector and Unity wrapper ABI")
    require(type(bounds_slots_setup) is bool, "invalid Bounds slot setup switch")
    if bounds_slots_setup:
        owner = BOUNDS_ABI["owner"]
        size = (object_sizes or {}).get(owner)
        known = {**{k: (".ctor", v) for k, v in BOUNDS_CTORS.items()}, **BOUNDS_ACCESSORS}
        selected = set(roots) | set(factories)
        require(not bounds_positions and arena_ref_writes and ref_types.get(owner) == "Bounds"
                and BOUNDS_ABI["tag"] not in ref_types and type(size) is int and 0 < size <= 0x7fffffff
                and selected and selected <= known.keys() and set(factories) <= BOUNDS_CTORS.keys(),
                "Bounds slot setup is restricted to original Bounds constructors and side accessors")
        occupy = []
        for name, (rid, sig) in BOUNDS_INIT_FIELDS.items():
            field = (fields or {}).get(f"0x04{rid:06x}", {})
            width, offset = (1 if sig == "0602" else 4), field.get("offset")
            require(field.get("owner") == "Bounds" and field.get("owner_token") == owner
                    and field.get("symbol") == f"Bounds::{name}" and field.get("signature_hex") == sig
                    and field.get("object_size") == size and type(offset) is int
                    and 0 <= offset <= size - width and not offset % width
                    and not any(offset < end and start < offset + width for start, end in occupy),
                    "invalid original Bounds field layout")
            occupy.append((offset, offset + width))
        for member in selected:
            method = methods.get(member, {})
            name, sig = known[member]
            require(method.get("assembly") == "Assembly-CSharp.dll" and method.get("type") == "Bounds"
                    and method.get("declaring_type_token") == owner and method.get("name") == name
                    and method.get("signature_hex") == sig,
                    "missing exact original Bounds method")
            body = method.get("instructions") or []
            if member in BOUNDS_CTORS:
                ctors = [i for i in body if i.get("opcode") == "newobj"]
                require(len(ctors) == 1 and bounds_member(ctors[0].get("operand")) == ".ctor",
                        "missing exact scoped original Bounds dictionary constructor")
            require(all(i.get("opcode") not in {"callvirt", "newobj"} for i in body
                        if member not in BOUNDS_CTORS) and
                    all(verified_object_base_call(i.get("operand")) for i in body if i.get("opcode") == "call"),
                    "unexpected dependency in the scoped original Bounds constructor/accessor")
    core_rect = core_rect or {}
    require(not core_rect or (set(core_rect) == {"rect", "vec", "ctor"}
                and all(re.fullmatch(r"0x02[0-9a-f]{6}", core_rect[n]) for n in ("rect", "vec"))
                and value_types.get(core_rect["rect"]) == 16 and value_types.get(core_rect["vec"]) == 8
                and method_id(core_rect["ctor"])), "invalid scoped CoreModule Rect ABI")
    core_quat = core_quat or {}
    require(not core_quat or (set(core_quat) in ({"vec", "quat"}, {"vec", "quat", "euler_native"}) and len(roots) == 1
                and value_types.get(core_quat["vec"]) == 12 and value_types.get(core_quat["quat"]) == 16
                and all(re.fullmatch(r"0x02[0-9a-f]{6}", core_quat[n]) for n in ("vec", "quat"))
                and ("euler_native" not in core_quat or method_id(core_quat["euler_native"]))),
            "invalid CoreModule quaternion helper aggregate ABI")
    camera_values = camera_values or {}
    require(not camera_values or (vector2_math is not None and camera_values.keys() == CAMERA_VALUE_FIELDS.keys()
                and all(externals.get(tok) == name and value_types.get(tok) == 4 * len(CAMERA_VALUE_FIELDS[name])
                        for name, tok in camera_values.items())), "invalid audited camera value ABI")
    array_types = array_types or {}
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
    if hit_access is not None:
        require(isinstance(hit_access, dict) and set(hit_access) == {"hit", "point", "collider", "point_offset", "collider_offset"}
                and hit_access["hit"] in proven_collision_arrays and hit_access["hit"] not in value_types
                and proven_collision_arrays[hit_access["hit"]]["stride"] == 36
                and proven_collision_arrays[hit_access["hit"]]["reference_offset"] == 32
                and hit_access["point_offset"] == 8 and hit_access["collider_offset"] == 32
                and externals.get(hit_access["point"]) == "UnityEngine.Vector2" and value_types.get(hit_access["point"]) == 8
                and externals.get(hit_access["collider"]) == "UnityEngine.Collider2D"
                and ref_types.get(hit_access["collider"]) == "UnityEngine.Collider2D", "invalid proven RaycastHit2D copy ABI")
        value_types = value_types | {hit_access["hit"]: 36}
    if single_boxcast_proof is not None:
        require(single_boxcast_proof == (0x06000044,0x06000047) and hit_access is not None
                and hit_access["hit"] == "0x01000040" and hit_access["point"] == "0x0100000b"
                and hit_access["collider"] == "0x01000016" and unity_registry,
                "single-hit BoxCast requires verified Physics2D overload and typed hit ABI")
    require(type(boxcast_replay) is bool and (not boxcast_replay or bool(proven_collision_arrays)),
            "BoxCast reference playback requires an audited collision layout")
    array_types = array_types | proven_collision_arrays
    require(len({v["tag"] for v in array_types.values()}) == len(array_types), "duplicate native array tags")
    require(all(token.startswith("0x01") and name in EXTERNAL_SCOPES
                for token,name in externals.items()), "unsupported Unity external type")
    require(all((token.startswith("0x02") and size in (4, 8))
                or (externals.get(token) == "UnityEngine.Vector2" and size == 8)
                or (token in camera_values.values() and size in (12, 16))
                or (raycast_color_proof and token==RAYCAST_COLOR and size==16)
                or token in core_quat.values() or (bounds_positions and token in (BOUNDS_ABI["rect"], BOUNDS_ABI["vec3"]))
                or ((nullable_float or transform_helpers or raycast_world_position_proof or raycast_debug_proof)
                    and token == BOUNDS_ABI["vec3"]) or (core_rect and token == core_rect['rect'])
                or (hit_access and token == hit_access["hit"] and size == 36)
                for token, size in value_types.items()), "unverified external value type or aggregate ABI")
    require(all(not token.startswith("0x01") or externals.get(token) in EXTERNAL_REF_NAMES
                or (token=="0x01000014" and player_find_proof and "first_start_factory" in player_find_proof)
                for token in ref_types), "unverified external reference type")
    for spec, bound in closed_lists.items():
        element = list_element(spec)
        require(isinstance(bound, dict) and element in ref_types
                and (not element.startswith("0x01") or externals.get(element) == "UnityEngine.Transform")
                and isinstance(bound.get("tag"), str) and bound["tag"] not in ref_types
                and type(bound.get("capacity")) is int
                and ((re.fullmatch(r"0x02f[0-9a-f]{5}",bound["tag"]) and 0<bound["capacity"]<=1024)
                     or (transform_growth_proof is not None and spec==TRANSFORM_LIST_SPEC
                         and bound["tag"]==GROWING_TRANSFORM_LIST and bound["capacity"]==0)),
                "invalid closed list binding")
    require(len({v["tag"] for v in closed_lists.values()}) == len(closed_lists), "duplicate native list tags")

    def get_sig(token):
        require(token in methods, f"unresolved MethodDef {token:#010x}")
        if token not in signatures:
            try:
                row=methods[token]
                ch=player_find_proof.get("chalice_accessors",{}) if player_find_proof else {}
                if token in (ch.get("setter"),ch.get("getter")):
                    setter=token==ch["setter"]
                    symbol="set_BlockChaliceCharm" if setter else "get_BlockChaliceCharm"
                    expected="2001011d02" if setter else "20001d02"
                    require((row.get("assembly"),row.get("type"),row.get("declaring_type_token"),
                             row.get("name"),row.get("signature_hex"),row.get("is_static"))==
                             ("Assembly-CSharp.dll","Level","0x02000491",symbol,expected,False),
                             "original Boolean array property signature changed")
                    kind="ref:"+PLAYER_BOOL_ARRAY
                    signatures[token]=((kind,),1,True) if setter else ((),kind,True)
                elif token==0x06000fee and transform_contains_proof is not None:
                    require((row.get("assembly"),row.get("declaring_type_token"),row.get("type"),
                             row.get("name"),row.get("signature_hex"),row.get("is_static"))==
                             ("Assembly-CSharp.dll","0x0200043c","LevelPlatform","get_players",
                              "2000"+TRANSFORM_LIST_SPEC,False),
                              "unproved original LevelPlatform closed list getter")
                    signatures[token]=((),"ref:"+closed_lists[TRANSFORM_LIST_SPEC]["tag"],True)
                else:
                    signatures[token] = signature(row, enum32, ref_types, value_types)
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
            rec = methods[token]
            if settings_hot and rec.get("declaring_type_token") == settings_hot[0] and rec.get("name") == "get_Data":
                definitions[token], deps = lower_settings_hot_path(token, rec, get_sig, settings_hot)
                continue
            definitions[token], deps = lower_method(token, methods[token], get_sig, methods, fields or {}, enum32,
                                                      ref_types, method_owners, local_signatures, all_factories,
                                                      object_sizes or {}, arena_ref_writes, base_prefixes, test_types, unity_registry, lookup_types, store_types, value_types, closed_lists, externals, array_types, fixed_time, vector2_math, camera_values, core_quat, boxcast_replay, hit_access, managed_ascii_casing, core_rect, bounds_positions, bounds_slots_setup, nullable_float, setup_layer_names, transform_helpers, transform_parent_property, level_bounds_insert, level_world_activation, raycast_geometry, single_boxcast_proof, raycast_world_position_proof, raycast_owner_math_proof, raycast_platform_proof, player_input_awake_proof, raycast_color_proof, raycast_debug_proof, platform_addchild_dispatch, player_find_proof, ground_action_proof, transform_contains_proof, deferred_destroy_proof, transform_growth_proof, map_progress_proof, coin_progress_binding, level_progress_binding, dialogue_progress_proof)
        except Unsupported as exc:
            record = methods.get(token, {})
            raise Unsupported(f"{token:#010x} {record.get('type', '')}::{record.get('name', '')}: {exc}") from exc
        pending.extend(sorted(deps))
    require(bool(definitions), "select at least one root method")
    header = ["/* Generated from local managed CIL. */", "typedef __UINT32_TYPE__ u32;",
              '_Static_assert(sizeof(u32) == 4, "32-bit stack slots required");']
    bodies = [definitions[t] for t in sorted(definitions)]
    if any("float " in x or "cup_f32(" in x or "cup_u32(" in x for x in bodies):
        header += ['_Static_assert(sizeof(float) == 4 && __FLT_RADIX__ == 2 && __FLT_MANT_DIG__ == 24 && __FLT_MAX_EXP__ == 128, "IEEE binary32 required");']
    if any("cup_f32(" in x or "cup_i32_to_f32(" in x or "cup_vector2_magnitude(" in x for x in bodies):
        header += ["static inline float cup_f32(u32 b) { union { u32 bits; float f; } v = { .bits = b }; return v.f; }"]
    if any("cup_i32_to_f32(" in x for x in bodies):
        # Construct nearest-even binary32 from the signed int32 stack bits.
        # This handles INT_MIN and is independent of ambient FPSCR rounding.
        header.append("static inline float cup_i32_to_f32(u32 x) { "
                      "if (!x) return cup_f32(0u); "
                      "u32 sign = x & 0x80000000u, mag = sign ? 0u - x : x; "
                      "u32 top = 31u - (u32)__builtin_clz(mag), sig; "
                      "if (top <= 23u) sig = mag << (23u - top); "
                      "else { u32 n = top - 23u, half = 1u << (n - 1u); "
                      "u32 rem = mag & ((1u << n) - 1u); sig = mag >> n; "
                      "sig += rem > half || (rem == half && (sig & 1u)); "
                      "if (sig == 0x01000000u) { sig >>= 1; ++top; } } "
                      "return cup_f32(sign | ((top + 127u) << 23) | (sig & 0x007fffffu)); }")
    if any("cup_u32(" in x for x in bodies):
        header += ["static inline u32 cup_u32(float f) { union { u32 bits; float f; } v = { .f = f }; return v.bits; }"]
    if any("cup_vector2_magnitude(" in x or "cup_unity_sqrt(" in x for x in bodies):
        header.append("static inline float cup_unity_sqrt(float x) { return (float)__builtin_sqrt((double)x); }")
    if any("cup_vector2_magnitude(" in x for x in bodies):
        header.append("static inline float cup_vector2_magnitude(u32 a, u32 b) { "
                      "float x = cup_f32(a), y = cup_f32(b); "
                      "return cup_unity_sqrt(x*x + y*y); }")
    for op, operator, sign in (("div", "/", "(a ^ b)"), ("rem", "%", "a")):
        if any(f"cup_signed_{op}(" in body for body in bodies):
            # Perform signed arithmetic through unsigned magnitudes; avoid
            # implementation-defined casts and signed overflow in generated C.
            header.append(f"static inline u32 cup_signed_{op}(u32 a, u32 b) {{ "
                          "if (!b || (a == 0x80000000u && b == 0xffffffffu)) __builtin_trap(); "
                          "u32 x = (a >> 31) ? 0u - a : a; "
                          "u32 y = (b >> 31) ? 0u - b : b; "
                          f"u32 r = x {operator} y; return ({sign} >> 31) ? 0u - r : r; }}")
    if any("cup_ref(" in x for x in bodies):
        header += ['_Static_assert(sizeof(void *) == 4, "32-bit native object references required");',
                   "static inline unsigned char *cup_ref(u32 v) { return (unsigned char *)(__UINTPTR_TYPE__)v; }"]
    if any("cup_stats_get_global_invincibility(" in x for x in bodies):
        header.append("extern int cup_stats_get_global_invincibility(u32 *);")
    if any("cup_stats_set_global_invincibility(" in x for x in bodies):
        header.append("extern int cup_stats_set_global_invincibility(u32);")
    if any("cup_root_pack_level_stats_payload," in x for x in bodies):
        header.extend(("struct CupLevelStatsPayload;",
                       "extern const struct CupLevelStatsPayload *const cup_root_pack_level_stats_payload;",
                       "extern u32 cup_rt_generation(void);"))
    if any("cup_level_stats_payload_update_action(" in x for x in bodies):
        header.extend(("extern unsigned char *cup_delegate_bind_level_stats_action(unsigned char *,u32);",
                       "extern int cup_level_stats_payload_update_action(const struct CupLevelStatsPayload *,"
                       "u32,unsigned char *,u32,unsigned char *,int);"))
    if any("cup_aot_visit_stats_loss" in x for x in bodies):
        header.extend(("extern int cup_level_stats_payload_accept(const struct CupLevelStatsPayload *,"
                       "u32,const unsigned char *);",
                       "extern int cup_level_stats_payload_read(const struct CupLevelStatsPayload *,"
                       "u32,unsigned char *,u32,unsigned char **);",
                       "extern int cup_level_stats_snapshot_invoke(unsigned char *,u32,"
                       "int (*)(unsigned char *,u32,void *,int),void *);",
                       "static int cup_aot_visit_stats_loss(unsigned char *,u32,void *,int);"))
    if any("cup_rt_try_read_initialized_settings(" in x for x in bodies):
        header.append("extern int cup_rt_try_read_initialized_settings(unsigned char **cached, u32 *generation);")
        header.append("extern u32 cup_rt_generation(void);")
    if any("cup_u_quaternion_get_euler_angles(" in x for x in bodies):
        header.append("extern void cup_u_quaternion_get_euler_angles(u32 *out, const u32 *quat);")
    if any("cup_u_quaternion_to_euler_rad(" in x for x in bodies):
        header.append("extern int cup_u_quaternion_to_euler_rad(const u32 *quat, u32 *out_radians);")
    if any("cup_u_quaternion_mul_vector3(" in x for x in bodies):
        header.append("extern void cup_u_quaternion_mul_vector3(u32 *out, const u32 *quat, const u32 *vec);")
    wrappers = [ctor_factory(t, methods[t], get_sig(t), fields or {}, ref_types, method_owners, object_sizes or {},
                             original_playerdata=t==0x06000e82 and bool(player_find_proof and
                             player_find_proof.get("puzzle_layout") and
                             player_find_proof.get("save_slot",{}).get("ctor")==t))
                for t in sorted(all_factories)]
    for token, size in sorted(value_types.items()):
        require(size in (4, 8, 12, 16, 36), "unexpected audited value-type payload width")
        label = "cup_v_" + token[2:]
        header += [f"typedef struct {{ u32 w[{size // 4}]; }} {label};",
                   f'_Static_assert(sizeof({label}) == {size}, "value-type ABI");']
    if any("cup_u_read_fixed_delta_time(" in x for x in bodies):
        header.append("extern float cup_u_read_fixed_delta_time(void);")
    if any("cup_rt_read_global_speed(" in x for x in bodies):
        header.append("extern float cup_rt_read_global_speed(void);")
    if any("cup_ref_list_create(" in x for x in bodies):
        header.append("extern unsigned char *cup_ref_list_create(u32 native_type, u32 capacity);")
    if any("cup_rt_new_array(" in x for x in bodies):
        header.append("extern unsigned char *cup_rt_new_array(u32 type_token, u32 count, u32 element_bytes);")
    if any("cup_rt_checked_mapped_element(" in x for x in bodies):
        header.append("extern unsigned char *cup_rt_checked_mapped_element(unsigned char *array, "
                      "u32 type_token, u32 index, u32 stride, u32 reference_offset);")
    if any("cup_rt_new_mapped_array(" in x for x in bodies):
        header.append("extern unsigned char *cup_rt_new_mapped_array(u32 type_token, u32 count, u32 stride, u32 ref_offset);")
    if wrappers:
        header += ["extern unsigned char *cup_rt_new(u32 type_token, u32 payload_bytes);"]
    collider_store = any("cup_store_collider2d(" in x for x in bodies)
    if store_types or collider_store or any("cup_rt_store_ref(" in x for x in bodies):
        header += ["extern int cup_rt_store_ref(unsigned char *slot, unsigned char *object, u32 type_token);"]
    if any("cup_dialoguer_initialize_bound(" in x for x in bodies):
        header.append("extern int cup_dialoguer_initialize_bound(void);")
    if any("cup_u_pause_children_ensure(" in body for body in bodies):
        header.append("extern int cup_u_pause_children_ensure(void);")
    if any("cup_u_pause_children_append(" in body for body in bodies):
        header.append("extern int cup_u_pause_children_append(unsigned char *,int (*)(u32));")
    if any("cup_u_pause_state_read(" in body for body in bodies):
        header.append("extern int cup_u_pause_state_read(u32 *);")
    if any("cup_u_pause_state_write(" in body for body in bodies):
        header.append("extern int cup_u_pause_state_write(u32,u32);")
    if any("cup_rt_string_length(" in x for x in bodies):
        header.append("extern int cup_rt_string_length(const unsigned char *string, u32 *count);")
    if any("cup_rt_string_char_at(" in x for x in bodies):
        header += ['_Static_assert(sizeof(unsigned short) == 2, "UTF-16 unit ABI");',
                   "extern int cup_rt_string_char_at(const unsigned char *string, u32 index, unsigned short *unit);"]
    if any("cup_rt_intern_string(" in x for x in bodies):
        header.extend(['_Static_assert(sizeof(unsigned short) == 2, "UTF-16 ABI");',
                       "extern unsigned char *cup_rt_intern_string(const unsigned short *units, u32 count);"])
    if any("cup_u_boxcast_single(" in body for body in bodies):
        header += ['_Static_assert(sizeof(void *) == 4, "single BoxCast requires 32-bit native references");',
                   "extern int cup_u_boxcast_single(const u32 *, const u32 *, float, const u32 *, float, u32, u32 *, unsigned char **);"]
    if any("cup_u_replay_boxcast_nonalloc(" in x for x in bodies):
        header.append("extern int cup_u_replay_boxcast_nonalloc(const u32 origin[2], const u32 size[2], "
                      "float angle, const u32 direction[2], unsigned char *hits, float distance, "
                      "u32 mask, u32 *returned);")
    for helper in ("cup_u_add_box_collider_2d", "cup_u_add_rigidbody_2d"):
        if any(f"{helper}(" in x for x in bodies):
            header.append(f"extern unsigned char *{helper}(unsigned char *owner);")
    for helper in ("cup_u_set_box_collider_trigger", "cup_u_set_box_collider_size",
                   "cup_u_set_rigidbody_gravity_scale", "cup_u_set_rigidbody_drag",
                   "cup_u_set_rigidbody_angular_drag", "cup_u_set_rigidbody_kinematic"):
        if any(f"{helper}(" in x for x in bodies):
            form = "const u32 value[2]" if helper.endswith("_size") else "u32 value"
            header.append(f"extern int {helper}(unsigned char *component, {form});")
    if any("cup_u_create_named_gameobject(" in x for x in bodies):
        header.append("extern unsigned char *cup_u_create_named_gameobject(const unsigned char *name);")
    if any("cup_u_name_to_layer(" in x for x in bodies):
        header.append("extern int cup_u_name_to_layer(const unsigned char *name, u32 *layer);")
    if any("cup_u_set_gameobject_tag(" in x for x in bodies):
        header.append("extern int cup_u_set_gameobject_tag(const unsigned char *object, const unsigned char *name);")
    if any("cup_u_set_gameobject_layer(" in x for x in bodies):
        header.append("extern int cup_u_set_gameobject_layer(const unsigned char *object, u32 layer);")
    if any("cup_u_get_transform_parent(" in x for x in bodies):
        header.append("extern unsigned char *cup_u_get_transform_parent(const unsigned char *child, u32 transform_type);")
    if any("cup_u_read_transform_rotation(" in x for x in bodies):
        header.append("extern int cup_u_read_transform_rotation(const unsigned char *transform, "
                      "u32 transform_type, u32 world_xyzw[4]);")
    if any("cup_rt_rewired_get_button(" in x for x in bodies):
        header.append("extern int cup_rt_rewired_get_button(const unsigned char *receiver, "
                      "u32 action, u32 query, u32 *value);")
    if any("cup_rt_rewired_get_axis(" in x for x in bodies):
        header.append("extern int cup_rt_rewired_get_axis(const unsigned char *receiver, u32 action, u32 *bits);")
    if test_types or store_types or collider_store or any("cup_rt_typeof(" in x for x in bodies):
        header.append("extern u32 cup_rt_typeof(const unsigned char *object);")
    if any("cup_u_equal(" in x for x in bodies):
        header.append("extern u32 cup_u_equal(unsigned char *left, unsigned char *right);")
    if any("cup_match_box_collider2d" in x for x in bodies):
        header.append("static int cup_match_box_collider2d(u32 tag) { return tag == 0x02fffffcu; }")
    if collider_store or any("cup_match_collider2d" in x for x in bodies):
        header.append("static int cup_match_collider2d(u32 tag) { return tag == 0x02fffffdu || tag == 0x02fffffcu; }")
    if collider_store:
        header.append("static void cup_store_collider2d(unsigned char *slot, unsigned char *obj) { "
                      "u32 tag = obj ? cup_rt_typeof(obj) : 0x02fffffdu; "
                      "if (!cup_match_collider2d(tag) || !cup_rt_store_ref(slot, obj, tag)) __builtin_trap(); }")
    if any("cup_u_get_component(" in x for x in bodies):
        header.append("extern unsigned char *cup_u_get_component(unsigned char *self, int (*accept)(u32));")
    if any("cup_u_get_transform(" in x for x in bodies):
        header.append("extern unsigned char *cup_u_get_transform(unsigned char *self, u32 transform_type);")
    native_array_tags={v["tag"] for v in array_types.values()}
    if player_find_proof is not None:
        native_array_tags.add(PLAYER_FIND_ARRAY)
        if "arrays" in player_find_proof or "stats_chalice_history" in player_find_proof:
            native_array_tags.add(PLAYER_BOOL_ARRAY)
    for k in sorted(test_types | lookup_types | store_types):
        accepted = [p for p in sorted(set(ref_types) | {v["tag"] for v in closed_lists.values()} | native_array_tags)
                    if reachable_base(p, k, base_prefixes)]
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
    if any("cup_u_read_death_effect_name(" in body for body in bodies):
        header += ["extern int cup_u_read_death_effect_name(const unsigned char *,unsigned char **);",
                   "extern int cup_u_set_death_effect_name(const unsigned char *,const unsigned char *);"]
    if any("cup_u_set_revive_root_position(" in body for body in bodies):
        header.append("extern int cup_u_set_revive_root_position(const unsigned char *,unsigned char *,const u32 *);")
    if any("cup_u_instantiate_death_effect(" in body for body in bodies):
        header.append("extern int cup_u_instantiate_death_effect(const unsigned char *,unsigned char **);")
    if any("cup_u_sprite_sites_get_component(" in body for body in bodies):
        header.append("extern int cup_u_sprite_sites_get_component(unsigned char *,unsigned char **);")
    if any("cup_u_sprite_sites_get_material(" in body for body in bodies):
        header.append("extern int cup_u_sprite_sites_get_material(const unsigned char *,unsigned char **);")
    if any("cup_u_set_gameobject_active_scoped(" in body for body in bodies):
        header.append("extern int cup_u_set_gameobject_active_scoped(const unsigned char *,u32);")
    if any("cup_u_scene_membership_mark_persistent(" in body for body in bodies):
        header.append("extern int cup_u_scene_membership_mark_persistent(u32,const unsigned char *);")
        header.append("extern u32 cup_rt_generation(void);")
    if any("cup_u_read_component_gameobject(" in body for body in bodies):
        header.append("extern int cup_u_read_component_gameobject(const unsigned char *, unsigned char **);")
    for symbol,prototype in (
        ("cup_u_dialogue_cache_read","int cup_u_dialogue_cache_read(unsigned char **);"),
        ("cup_u_dialogue_cache_publish_empty","int cup_u_dialogue_cache_publish_empty(unsigned char *);"),
        ("cup_u_dialogue_cache_store","int cup_u_dialogue_cache_store(unsigned char *);"),
        ("cup_rt_string_is_null_or_empty","int cup_rt_string_is_null_or_empty(const unsigned char *, u32 *);"),
        ("cup_new_private_original_coin_manager","unsigned char *cup_new_private_original_coin_manager(void);"),
        ("cup_new_private_original_level_manager","unsigned char *cup_new_private_original_level_manager(void);"),
        ("cup_progress_ref_list_create","unsigned char *cup_progress_ref_list_create(int);"),
        ("cup_u_new_playerdata_weapon_list","unsigned char *cup_u_new_playerdata_weapon_list(void);"),
        ("cup_u_new_playerdata_super_list","unsigned char *cup_u_new_playerdata_super_list(void);"),
        ("cup_u_new_playerdata_charm_list","unsigned char *cup_u_new_playerdata_charm_list(void);"),
        ("cup_u_playerdata_weapon_list_add","int cup_u_playerdata_weapon_list_add(unsigned char *,u32);"),
        ("cup_u_new_playerdata_zone_list","unsigned char *cup_u_new_playerdata_zone_list(void);"),
        ("cup_u_new_playerdata_int32_list","unsigned char *cup_u_new_playerdata_int32_list(void);"),
        ("cup_u_playerdata_int32_list_add","int cup_u_playerdata_int32_list_add(unsigned char *, u32);"),
        ("cup_u_playerdata_int32_list_count","int cup_u_playerdata_int32_list_count(const unsigned char *, u32 *);"),
        ("cup_u_playerdata_int32_list_get_item","int cup_u_playerdata_int32_list_get_item(const unsigned char *, u32, u32 *);"),
        ("cup_u_playerdata_int32_list_remove","int cup_u_playerdata_int32_list_remove(unsigned char *, u32, u32 *);"),
        ("cup_u_read_save_slot_array","int cup_u_read_save_slot_array(unsigned char **);"),
        ("cup_u_publish_save_slot_array","int cup_u_publish_save_slot_array(unsigned char *);"),
        ("cup_u_save_slot_array_length","int cup_u_save_slot_array_length(unsigned char *,u32 *);"),
        ("cup_u_new_save_slot_array","unsigned char *cup_u_new_save_slot_array(u32);"),
        ("cup_u_load_save_slot","int cup_u_load_save_slot(unsigned char *,u32,unsigned char **);"),
        ("cup_u_new_playerdata_puzzle","unsigned char *cup_u_new_playerdata_puzzle(u32);"),
        ("cup_u_write_playerdata_puzzle","int cup_u_write_playerdata_puzzle(unsigned char *,unsigned char *);"),
        ("cup_u_store_playerdata_puzzle_word","int cup_u_store_playerdata_puzzle_word(unsigned char *,u32,u32);"),
        ("cup_u_read_playerdata_puzzle","int cup_u_read_playerdata_puzzle(unsigned char *,unsigned char **);"),
        ("cup_u_playerdata_puzzle_length","int cup_u_playerdata_puzzle_length(const unsigned char *,u32 *);"),
        ("cup_u_store_save_slot","int cup_u_store_save_slot(unsigned char *,u32,unsigned char *);"),
    ):
        if any(symbol+"(" in body for body in bodies):
            header.append("extern "+prototype)
    if any("cup_u_read_playerdata_static(" in body for body in bodies):
        header.append("extern int cup_u_read_playerdata_static(u32, u32 *);")
    if any("cup_u_read_level_current(" in body for body in bodies):
        header.append("extern int cup_u_read_level_current(int (*)(u32), unsigned char **);")
    if any("cup_u_write_level_current(" in body for body in bodies):
        header.append("extern int cup_u_write_level_current(unsigned char *, int (*)(u32));")
    if any("cup_u_set_spawn_root_position(" in body for body in bodies):
        header.append("extern int cup_u_set_spawn_root_position(unsigned char *, const u32 *);")
    if any("cup_u_instantiate_player(" in body for body in bodies):
        header.append("extern int cup_u_instantiate_player(unsigned char *, u32, unsigned char **);")
    if any("cup_u_checked_component_cast(" in body for body in bodies):
        header.append("extern int cup_u_checked_component_cast(unsigned char *, int (*)(u32), unsigned char **);")
    if any("cup_u_dice_palace_static_finish(" in body for body in bodies):
        header.append("extern u32 cup_rt_generation(void);")
    for symbol,proto in (
        ("cup_u_replace_death_effect_clone_suffix","int cup_u_replace_death_effect_clone_suffix(const unsigned char *,const unsigned char *,const unsigned char *,unsigned char **);"),
        ("cup_u_read_boot_owner_name","int cup_u_read_boot_owner_name(const unsigned char *,unsigned char **);"),
        ("cup_u_set_boot_owner_name","int cup_u_set_boot_owner_name(const unsigned char *,const unsigned char *);"),
        ("cup_u_boot_resource_load","int cup_u_boot_resource_load(unsigned char *,unsigned char **);"),
        ("cup_u_boot_resource_instantiate","int cup_u_boot_resource_instantiate(unsigned char *,unsigned char **);"),
        ("cup_u_first_awake_request_frame_rate","int cup_u_first_awake_request_frame_rate(u32);"),
        ("cup_u_boot_read_current","int cup_u_boot_read_current(unsigned char **);"),
        ("cup_u_boot_store_current","int cup_u_boot_store_current(unsigned char *);"),
        ("cup_u_boot_read_flag","int cup_u_boot_read_flag(u32,u32 *);"),
        ("cup_u_boot_store_flag","int cup_u_boot_store_flag(u32,u32);"),
        ("cup_u_dlc_ensure","int cup_u_dlc_ensure(void (*)(void));"),
        ("cup_u_dlc_store","int cup_u_dlc_store(u32,unsigned char *);"),
        ("cup_u_dlc_finish","int cup_u_dlc_finish(void);"),
        ("cup_u_dlc_read","int cup_u_dlc_read(u32,unsigned char **);"),
        ("cup_u_triggers_ensure","int cup_u_triggers_ensure(void (*)(void));"),
        ("cup_u_triggers_store","int cup_u_triggers_store(u32,u32);"),
        ("cup_u_triggers_finish","int cup_u_triggers_finish(void);"),
        ("cup_u_triggers_read","int cup_u_triggers_read(u32,u32 *);"),
        ("cup_u_dice_palace_static_ensure","int cup_u_dice_palace_static_ensure(void (*)(void));"),
        ("cup_u_dice_palace_new_hearts","unsigned char *cup_u_dice_palace_new_hearts(u32);"),
        ("cup_u_dice_palace_publish_hearts","int cup_u_dice_palace_publish_hearts(unsigned char *);"),
        ("cup_u_dice_palace_static_store","int cup_u_dice_palace_static_store(u32,u32,u32);"),
        ("cup_u_dice_palace_static_finish","int cup_u_dice_palace_static_finish(u32);"),
        ("cup_u_dice_palace_static_read","int cup_u_dice_palace_static_read(u32,u32 *);"),
        ("cup_u_read_player_was_chalice","int cup_u_read_player_was_chalice(unsigned char **);"),
        ("cup_u_publish_player_was_chalice","int cup_u_publish_player_was_chalice(unsigned char *);"),
        ("cup_u_read_player1_is_mugman","int cup_u_read_player1_is_mugman(u32 *);"),
        ("cup_u_write_player1_is_mugman","int cup_u_write_player1_is_mugman(u32);"),
        ("cup_u_read_player_manager_players","int cup_u_read_player_manager_players(unsigned char **);"),
        ("cup_u_new_player_manager_players","unsigned char *cup_u_new_player_manager_players(void);"),
        ("cup_u_publish_player_manager_players","int cup_u_publish_player_manager_players(unsigned char *);"),
        ("cup_u_player_manager_players_get","int cup_u_player_manager_players_get(const unsigned char *,u32,unsigned char **);"),
        ("cup_u_player_manager_players_set","int cup_u_player_manager_players_set(unsigned char *,u32,unsigned char *);"),
        ("cup_u_player_manager_players_add","int cup_u_player_manager_players_add(unsigned char *,u32,unsigned char *);"),
    ):
        if any(symbol+"(" in body for body in bodies):
            header.append("extern "+proto)
    if any("cup_u_set_player_controller_object_name(" in body for body in bodies):
        header.append("extern int cup_u_set_player_controller_object_name(const unsigned char *, const unsigned char *);")
    if any("cup_u_playerdata_puzzle_random_range(" in body for body in bodies):
        header.append("extern int cup_u_playerdata_puzzle_random_range(u32, u32, u32 *);")
    if any("cup_u_clone_weapon_values(" in body for body in bodies):
        header += ["extern unsigned char *cup_u_clone_weapon_values(void);",
                   "extern int cup_u_weapon_values_length(const unsigned char *,u32 *);",
                   "extern int cup_u_weapon_values_element(const unsigned char *,u32,u32 *);"]
    if any(any(sym in body for sym in ("cup_u_new_weapon_dictionary(","cup_u_weapon_dictionary_get(","cup_u_weapon_dictionary_set("))
           for body in bodies):
        header += ["extern unsigned char *cup_u_new_weapon_dictionary(void);",
                   "extern int cup_u_weapon_dictionary_get(const unsigned char *,u32,int (*)(u32),unsigned char **);",
                   "extern int cup_u_weapon_dictionary_set(unsigned char *,u32,int (*)(u32),unsigned char *);",
                   "extern int cup_rt_matches_payload(const unsigned char *,u32,u32);"]
    if any("cup_u_read_curse_weapon_array(" in body for body in bodies):
        header.extend((
            "extern int cup_u_read_curse_weapon_array(unsigned char **);",
            "extern int cup_u_curse_weapon_array_length(const unsigned char *,u32 *);",
            "extern int cup_u_curse_weapon_array_element(const unsigned char *,u32,u32 *);",
        ))
    if any("cup_u_startup_random_range(" in body for body in bodies):
        header.append("extern int cup_u_startup_random_range(u32, u32, u32 *);")
    if any("cup_rt_player_multiplayer_read(" in body for body in bodies):
        header.append("extern int cup_rt_player_multiplayer_read(u32 *);")
    if player_input_awake_proof:
        header.append("extern int cup_u_set_monobehaviour_use_gui_layout(const unsigned char *, u32);")
    if any("cup_transform_growth_create(" in x for x in bodies):
        header.append("extern unsigned char *cup_transform_growth_create(void);")
    if any("cup_transform_growth_add(" in x for x in bodies):
        header.append("extern int cup_transform_growth_add(unsigned char *, unsigned char *);")
    if any("cup_transform_growth_contains(" in x for x in bodies):
        header.append("extern int cup_transform_growth_contains(const unsigned char *, unsigned char *, u32 *);")
    if any("cup_transform_list_managed_contains(" in body for body in bodies):
        header.append("extern int cup_transform_list_managed_contains(unsigned char *, u32, u32, unsigned char *, u32 *);")
    if any("cup_delegate_invoke(" in body for body in bodies):
        header.append("extern int cup_delegate_invoke(u32, unsigned char *, unsigned char *);")
    if any("cup_rt_new_cli_byte_array(" in body for body in bodies):
        header.append("extern unsigned char *cup_rt_new_cli_byte_array(u32, u32);")
    if any("cup_rt_store_cli_byte_element(" in body for body in bodies):
        header.append("extern int cup_rt_store_cli_byte_element(unsigned char *, u32, u32, u32);")
    if any("cup_rt_load_cli_byte_element(" in body for body in bodies):
        header.append("extern int cup_rt_load_cli_byte_element(const unsigned char *, u32, u32, u32 *);")
    if any("cup_u_schedule_gameobject_destroy_zero_delay(" in body for body in bodies):
        header.append("extern int cup_u_schedule_gameobject_destroy_zero_delay(unsigned char *);")
    if any("cup_u_find_active_components(" in body for body in bodies):
        header.append("extern int cup_u_find_active_components(int (*accept_type)(u32), u32, unsigned char **);")
    if any("cup_rt_read_payload_size(" in body for body in bodies):
        header.append("extern int cup_rt_read_payload_size(const unsigned char *, u32, u32 *);")
    if any("cup_rt_read_mapped_array_count(" in body for body in bodies):
        header.append("extern int cup_rt_read_mapped_array_count(const unsigned char *, u32, u32, u32, u32 *);")
    if any("cup_u_debug_draw_line(" in body for body in bodies):
        header.append("extern int cup_u_debug_draw_line(const u32 *, const u32 *, const u32 *, u32, u32);")
    if (raycast_geometry or raycast_owner_math_proof) and not (bounds_positions or bounds_slots_setup or level_bounds_insert):
        header.append("extern int cup_rt_matches_payload(const unsigned char *, u32, u32);")
    if any("cup_u_is_registered_gameobject(" in body for body in bodies):
        header.append("extern int cup_u_is_registered_gameobject(const unsigned char *, u32);")
    if level_world_activation:
        header.append("extern int cup_u_set_gameobject_active_world(unsigned char *, u32);")
    if level_bounds_insert:
        header.append("extern int cup_rt_bounds_slots_add(unsigned char *, u32, unsigned char *);")
        if not (bounds_slots_setup or bounds_positions):
            header.append("extern int cup_rt_matches_payload(const unsigned char *, u32, u32);")
    if bounds_slots_setup:
        header += ["extern unsigned char *cup_rt_new_bounds_slots(void);",
                   "extern int cup_rt_matches_payload(const unsigned char *, u32, u32);"]
    if any("cup_u_set_transform_parent_world(" in body for body in bodies):
        header.append("extern int cup_u_transform_is_plain(const unsigned char *);")
        header.append("extern int cup_u_set_transform_parent_world(unsigned char *, unsigned char *, u32);")
    if any("cup_u_is_registered_component(" in body for body in bodies):
        header.append("extern int cup_u_is_registered_component(const unsigned char *, u32);")
    if any("cup_u_read_transform_euler_angles(" in body for body in bodies):
        header.append("extern int cup_u_read_transform_euler_angles(const unsigned char *, u32 *);")
    for writer in TRANSFORM_WRITES.values():
        if any(writer + "(" in body for body in bodies):
            header.append(f"extern int {writer}(unsigned char *, const u32 *);")
    if any("cup_u_read_verified_box_collider_offset(" in body for body in bodies):
        header.append("extern int cup_u_read_verified_box_collider_offset(const unsigned char*,u32*);")
    if any("cup_u_read_transform_world_position(" in body for body in bodies):
        header.append("extern int cup_u_read_transform_world_position(const unsigned char *, u32, u32 *);")
    if not bounds_positions and any("cup_u_set_transform_position(" in body for body in bodies):
        header.append("extern int cup_u_set_transform_position(unsigned char *, const u32 *);")
    if bounds_positions:
        header += [f"extern void cup_u_rect_{m}(unsigned char *, u32);" for m in BOUNDS_RECT_METHODS if m.startswith("set_")]
        header += ["extern int cup_rt_matches_payload(const unsigned char *, u32, u32);",
                   "extern void cup_u_rect_get_center(u32 *, unsigned char *);",
                   "extern int cup_rt_bounds_slots_contains(const unsigned char *, u32, u32 *);",
                   "extern int cup_rt_bounds_slots_get(const unsigned char *, u32, unsigned char **);",
                   "extern int cup_u_set_transform_position(unsigned char *, const u32 *);"]
    decls = [declaration(t, get_sig(t)) + ";" for t in sorted(definitions)]
    decls += [ctor_declaration(t, get_sig(t)) + ";" for t in sorted(all_factories)]
    if any("cup_player_death_field_" in body for body in bodies):
        field=player_find_proof["player_death_field"]
        header.extend((
            "typedef struct {u32 owner_tag,field_token,delegate_tag,payload_bytes,offset;} CupPlayerDeathFieldABI;",
            "extern int cup_player_death_bind_field(const CupPlayerDeathFieldABI *);",
            "extern int cup_player_death_field_add(unsigned char *,unsigned char *);",
            "extern int cup_player_death_field_remove(unsigned char *,unsigned char *);",
            "extern int cup_player_death_field_read(const unsigned char *,unsigned char **);",
            "extern int cup_player_death_delegate_invoke(unsigned char *,u32);",
        ))
        words=", ".join(f"0x{field[k]:08x}u" for k in ("owner","field","delegate","payload_bytes","offset"))
        wrappers.append("int cup_install_original_player_death_field(void) { "
                        f"static const CupPlayerDeathFieldABI abi={{ {words} }}; "
                        "return cup_player_death_bind_field(&abi); }")
    if any(any(sym in body for sym in ("cup_player_revive_resolve(","cup_player_revive_delegate_invoke("))
           for body in bodies):
        header.append("typedef struct CupReviveVector3 {u32 w[3];} CupReviveVector3;")
    if any("cup_player_revive_delegate_invoke(" in body for body in bodies):
        header.append("extern int cup_player_revive_delegate_invoke(unsigned char *,CupReviveVector3);")
    if any("cup_player_revive_field_" in body for body in bodies):
        f=player_find_proof["player_revive_field"]
        header.extend((
            "typedef struct {u32 owner_tag,delegate_tag,payload_bytes,pre_offset,revive_offset;} CupPlayerReviveFieldABI;",
            "extern int cup_player_revive_bind_field(const CupPlayerReviveFieldABI *);",
            "extern int cup_player_revive_field_add(unsigned char *,u32,unsigned char *);",
            "extern int cup_player_revive_field_remove(unsigned char *,u32,unsigned char *);",
            "extern int cup_player_revive_field_read(const unsigned char *,u32,unsigned char **);",
            "extern int cup_player_revive_field_clear_after_dispatch(unsigned char *);",
        ))
        values=(f["owner"],f["delegate"],f["payload_bytes"],f["field_abi"][0x0400440c]["offset"],f["field_abi"][0x0400440d]["offset"])
        words=", ".join(f"0x{x:08x}u" for x in values)
        wrappers.append("int cup_install_original_player_revive_field(void) { "
                        f"static const CupPlayerReviveFieldABI abi={{ {words} }}; "
                        "return cup_player_revive_bind_field(&abi); }")
    if any("cup_player_revive_resolve(" in body for body in bodies):
        header.extend((
            "typedef void (*CupPlayerReviveThunk)(unsigned char *,CupReviveVector3);",
            "typedef struct {u32 slot,receiver_tag,method; CupPlayerReviveThunk thunk;} CupPlayerReviveTarget;",
            "typedef struct {unsigned char *receiver; u32 generation,slot,method;} CupPlayerReviveBinding;",
            "extern int cup_player_revive_bind_targets(const CupPlayerReviveTarget *,u32);",
            "extern int cup_player_revive_resolve(u32,unsigned char *,CupPlayerReviveBinding *);",
            "extern unsigned char *cup_player_revive_delegate_new(unsigned char *,const CupPlayerReviveBinding *);",
        ))
        targets=player_find_proof["player_revive_slots"]["targets"]
        require(all(get_sig(m)==(("val:0x01000008",),1,True) for group in targets.values() for m in group.values()),
                "original player revive target has wrong by-value Vector3 ABI")
        for m in sorted({m for group in targets.values() for m in group.values()}):
            wrappers.append(f"static void cup_revive_{m:08x}(unsigned char *self,CupReviveVector3 position) {{ "
                            "cup_v_01000008 value={{position.w[0],position.w[1],position.w[2]}}; "
                            f"{export_name(m)}(self,value); }}")
        rows=", ".join(f"{{0x{slot:08x}u,0x{rec:08x}u,0x{m:08x}u,cup_revive_{m:08x}}}"
                      for slot,group in sorted(targets.items()) for rec,m in sorted(group.items()))
        wrappers.append("int cup_install_original_player_revive_targets(void) { "
                        f"static const CupPlayerReviveTarget authored[6]={{ {rows} }}; "
                        "return cup_player_revive_bind_targets(authored,6u); }")
    if any("cup_player_death_resolve(" in body for body in bodies):
        header.extend((
            "typedef void (*CupPlayerDeathThunk)(unsigned char *,u32);",
            "typedef struct {u32 receiver_tag,method; CupPlayerDeathThunk thunk;} CupPlayerDeathTarget;",
            "typedef struct {unsigned char *receiver; u32 generation,method;} CupPlayerDeathBinding;",
            "extern int cup_player_death_bind_targets(const CupPlayerDeathTarget *,u32);",
            "extern int cup_player_death_resolve(unsigned char *,CupPlayerDeathBinding *);",
            "extern unsigned char *cup_player_death_delegate_new(unsigned char *,const CupPlayerDeathBinding *);",
        ))
        rows=", ".join(f"{{0x{k:08x}u,0x{m:08x}u,{export_name(m)}}}"
                       for k,m in sorted(player_find_proof["player_death_slot"]["targets"].items()))
        wrappers.append("int cup_install_original_player_death_targets(void) { "
                        f"static const CupPlayerDeathTarget authored[3]={{ {rows} }}; "
                        "return cup_player_death_bind_targets(authored,3u); }")
    if any("cup_aot_visit_stats_loss" in x for x in bodies):
        wrappers.append("static int cup_aot_visit_stats_loss(unsigned char *self,u32 method,void *ctx,int call) { "
                        "(void)ctx; if (method!=0x060042ceu) return 0; "
                        "if (call) { cup_aot_060042ce(self); } return 1; }")
    return "\n\n".join(["\n".join(header + decls), *(definitions[t] for t in sorted(definitions)), *wrappers]) + "\n"


def core_camera_layout(index):
    assembly = "UnityEngine.CoreModule.dll"
    values, fields, tokens = {}, {}, {}
    for name, components in CAMERA_VALUE_FIELDS.items():
        candidates = [row for row in index["classes"] if row.get("assembly") == assembly
                      and row.get("full_name") == name]
        require(len(candidates) == 1 and candidates[0].get("base_type") == "System.ValueType"
                and candidates[0].get("layout_kind") == "sequential",
                f"quaternion helper requires an audited CoreModule sequential {name}")
        row, size = candidates[0], 4 * len(components)
        token = row["metadata_token"]
        tokens[name], values[token] = token, size
        metadata = row.get("field_metadata") or []
        require(all(type(item.get("static")) is bool for item in metadata),
                "missing audited camera field flags")
        instance = [item for item in metadata if not item["static"]]
        require([(f.get("name"), f.get("signature_hex")) for f in instance] == [(c, "060c") for c in components],
                f"{name} CoreModule layout must exactly match ordered binary32 fields")
        for i, f in enumerate(instance):
            require(re.fullmatch(r"0x04[0-9a-f]{6}", f["metadata_token"]) and f["metadata_token"] not in fields,
                    "invalid or duplicate CoreModule field")
            fields[f["metadata_token"]] = dict(owner=name, owner_token=token,
                symbol=f"{name}::{f['name']}", signature_hex=f["signature_hex"], offset=4*i, object_size=size)
    return tokens, values, fields


RAYCAST_COLOR = "0x01000019"


def audit_raycast_color(index, core):
    """Validate the exact CoreModule Color layout and the original red construction."""
    check_external_types({RAYCAST_COLOR:"UnityEngine.Color"},index,"Assembly-CSharp.dll")
    scope, owner = "UnityEngine.CoreModule.dll","0x02000122"
    entries = [c for c in index["classes"] if c.get("assembly")==scope and c.get("metadata_token")==owner]
    require(len(entries)==1 and entries[0].get("full_name")=="UnityEngine.Color"
            and entries[0].get("layout_kind")=="sequential" and entries[0].get("base_type")=="System.ValueType",
            "raycast Color requires exact sequential CoreModule type")
    fields = entries[0].get("field_metadata") or []
    require(all(type(f.get("static")) is bool for f in fields)
            and [(f.get("name"),f.get("signature_hex"),f.get("metadata_token")) for f in fields if not f["static"]]
            == [(name,"060c",f"0x040003{rid:02x}") for rid,name in enumerate("rgba",0x1d)],
            "raycast Color requires r/g/b/a binary32 fields")
    def body(token,name,sig,static,locals_hex):
        row=core.get(token,{})
        require(row.get("assembly")==scope and row.get("type")=="UnityEngine.Color"
                and row.get("declaring_type_token")==owner and row.get("name")==name
                and row.get("signature_hex")==sig and row.get("is_static") is static
                and row.get("body_status")=="decoded" and row.get("exception_handlers")==[]
                and (row.get("local_signature_hex") or "")==locals_hex,
                "unverified original Color::"+name)
        return row.get("instructions") or []
    ctor=body(0x06001322,".ctor","2004010c0c0c0c",False,"")
    require([i["opcode"] for i in ctor]==["nop","ldarg.0","ldarg.1","stfld","ldarg.0","ldarg.2","stfld",
                                         "ldarg.0","ldarg.3","stfld","ldarg.0","ldarg.s","stfld","ret"]
            and ctor[11].get("operand") in (4,"argument(0x0004)") and ctor[11].get("bytes")=="0e04",
            "unexpected original four-component Color constructor body")
    for n,name in enumerate("rgba"):
        field=ctor[3*(n+1)].get("operand",{})
        require(field.get("table")=="Field" and field.get("rid")==0x31d+n and field.get("declaring_type_token")==owner
                and field.get("symbol")=="UnityEngine.Color::"+name
                and ctor[3*(n+1)].get("bytes")==f"7d{0x1d+n:02x}030004",
                "original Color constructor field order does not match exact layout")
    red=body(0x06001335,"get_red","0000118488",True,"0701118488")
    require([i["opcode"] for i in red]==["nop","ldc.r4","ldc.r4","ldc.r4","ldc.r4","newobj","stloc.0","br","ldloc.0","ret"]
            and red[5].get("operand",{}).get("table")=="MethodDef"
            and red[5]["operand"].get("rid")==0x1322 and red[5].get("bytes")=="7322130006"
            and red[7].get("operand")==red[8].get("offset"),
            "unverified original Color.get_red constructor/return")
    words = tuple(bytes.fromhex(i.get("bytes") or "") for i in red[1:5])
    require(all(len(x)==5 and x[0]==0x22 for x in words),"missing exact original Color binary32 literals")
    rgba=tuple(int.from_bytes(x[1:],"little") for x in words)
    require(rgba==(0x3f800000,0,0,0x3f800000),"original Color.get_red constants changed")
    return rgba


def audit_raycast_owner_math(index, core, mscorlib):
    """Prove opaque Component.gameObject and the exact Mono float Abs body."""
    c = {(r.get("assembly"),r.get("metadata_token")):r for r in index["classes"]}
    names = {("UnityEngine.CoreModule.dll","0x02000028"):"UnityEngine.Component",
             ("UnityEngine.CoreModule.dll","0x0200003c"):"UnityEngine.GameObject",
             ("mscorlib.dll","0x02000682"):"System.Math"}
    require(all(c.get(k,{}).get("full_name")==n for k,n in names.items()),
            "raycast owner/Abs needs exact original Component, GameObject and System.Math metadata")
    getter = core.get(0x06000360,{})
    require(getter.get("assembly")=="UnityEngine.CoreModule.dll" and getter.get("declaring_type_token")=="0x02000028"
            and getter.get("type")=="UnityEngine.Component" and getter.get("name")=="get_gameObject"
            and getter.get("signature_hex")=="20001280f0" and getter.get("is_static") is False
            and getter.get("is_virtual") is False and getter.get("body_status") in {"no_body","native_or_abstract"}
            and not getter.get("instructions") and re.search(r"(?m)^miInternalCall\s+True\s*$",
                   getter.get("implementation_flags") or ""), "unverified original Component.get_gameObject internal call")
    absolute = mscorlib.get(0x06003efe,{})
    require(absolute.get("assembly")=="mscorlib.dll" and absolute.get("declaring_type_token")=="0x02000682"
            and absolute.get("name")=="Abs" and absolute.get("type")=="System.Math"
            and absolute.get("signature_hex")=="00010c0c" and absolute.get("is_static") is True
            and absolute.get("body_status")=="decoded" and absolute.get("exception_handlers")==[],
            "unverified original System.Math.Abs(Single)")
    ops = absolute.get("instructions") or []
    require([normalize(i["opcode"]) for i in ops] ==
            ["ldarg.0","ldc.r4","bge.un","ldarg.0","neg","br","ldarg.0","ret"]
            and ops[1].get("bytes")=="2200000000" and ops[2].get("operand")==ops[6].get("offset")
            and ops[5].get("operand")==ops[7].get("offset"),
            "original Math.Abs must preserve unordered values and either signed zero")
    wrapper = core.get(0x060009ba)
    if wrapper is None or ("UnityEngine.CoreModule.dll","0x02000075") not in c:
        return (0x06000360,0x06003efe)
    require(c.get(("UnityEngine.CoreModule.dll","0x02000075"),{}).get("full_name")=="UnityEngine.Mathf"
            and wrapper.get("assembly")=="UnityEngine.CoreModule.dll"
            and wrapper.get("declaring_type_token")=="0x02000075" and wrapper.get("type")=="UnityEngine.Mathf"
            and wrapper.get("name")=="Abs" and wrapper.get("signature_hex")=="00010c0c"
            and wrapper.get("is_static") is True and wrapper.get("body_status")=="decoded"
            and wrapper.get("exception_handlers")==[] and wrapper.get("local_signature_hex")=="07010c",
            "unverified original Mathf.Abs(Single) wrapper")
    ops = wrapper.get("instructions") or []
    require([normalize(i["opcode"]) for i in ops]==
            ["nop","ldarg.0","call","conv.r4","stloc.0","br","ldloc.0","ret"]
            and scoped_mscorlib_member(ops[2].get("operand"),"System.Math::Abs","00010c0c")
            and ops[2]["operand"].get("rid")==0x75 and ops[5].get("operand")==ops[6].get("offset"),
            "original Mathf.Abs must round the scoped System.Math.Abs binary32 result")
    return (0x06000360,0x06003efe,0x060009ba)


PLAYER_INPUT_AWAKE, PLAYER_INPUT_BASE_AWAKE = 0x06004247, 0x0600095f
PLAYER_AWAKE_ABI = {
    PLAYER_INPUT_AWAKE: ("0x02000ac9","PlayerInput",
                         ("ldarg.0","call","ldarg.0","ldarg.0","call","stfld","ret")),
    PLAYER_INPUT_BASE_AWAKE: ("0x0200035c","AbstractMonoBehaviour",("ldarg.0","ldc.i4.0","call","ret")),
}


def check_player_input_awake_sites(methods, types, proof=None):
    for token,(owner,name,ops) in PLAYER_AWAKE_ABI.items():
        row = methods.get(token,{})
        require(row.get("assembly")=="Assembly-CSharp.dll" and row.get("declaring_type_token")==owner
                and row.get("type")==name and row.get("name")=="Awake" and row.get("signature_hex")=="200001"
                and row.get("is_static") is False and row.get("is_virtual") is True
                and row.get("body_status")=="decoded" and row.get("exception_handlers")==[]
                and not row.get("local_signature_hex")
                and tuple(i["opcode"] for i in row.get("instructions",[]))==ops,
                "original PlayerInput.Awake or its virtual managed base changed")
    base = methods[PLAYER_INPUT_BASE_AWAKE]["instructions"][2]
    lookup, store = methods[PLAYER_INPUT_AWAKE]["instructions"][4:6]
    edge = methods[PLAYER_INPUT_AWAKE]["instructions"][1].get("operand",{})
    field = store.get("operand",{})
    member, spec = base.get("operand",{}), lookup.get("operand",{})
    offset = (base["offset"],lookup["offset"])
    require(edge.get("table")=="MethodDef" and edge.get("rid")==0x95f
            and unity_layer_member(member,"UnityEngine.MonoBehaviour::set_useGUILayout","20010102")
            and member.get("rid")==0x429 and spec.get("rid")==0x21b
            and spec.get("scope_public_key_token")=="" and unity_component_type(spec,types)=="0x020009d2"
            and field.get("table")=="Field" and field.get("rid")==0x48b7
            and field.get("declaring_type_token")=="0x02000ac9" and field.get("symbol")=="PlayerInput::player"
            and (proof is None or proof==offset), "original Awake scoped setter/lookup/store mismatch")
    return offset


def prove_player_input_awake(original_path, methods, types):
    """Authenticate both exact original IL bodies, TypeDefs, and opaque Unity binding."""
    try:
        from .cuphead_collision_layout import Metadata, rows, blob, table_name, type_name, CilMethodBody, _DnfileMethodBodyReader
    except ImportError:
        from cuphead_collision_layout import Metadata, rows, blob, table_name, type_name, CilMethodBody, _DnfileMethodBodyReader
    proof = check_player_input_awake_sites(methods,types)
    md = Metadata(original_path)
    try:
        tables=md.game.net.mdtables
        asm, classes, definitions, fields, members, specs = (rows(tables,n) for n in
            ("Assembly","TypeDef","MethodDef","Field","MemberRef","MethodSpec"))
        require(len(asm)==1 and str(asm[0].Name)=="Assembly-CSharp","Awake requires original Assembly-CSharp")
        player,base,controller=(classes[i-1] for i in (0xac9,0x35c,0x9d2))
        require(type_name(controller)=="AbstractPlayerController" and table_name(player.Extends)=="TypeDef"
                and player.Extends.row is base,"wrong raw original PlayerInput inheritance")
        field=fields[0x48b7-1]
        require(str(field.Name)=="player" and not field.Flags.fdStatic and blob(field.Signature).hex()=="0612a748"
                and any(e.row is field for e in player.FieldList),"wrong raw original PlayerInput player field")
        expected = {PLAYER_INPUT_AWAKE:{1:0x0600095f,4:0x2b00021b,5:0x040048b7},
                    PLAYER_INPUT_BASE_AWAKE:{2:0x0a000429}}
        for token,(owner,name,_ops) in PLAYER_AWAKE_ABI.items():
            row=methods[token]
            raw=definitions[(token&0xffffff)-1]
            raw_owner=classes[(int(owner,16)&0xffffff)-1]
            require(type_name(raw_owner)==name and any(e.row is raw for e in raw_owner.MethodList)
                    and str(raw.Name)=="Awake" and blob(raw.Signature).hex()=="200001"
                    and raw.Flags.mdVirtual and not raw.Flags.mdStatic and int(raw.Rva)==row.get("rva"),
                    "wrong raw original Awake method identity")
            body=CilMethodBody(_DnfileMethodBodyReader(md.game,raw))
            require(not body.exception_handlers and body.local_var_sig_tok is None
                    and len(body.instructions)==len(row["instructions"])
                    and all(int(i.offset)==a.get("offset") and i.opcode.name==a.get("opcode")
                            and i.get_bytes().hex()==a.get("bytes") for i,a in zip(body.instructions,row["instructions"]))
                    and all(getattr(body.instructions[i].operand,"value",None)==t for i,t in expected[token].items()),
                    "wrong raw original Awake CIL")
        spec=specs[0x21b-1]
        sig=blob(spec.Instantiation)
        require(sig==bytes.fromhex(methods[PLAYER_INPUT_AWAKE]["instructions"][4]["operand"]["instantiation_hex"])
                and table_name(spec.Method)=="MemberRef","wrong raw Awake GetComponent specialization")
        for member, name, mt, signature_hex in (
                (members[0x429-1],"set_useGUILayout","UnityEngine.MonoBehaviour","20010102"),
                (spec.Method.row,"GetComponent","UnityEngine.Component","3001001e00")):
            require(str(member.Name)==name and blob(member.Signature).hex()==signature_hex
                    and table_name(member.Class)=="TypeRef","wrong raw original Awake Unity member")
            ref=member.Class.row
            scope=ref.ResolutionScope
            require(table_name(scope)=="AssemblyRef" and str(scope.row.Name)=="UnityEngine.CoreModule"
                    and not blob(scope.row.PublicKey),"wrong raw original Awake Unity scope")
            engine,owner,library=md.resolve_ref(tables,ref)
            require(library=="UnityEngine.CoreModule" and type_name(owner)==mt,"wrong raw Awake Unity TypeDef")
            targets=[e.row for e in owner.MethodList if str(e.row.Name)==name
                     and blob(e.row.Signature).hex()==signature_hex and not e.row.Flags.mdStatic]
            require(len(targets)==1,"wrong raw original Awake Unity overload")
            if name=="set_useGUILayout":
                raw=targets[0]
                require(rows(engine,"TypeDef")[0x79-1] is owner and rows(engine,"MethodDef")[0xa28-1] is raw
                        and raw.ImplFlags.miInternalCall and not raw.Rva,
                        "original Awake setter is not the verified opaque CoreModule call")
    finally:
        md.close()
    return proof


RAYCAST_PLATFORM_SITE_RID = 0x88
RAYCAST_PLATFORM_OWNER = "0x01000012"
RAYCAST_PLATFORM_TARGET = "0x0200043c"


def raycast_platform_null_branch(items, positions, locals_, proof):
    """Only specialize null on the authenticated platform lookup's typed join."""
    site = positions.get(proof["offset"])
    if site is None or not 4 <= site < len(items)-1 or len(locals_)<=21:
        return None
    pred, nil, jump, load, call, store = items[site-4:site+2]
    if [normalize(i["opcode"]) for i in (pred,nil,jump,load,call,store)] != [
            "brfalse","ldnull","br","ldloc.s","callvirt","stloc.s"]:
        return None
    def slot(op, n):
        return op.get("operand") == n or str(op.get("operand")).lower() == f"local(0x{n:04x})"
    if (pred.get("operand")==load["offset"] and jump.get("operand")==store["offset"]
            and slot(load,20) and slot(store,21)
            and locals_[20]=="ref:"+RAYCAST_PLATFORM_OWNER and locals_[21]=="ref:"+RAYCAST_PLATFORM_TARGET
            and raycast_platform_operand_matches(call.get("operand"),proof)):
        return site-3
    return None


def raycast_platform_instantiation(blob, definitions):
    """Resolve only a raw one-class MethodSpec instantiation from this module."""
    require(blob[:3] == b"\x0a\x01\x12", "raycast platform lookup requires exactly one class generic argument")
    token,end = class_token_at(blob,3,allow_external=False)
    rid = int(token,16) & 0xffffff
    require(end == len(blob) and 0 < rid <= len(definitions), "unresolved raycast generic argument TypeDef")
    raw = definitions[rid-1]
    require(token == RAYCAST_PLATFORM_TARGET and str(raw.TypeNamespace or "") == ""
            and str(raw.TypeName) == "LevelPlatform", "raw raycast MethodSpec does not resolve the original LevelPlatform")
    return token


def raycast_platform_operand_matches(operand, proof):
    return (isinstance(operand,dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "MethodSpec" and operand.get("rid") == RAYCAST_PLATFORM_SITE_RID
            and operand.get("symbol") == "GetComponent"
            and operand.get("declaring_symbol") == "UnityEngine.GameObject::GetComponent"
            and operand.get("scope_assembly") == "UnityEngine.CoreModule"
            and operand.get("scope_public_key_token") == "" and operand.get("signature_hex") == "3001001e00"
            and operand.get("instantiation_hex") == proof["instantiation_hex"])


GROUNDED_PLATFORM_FIELDS = ((0x44c5,"LevelPlayerMotor::directionManager","0x02000a1f"),
                            (0x4541,"DirectionManager::down","0x02000a2d"),
                            (0x4546,"Hit::gameObject","0x02000a2e"))


def grounded_platform_site(items, site):
    if not 4 <= site < len(items)-1:
        return False
    window=items[site-4:site+2]
    return ([i["opcode"] for i in window]==["ldarg.0","ldfld","ldfld","ldfld","callvirt","stloc.0"]
            and all(isinstance(i.get("operand"),dict) and i["operand"].get("kind")=="metadata_token"
                    and i["operand"].get("table")=="Field" and i["operand"].get("rid")==rid
                    and i["operand"].get("symbol")==symbol and i["operand"].get("declaring_type_token")==owner
                    for i,(rid,symbol,owner) in zip(window[1:4],GROUNDED_PLATFORM_FIELDS)))


def prove_raycast_platform_getcomponent(original_path, record, grounded_record=None):
    """Resolve original raw call, generic argument and exact Unity owner. Never annotate legacy input."""
    require(record.get("assembly")=="Assembly-CSharp.dll" and record.get("metadata_token")=="0x06003dae"
            and record.get("declaring_type_token")=="0x02000a1f" and record.get("type")=="LevelPlayerMotor"
            and record.get("name")=="HandleRaycasts" and record.get("signature_hex")=="200001"
            and record.get("body_status")=="decoded" and record.get("exception_handlers")==[],
            "raycast platform proof needs the untouched original HandleRaycasts")
    try:
        from .cuphead_collision_layout import Metadata, rows, blob, table_name, type_name, CilMethodBody, _DnfileMethodBodyReader
    except ImportError:
        from cuphead_collision_layout import Metadata, rows, blob, table_name, type_name, CilMethodBody, _DnfileMethodBodyReader
    metadata = Metadata(original_path)
    try:
        tables = metadata.game.net.mdtables
        assemblies, types, definitions, specs = (rows(tables,t) for t in ("Assembly","TypeDef","MethodDef","MethodSpec"))
        require(len(assemblies)==1 and str(assemblies[0].Name)=="Assembly-CSharp"
                and len(types)>=0xa1f and len(definitions)>=0x3dae and len(specs)>=RAYCAST_PLATFORM_SITE_RID,
                "raw original game metadata does not contain HandleRaycasts and MethodSpec 0x88")
        motor, method = types[0xa1f-1], definitions[0x3dae-1]
        require(type_name(motor)=="LevelPlayerMotor" and any(m.row is method for m in motor.MethodList)
                and str(method.Name)=="HandleRaycasts" and blob(method.Signature).hex()=="200001"
                and int(method.Rva)==record.get("rva"),
                "raw HandleRaycasts owner or method signature differs from decoded audit")
        spec = specs[RAYCAST_PLATFORM_SITE_RID-1]
        inst = blob(spec.Instantiation)
        platform = raycast_platform_instantiation(inst,types)
        require(table_name(spec.Method)=="MemberRef" and spec.Method.row is not None,
                "raycast MethodSpec 0x88 has no resolvable original external member")
        member = spec.Method.row
        require(str(member.Name)=="GetComponent" and blob(member.Signature).hex()=="3001001e00"
                and table_name(member.Class)=="TypeRef" and member.Class.row is not None,
                "raw raycast MethodSpec 0x88 is not the instance Unity GetComponent generic overload")
        assembly_ref = member.Class.row.ResolutionScope
        require(table_name(assembly_ref)=="AssemblyRef" and str(assembly_ref.row.Name)=="UnityEngine.CoreModule"
                and not blob(assembly_ref.row.PublicKey),
                "raw raycast GameObject receiver has wrong AssemblyRef scope")
        engine, gameobject, scope = metadata.resolve_ref(tables,member.Class.row)
        require(scope=="UnityEngine.CoreModule" and type_name(gameobject)=="UnityEngine.GameObject",
                "raw raycast MethodSpec 0x88 is not a GameObject receiver in the exact CoreModule")
        getters = [m.row for m in gameobject.MethodList if str(m.row.Name)=="GetComponent"
                   and blob(m.row.Signature).hex()=="3001001e00" and not m.row.Flags.mdStatic]
        engine_methods, engine_types = rows(engine,"MethodDef"), rows(engine,"TypeDef")
        require(len(getters)==1 and len(engine_methods)>=0x46a and getters[0] is engine_methods[0x46a-1]
                and len(engine_types)>=0x3c and engine_types[0x3c-1] is gameobject,
                "raw original GameObject GetComponent<T> definition was not authenticated")
        body = CilMethodBody(_DnfileMethodBodyReader(metadata.game,method))
        slot = body.local_var_sig_tok
        signatures = rows(tables,"StandAloneSig")
        require(slot is not None and slot.table==0x11 and 0 < slot.rid <= len(signatures)
                and blob(signatures[slot.rid-1].Signature).hex()==record.get("local_signature_hex"),
                "raw original HandleRaycasts locals disagree with decoded audit")
        annotated = record.get("instructions") or []
        original = body.instructions
        require(len(annotated)==len(original) and all(int(ins.offset)==item.get("offset")
                and ins.opcode.name==item.get("opcode") and bytes(ins.get_bytes()).hex()==item.get("bytes")
                for ins,item in zip(original,annotated)), "raw original HandleRaycasts body disagrees with decoded audit")
        sites = [i for i,ins in enumerate(original)
                 if ins.opcode.name=="callvirt" and getattr(ins.operand,"value",None)==0x2b000088]
        require(len(sites)==1 and 0 < sites[0] < len(original)-1, "raw original raycast MethodSpec call site is not unique")
        site = sites[0]
        require(original[site-1].opcode.name=="ldloc.s" and getattr(original[site-1].operand,"index",None)==20
                and original[site+1].opcode.name=="stloc.s" and getattr(original[site+1].operand,"index",None)==21,
                "raw original raycast MethodSpec receiver/result local site changed")
        proof = dict(offset=int(original[site].offset),target=platform,instantiation_hex=inst.hex())
        require(raycast_platform_operand_matches(annotated[site].get("operand"),proof),
                "raycast MethodSpec decoded audit is not freshly and exactly scoped")
        if grounded_record is not None:
            r=grounded_record
            require(len(definitions)>=0x3db0 and r.get("assembly")=="Assembly-CSharp.dll"
                    and r.get("metadata_token")=="0x06003db0" and r.get("declaring_type_token")=="0x02000a1f"
                    and r.get("type")=="LevelPlayerMotor" and r.get("name")=="OnGrounded"
                    and r.get("signature_hex")=="200001" and r.get("body_status")=="decoded"
                    and r.get("exception_handlers")==[] and r.get("local_signature_hex")=="07011290f0",
                    "platform lookup needs untouched original OnGrounded")
            ground=definitions[0x3db0-1]
            require(any(m.row is ground for m in motor.MethodList) and str(ground.Name)=="OnGrounded"
                    and blob(ground.Signature).hex()=="200001" and int(ground.Rva)==r.get("rva"),
                    "raw OnGrounded method does not match audit")
            raw=CilMethodBody(_DnfileMethodBodyReader(metadata.game,ground))
            slot=raw.local_var_sig_tok
            require(not raw.exception_handlers and slot is not None and slot.table==0x11
                    and 0<slot.rid<=len(signatures)
                    and blob(signatures[slot.rid-1].Signature).hex()=="07011290f0",
                    "original OnGrounded needs one exact LevelPlatform local")
            actual, decoded = raw.instructions,r.get("instructions") or []
            require(len(actual)==len(decoded) and all(int(i.offset)==a.get("offset")
                    and i.opcode.name==a.get("opcode") and i.get_bytes().hex()==a.get("bytes")
                    for i,a in zip(actual,decoded)), "raw original OnGrounded body disagrees with audit")
            sites=[i for i,op in enumerate(actual) if getattr(op.operand,"value",None)==0x2b000088]
            require(len(sites)==1 and grounded_platform_site(decoded,sites[0])
                    and all(getattr(actual[sites[0]-3+n].operand,"value",None)==(0x04000000|rid)
                            for n,(rid,_,_) in enumerate(GROUNDED_PLATFORM_FIELDS))
                    and raycast_platform_operand_matches(decoded[sites[0]].get("operand"),proof),
                    "raw OnGrounded platform lookup isn't the scoped inline GameObject receiver")
            proof["grounded_offset"]=int(actual[sites[0]].offset)
        return proof
    finally:
        metadata.close()


def audit_raycast_world_position(index, methods):
    """Prove original CoreModule Transform.get_position's opaque Vector3 out call."""
    core, owner, vector = "UnityEngine.CoreModule.dll", "0x020000e9", "0x02000070"
    classes = {r.get("metadata_token"):r for r in index["classes"] if r.get("assembly")==core}
    require(classes.get(owner,{}).get("full_name")=="UnityEngine.Transform"
            and classes.get(vector,{}).get("full_name")=="UnityEngine.Vector3"
            and classes[vector].get("layout_kind")=="sequential" and classes[vector].get("base_type")=="System.ValueType",
            "raycast world pose requires exact CoreModule Transform and sequential Vector3")
    fields = classes[vector].get("field_metadata") or []
    require(all(type(f.get("static")) is bool for f in fields)
            and [(f.get("name"),f.get("signature_hex")) for f in fields if not f["static"]]
            == [("x","060c"),("y","060c"),("z","060c")], "raycast pose needs three ordered binary32 words")
    def method(token,name,sig,internal):
        row = methods.get(token,{})
        require(row.get("assembly")==core and row.get("declaring_type_token")==owner
                and row.get("type")=="UnityEngine.Transform" and row.get("name")==name
                and row.get("signature_hex")==sig and row.get("is_static") is False and row.get("is_virtual") is False
                and re.search(r"(?m)^miInternalCall\s+"+("True" if internal else "False")+r"\s*$",
                              row.get("implementation_flags") or ""), "unverified exact CoreModule Transform::"+name)
        return row
    wrapper = method(0x0600113a,"get_position","20001181c0",False)
    target = method(0x0600113c,"INTERNAL_get_position","200101101181c0",True)
    require(target.get("body_status") in {"no_body","native_or_abstract"} and not target.get("instructions"),
            "native world-position snapshot is not the original opaque engine call")
    ops = wrapper.get("instructions") or []
    require(wrapper.get("body_status")=="decoded" and wrapper.get("exception_handlers")==[]
            and wrapper.get("local_signature_hex")=="07021181c01181c0"
            and [normalize(i["opcode"]) for i in ops]==["nop","ldarg.0","ldloca.s","call",
                                                          "ldloc.0","stloc.1","br","ldloc.1","ret"]
            and (ops[2].get("operand")==0 or str(ops[2].get("operand")).lower()=="local(0x0000)")
            and ops[6].get("operand")==ops[7].get("offset"),
            "original world-position wrapper must return the exact Vector3 out snapshot")
    call = ops[3].get("operand")
    require(isinstance(call,dict) and (call.get("kind"),call.get("table"),call.get("rid"),call.get("symbol"))
            == ("metadata_token","MethodDef",0x113c,"UnityEngine.Transform::INTERNAL_get_position"),
            "unknown CoreModule world-position native call site")
    return (0x0600113a,0x0600113c)


def audit_transform_parent_property(index, methods):
    """Verify the original non-RectTransform wrapper path without substituting SetParent."""
    assembly, transform = "UnityEngine.CoreModule.dll", "0x020000e9"
    rect = "0x020000ed"
    by_token = {r.get("metadata_token"):r for r in index["classes"] if r.get("assembly") == assembly}
    require(by_token.get(transform,{}).get("full_name") == "UnityEngine.Transform"
            and by_token.get(rect,{}).get("full_name") == "UnityEngine.RectTransform"
            and by_token[rect].get("base_type") == "UnityEngine.Transform",
            "missing exact original Transform and RectTransform metadata")
    for token,name,internal in ((0x0600115d,"set_parent",False),(0x0600115f,"set_parentInternal",True)):
        row = methods.get(token,{})
        require(row.get("assembly") == assembly and row.get("declaring_type_token") == transform
                and row.get("type") == "UnityEngine.Transform" and row.get("name") == name
                and row.get("signature_hex") == "2001011283a4" and row.get("is_static") is False
                and not row.get("is_virtual") and bool(re.search(
                    r"(?m)^miInternalCall\s+" + ("True" if internal else "False") + r"\s*$",
                    row.get("implementation_flags") or "")),
                "missing exact original Transform::" + name)
        if internal:
            require(row.get("body_status") in {"no_body","native_or_abstract"} and not row.get("instructions"),
                    "original set_parentInternal must remain an opaque engine boundary")
            continue
        require(row.get("body_status") == "decoded" and row.get("exception_handlers") == [],
                "original Transform.parent setter body did not decode")
        ops = row.get("instructions") or []
        expected = ("nop","ldarg.0","isinst","brfalse","ldstr","ldarg.0","call","ldarg.0","ldarg.1","call","ret")
        require(tuple(normalize(i["opcode"]) for i in ops) == expected,
                "original parent setter no longer has the exact RectTransform warning branch")
        kind, warning, invoke = (ops[n].get("operand") for n in (2,6,9))
        expected_operands = ((kind,"TypeDef",0xed,"UnityEngine.RectTransform"),
                             (warning,"MethodDef",0x422,"UnityEngine.Debug::LogWarning"),
                             (invoke,"MethodDef",0x115f,"UnityEngine.Transform::set_parentInternal"))
        require(all(isinstance(op,dict) and op.get("kind") == "metadata_token"
                    and (op.get("table"),op.get("rid"),op.get("symbol")) == (table,rid,symbol)
                    for op,table,rid,symbol in expected_operands) and ops[3].get("operand") == ops[7].get("offset"),
                "unknown RectTransform warning or non-Rect native setter path")
    return True


def audit_transform_reset_constants(index, methods):
    """Read Vector3.{zero,one} from their original static initializer and getters."""
    types = [r for r in index["classes"] if r.get("assembly") == "UnityEngine.CoreModule.dll"
             and r.get("full_name") == "UnityEngine.Vector3"]
    owner = "0x02000070"
    require(len(types) == 1 and types[0].get("metadata_token") == owner
            and types[0].get("layout_kind") == "sequential" and types[0].get("base_type") == "System.ValueType",
            "reset constants need the original sequential CoreModule Vector3")
    metadata = types[0].get("field_metadata", [])
    require(all(type(f.get("static")) is bool for f in metadata)
            and [(f.get("name"), f.get("signature_hex")) for f in metadata if not f["static"]]
            == [(c, "060c") for c in ("x","y","z")],
            "original reset vectors require ordered binary32 components")
    def body(token, name, sig):
        r = methods.get(token, {})
        require(r.get("assembly") == "UnityEngine.CoreModule.dll" and r.get("declaring_type_token") == owner
                and r.get("type") == "UnityEngine.Vector3" and r.get("name") == name and r.get("signature_hex") == sig
                and r.get("body_status") == "decoded" and r.get("exception_handlers") == [],
                "missing exact original CoreModule Vector3::" + name)
        return r.get("instructions") or []
    def field(ins, rid, name, operation):
        op = ins.get("operand")
        return (ins.get("opcode") == operation and isinstance(op, dict) and op.get("kind") == "metadata_token"
                and op.get("table") == "Field" and op.get("rid") == rid and op.get("declaring_type_token") == owner
                and op.get("symbol") == "UnityEngine.Vector3::" + name)
    ctor = [i for i in body(0x060008c4, ".ctor", "2003010c0c0c") if i["opcode"] != "nop"]
    require([i["opcode"] for i in ctor] == ["ldarg.0","ldarg.1","stfld","ldarg.0","ldarg.2","stfld",
                                           "ldarg.0","ldarg.3","stfld","ret"]
            and all(field(ctor[2+3*i], 0xbe+i,c,"stfld") for i,c in enumerate(("x","y","z"))),
            "Vector3 constructor does not preserve three exact components")
    init = body(0x06000908, ".cctor", "000001")
    constants = {}
    for i, name in enumerate(("zero", "one")):
        rid = 0xc1+i
        seek = [f for f in metadata if f.get("metadata_token") == f"0x04{rid:06x}"]
        require(len(seek) == 1 and seek[0].get("static") is True and seek[0].get("name") == name+"Vector"
                and seek[0].get("signature_hex") == "061181c0", "exact static Vector3 constant field missing")
        getter = [x for x in body(0x060008f2+i, "get_"+name, "00001181c0") if x["opcode"] != "nop"]
        require([x["opcode"] for x in getter] == ["ldsfld","stloc.0","br","ldloc.0","ret"]
                and field(getter[0],rid,name+"Vector","ldsfld") and getter[2]["operand"] == getter[3]["offset"],
                "unverified original Vector3 constant getter")
        ops = init[i*5:i*5+5]
        require([x["opcode"] for x in ops] == ["ldc.r4"]*3+["newobj","stsfld"]
                and field(ops[4],rid,name+"Vector","stsfld")
                and isinstance(ops[3].get("operand"), dict) and ops[3]["operand"].get("table") == "MethodDef"
                and ops[3]["operand"].get("rid") == 0x8c4,
                "unverified original Vector3 static initializer")
        require(sum(field(ins,rid,name+"Vector","stsfld") for ins in init) == 1,
                "original Vector3 constant is written more than once")
        raw = [bytes.fromhex(x.get("bytes") or "") for x in ops[:3]]
        require(all(len(bits)==5 and bits[0]==0x22 for bits in raw), "missing original Vector3 float literal bytes")
        constants[name] = tuple(int.from_bytes(bits[1:],"little") for bits in raw)
    return constants


def audit_nullable_float(index, mscorlib_methods):
    """Confirm original closed Single layout and exact CoreLib operations before specialization."""
    refs = [r for r in index.get("type_references", []) if r.get("assembly") == "Assembly-CSharp.dll"
            and r.get("metadata_token") == "0x0100009c"]
    require(len(refs) == 1 and refs[0].get("full_name") == "System.Nullable`1"
            and refs[0].get("scope_assembly") == "mscorlib"
            and refs[0].get("scope_public_key_token") == "b77a5c561934e089",
            "missing exact scoped original Nullable<Single> TypeRef")
    core = [r for r in index["classes"] if r.get("assembly") == "mscorlib.dll"
            and r.get("full_name") == "System.Nullable`1"]
    require(len(core) == 1 and core[0].get("metadata_token") == "0x02000060"
            and core[0].get("layout_kind") == "sequential" and core[0].get("base_type") == "System.ValueType",
            "expected original CoreLib sequential Nullable<T>")
    fields = core[0].get("field_metadata") or []
    require(all(type(f.get("static")) is bool for f in fields)
            and [(f.get("name"), f.get("signature_hex")) for f in fields if not f["static"]]
            == [("value", "061300"), ("has_value", "0602")],
            "original Nullable<Single> requires ordered payload then presence flag")
    originals = (
        (0x060006b3, ".ctor", "2001011300", ("ldarg.0","ldc.i4.1","stfld","ldarg.0","ldarg.1","stfld","ret")),
        (0x060006b4, "get_HasValue", "200002", ("ldarg.0","ldfld","ret")),
        (0x060006b5, "get_Value", "20001300", ("ldarg.0","ldfld","brtrue","ldstr","newobj","throw","ldarg.0","ldfld","ret")),
    )
    for token, name, sig, expected in originals:
        row = mscorlib_methods.get(token, {})
        ops = row.get("instructions") or []
        require(row.get("assembly") == "mscorlib.dll" and row.get("declaring_type_token") == "0x02000060"
                and row.get("type") == "System.Nullable`1" and row.get("name") == name
                and row.get("signature_hex") == sig and row.get("body_status") == "decoded"
                and row.get("is_static") is False and row.get("exception_handlers") == []
                and tuple(normalize(i["opcode"]) for i in ops) == expected,
                "unverified original Nullable<T>::" + name)
        def field(i, member):
            op = ops[i].get("operand")
            expected_rid, sig_hex = (0x53, "0602") if member == "has_value" else (0x54, "061300")
            return (isinstance(op, dict) and op.get("kind") == "metadata_token"
                    and op.get("table") == "MemberRef" and op.get("rid") == expected_rid
                    and op.get("symbol") == "::" + member and op.get("signature_hex") == sig_hex)
        if name == ".ctor":
            require(field(2,"has_value") and field(5,"value"), "Nullable constructor changed field targets")
        else:
            require(field(1,"has_value"), "Nullable getter has unexpected flag field")
        if name == "get_Value":
            ex = ops[4].get("operand")
            require(field(7,"value") and ops[2].get("operand") == ops[6].get("offset")
                    and isinstance(ex, dict) and ex.get("kind") == "metadata_token"
                    and ex.get("table") == "MethodDef" and ex.get("rid") == 0x3eeb
                    and ex.get("symbol") == "System.InvalidOperationException::.ctor",
                    "Nullable Value guard or exception target changed")


def core_rect_source(methods, index):
    """Lift CoreModule Rect accessors and the exact Vector2 constructor they invoke."""
    assembly = "UnityEngine.CoreModule.dll"
    values, fields, tokens = {}, {}, {}
    members = {"UnityEngine.Rect": ("m_XMin", "m_YMin", "m_Width", "m_Height"),
               "UnityEngine.Vector2": ("x", "y")}
    for owner, names in members.items():
        rows = [r for r in index["classes"] if r.get("assembly") == assembly and r.get("full_name") == owner]
        require(len(rows) == 1 and rows[0].get("base_type") == "System.ValueType"
                and rows[0].get("layout_kind") == "sequential", f"missing scoped sequential {owner}")
        row, size = rows[0], 4 * len(names)
        token = row["metadata_token"]
        require(re.fullmatch(r"0x02[0-9a-f]{6}", token) and token not in values, "invalid Rect helper type token")
        tokens[owner], values[token] = token, size
        metadata = row.get("field_metadata") or []
        require(all(type(x.get("static")) is bool for x in metadata), f"missing audited {owner} field flags")
        instance = [x for x in metadata if not x["static"]]
        require([(x.get("name"), x.get("signature_hex")) for x in instance] == [(n, "060c") for n in names],
                f"expected exact ordered binary32 fields in {owner}")
        for i, field in enumerate(instance):
            f = field["metadata_token"]
            require(re.fullmatch(r"0x04[0-9a-f]{6}", f) and f not in fields, "invalid Rect helper field token")
            fields[f] = dict(owner=owner, owner_token=token, symbol=f"{owner}::{names[i]}",
                             signature_hex="060c", offset=4*i, object_size=size)
    rect, vec = tokens["UnityEngine.Rect"], tokens["UnityEngine.Vector2"]
    names = (*("get_" + k for k in ("x", "y", "xMin", "yMin", "xMax", "yMax", "center")),
             *("set_" + k for k in ("xMin", "yMin", "xMax", "yMax")), ".ctor")
    selected, ids = {}, {}
    for name in names:
        declaring = vec if name == ".ctor" else rect
        owner = "UnityEngine.Vector2" if name == ".ctor" else "UnityEngine.Rect"
        args = (0x0c, 0x0c) if name == ".ctor" else (0x0c,) if name.startswith("set_") else ()
        result = 1 if args else ("val:" + vec) if name == "get_center" else 0x0c
        found = []
        for token, row in methods.items():
            if (row.get("assembly"), row.get("declaring_type_token"), row.get("type"), row.get("name")) != (assembly, declaring, owner, name):
                continue
            try:
                if signature(row, {}, {}, values) == (args, result, True):
                    found.append((token, row))
            except ValueError:
                continue
        require(len(found) == 1, f"missing or ambiguous scoped {owner}::{name}")
        token, row = found[0]
        require(row.get("body_status") == "decoded" and row.get("exception_handlers") == []
                and row.get("is_static") is False and row.get("instructions")
                and all(re.fullmatch(r"(?:nop|ldarg\.[0-2]|ldfld|stfld|ldloc\.0|stloc\.0|"
                                     r"br(?:\.s)?|call|newobj|ldc\.r4|add|sub|div|ret)", i.get("opcode", ""))
                        for i in row["instructions"]), f"unsupported exact managed body for {owner}::{name}")
        ids[name], selected[token] = token, row
    expected_edges = {"get_center": ("get_x", "get_y", ".ctor"),
                      "set_xMin": ("get_xMax",), "set_yMin": ("get_yMax",)}
    for name, token in ids.items():
        edges = [(i.get("opcode"), i.get("operand")) for i in selected[token]["instructions"]
                 if i.get("opcode") in {"call", "newobj"}]
        expected = expected_edges.get(name, ())
        require(len(edges) == len(expected) and all(
            op == ("newobj" if dep == ".ctor" else "call") and isinstance(operand, dict)
            and operand.get("kind") == "metadata_token" and operand.get("table") == "MethodDef"
            and operand.get("rid") == (ids[dep] & 0xffffff)
            and operand.get("symbol") == (f"UnityEngine.Vector2::{dep}" if dep == ".ctor" else f"UnityEngine.Rect::{dep}")
            for (op, operand), dep in zip(edges, expected)), f"unexpected scoped Rect helper call graph for {name}")
    ctor_body = selected[ids[".ctor"]]["instructions"]
    ctor_body = [i for i in ctor_body if i["opcode"] != "nop"]
    require([i["opcode"] for i in ctor_body] == ["ldarg.0", "ldarg.1", "stfld", "ldarg.0", "ldarg.2", "stfld", "ret"]
            and all(isinstance(i.get("operand"), dict) and i["operand"].get("symbol") == f"UnityEngine.Vector2::{n}"
                    for i, n in zip((ctor_body[2], ctor_body[5]), ("x", "y"))),
            "Vector2 constructor must completely initialize both exact float words")
    source = emit_c(selected, list(selected), fields=fields, value_types=values,
                    core_rect={"rect": rect, "vec": vec, "ctor": ids[".ctor"]})
    # MethodDef RIDs are module-local. Avoid collisions with game exports.
    source = re.sub(r"(?m)^(float|void|cup_v_[0-9a-f]+) (cup_aot_[0-9a-f]+)\(", r"static \1 \2(", source)
    wrappers = []
    for name, token in ids.items():
        if name in {".ctor", "get_x", "get_y"}:
            continue
        body = export_name(token)
        if name == "get_center":
            wrappers.append(f"void cup_u_rect_get_center(u32 *out, unsigned char *rect) {{ "
                            f"{ctype('val:' + vec)} value = {body}(rect); out[0] = value.w[0]; out[1] = value.w[1]; }}")
        elif name.startswith("get_"):
            wrappers.append(f"u32 cup_u_rect_{name}(unsigned char *rect) {{ return cup_u32({body}(rect)); }}")
        else:
            wrappers.append(f"void cup_u_rect_{name}(unsigned char *rect, u32 value) {{ {body}(rect, cup_f32(value)); }}")
    return source + "\n".join(wrappers) + "\n"


def core_quaternion_source(methods, index):
    """Emit the exact pure CoreModule body, with an explicit cross-module ABI."""
    assembly = "UnityEngine.CoreModule.dll"
    tokens, values, fields = core_camera_layout(index)
    quat, vec = tokens["UnityEngine.Quaternion"], tokens["UnityEngine.Vector3"]
    expected = (("val:" + quat, "val:" + vec), "val:" + vec, False)
    matches = []
    for token, row in methods.items():
        if row.get("assembly") == assembly and row.get("declaring_type_token") == quat and row.get("name") == "op_Multiply":
            try:
                if signature(row, {}, {}, values) == expected:
                    matches.append((token, row))
            except ValueError:
                continue
    require(len(matches) == 1, "missing or ambiguous CoreModule Quaternion-vector multiplication overload")
    token, record = matches[0]
    require(record.get("body_status") == "decoded" and record.get("init_locals") is True
            and record.get("exception_handlers") == [] and record.get("is_static") is True
            and record.get("instructions")
            and all(re.fullmatch(r"(?:nop|ldarga(?:\.s)?|ldfld|ldloca(?:\.s)?|(?:ldloc|stloc)(?:\.[0-3s])?"
                                 r"|ldc\.r4|mul|add|sub|stfld|br(?:\.s)?|ret)", i.get("opcode", ""))
                    for i in record["instructions"]),
            "quaternion multiply is not an audited pure binary32 body")
    source = emit_c({token: record}, [token], fields=fields, value_types=values,
                    core_quat={"vec": vec, "quat": quat})
    body_name = "cup_core_quaternion_vector_body"
    vec_type = ctype("val:" + vec)
    # The original MethodDef RID is only unique within its own module.
    # Keep it private so it cannot collide with the same game-module RID.
    source = source.replace(f"{vec_type} {export_name(token)}(", f"static {vec_type} {body_name}(")
    return source + quaternion_adapter(body_name, quat, vec)


def quaternion_adapter(body_name, quat, vec):
    q_type, v_type = ctype("val:" + quat), ctype("val:" + vec)
    return (f"void cup_u_quaternion_mul_vector3(u32 *out, const u32 *q, const u32 *v) {{\n"
            f"    {q_type} qv = {{{{q[0], q[1], q[2], q[3]}}}};\n"
            f"    {v_type} vv = {{{{v[0], v[1], v[2]}}}};\n"
            f"    {v_type} result = {body_name}(qv, vv);\n"
            "    out[0] = result.w[0]; out[1] = result.w[1]; out[2] = result.w[2];\n}\n")


def core_euler_source(methods, index):
    """Emit original managed Euler wrappers, but no guessed engine radians."""
    assembly = "UnityEngine.CoreModule.dll"
    tokens, values, fields = core_camera_layout(index)
    quat, vec = tokens["UnityEngine.Quaternion"], tokens["UnityEngine.Vector3"]
    q, v = "val:" + quat, "val:" + vec
    managed = {}
    for owner, name, abi in (
        (quat, "get_eulerAngles", ((), v, True)),
        (quat, "Internal_ToEulerRad", ((q,), v, False)),
        (quat, "Internal_MakePositive", ((v,), v, False)),
        (vec, "op_Multiply", ((v, 0x0c), v, False)),
        (vec, ".ctor", ((0x0c, 0x0c, 0x0c), 1, True)),
    ):
        candidates = []
        for t, row in methods.items():
            if row.get("assembly") != assembly or row.get("declaring_type_token") != owner or row.get("name") != name:
                continue
            try:
                if signature(row, {}, {}, values) == abi:
                    candidates.append((t, row))
            except ValueError:
                continue
        require(len(candidates) == 1, f"missing or ambiguous original Euler dependency {name}")
        t, row = candidates[0]
        require(row.get("body_status") == "decoded" and row.get("exception_handlers") == []
                and row.get("instructions"), f"Euler dependency needs original managed CIL: {name}")
        managed[t] = row
        if name == "get_eulerAngles":
            root = t
    native = [(t, row) for t, row in methods.items()
              if row.get("assembly") == assembly and row.get("declaring_type_token") == quat
              and row.get("name") == "INTERNAL_CALL_Internal_ToEulerRad"]
    require(len(native) == 1, "missing or ambiguous Unity CoreModule Euler engine call")
    native_token, boundary = native[0]
    require(boundary.get("body_status") == "no_body" and boundary.get("is_static") is True
            and re.search(r"^miInternalCall[ \t]+True[ \t]*$", boundary.get("implementation_flags") or "", re.M),
            "Euler radians boundary is not an original Unity internal call")
    sig = bytes.fromhex(boundary.get("signature_hex") or "")
    require(sig[:5] == b"\x00\x02\x01\x10\x11", "invalid Euler radians Quaternion& signature")
    first, pos = class_token_at(sig, 5)
    require(first == quat and sig[pos:pos+2] == b"\x10\x11", "invalid Euler radians Vector3& signature")
    second, pos = class_token_at(sig, pos+2)
    require(second == vec and pos == len(sig), "invalid Euler radians by-reference ABI")
    wrapper = next(row for row in managed.values() if row["name"] == "Internal_ToEulerRad")
    calls = [i.get("operand") for i in wrapper["instructions"] if i.get("opcode") == "call"]
    require(len(calls) == 1 and isinstance(calls[0], dict) and calls[0].get("table") == "MethodDef"
            and calls[0].get("rid") == (native_token & 0xffffff), "Euler wrapper does not call the scoped Unity boundary")
    source = emit_c(managed, [root], fields=fields, value_types=values,
                    core_quat={"vec": vec, "quat": quat, "euler_native": native_token})
    require("cup_u_quaternion_to_euler_rad(" in source, "Euler body did not emit its verified engine boundary")
    for t in managed:
        old, new = export_name(t), f"cup_core_euler_{t:08x}"
        source = re.sub(rf"\b{old}\b", new, source)
        source = re.sub(rf"^((?:void|u32|float|cup_v_[0-9a-f]+) {new}\()", lambda m: "static " + m.group(1), source, flags=re.M)
    q_type, v_type = ctype(q), ctype(v)
    return source + (f"void cup_u_quaternion_get_euler_angles(u32 *out, const u32 *q) {{\n"
                     f"    {q_type} qv = {{{{q[0], q[1], q[2], q[3]}}}};\n"
                     f"    {v_type} result = cup_core_euler_{root:08x}((unsigned char *)&qv);\n"
                     "    out[0] = result.w[0]; out[1] = result.w[1]; out[2] = result.w[2];\n}\n")


def compile_object(source, output, compiler, *, quiet=False):
    output = Path(output)
    require(bool(compiler), "compiler command is empty")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        c = Path(tmp) / "managed.c"
        obj = Path(tmp) / "managed.o"
        c.write_text(source, encoding="utf-8")
        subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard",
                        "-mfpu=vfp", "-ffreestanding", "-fno-stack-protector",
                        "-fno-unwind-tables", "-fno-asynchronous-unwind-tables", "-O2", "-fno-fast-math", "-ffp-contract=off", "-fno-math-errno",
                        "-std=c11", "-Wall", "-Wextra", "-Werror", "-c", str(c),
                        "-o", str(obj)], check=True,capture_output=quiet)
        obj.replace(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("methods_jsonl")
    parser.add_argument("--assembly", default="Assembly-CSharp.dll")
    parser.add_argument("--method", type=method_id, action="append", default=[])
    parser.add_argument("--factory", type=method_id, action="append", default=[],
                        help="emit a native factory for an audited, bound class constructor")
    parser.add_argument("--unity-quaternion-euler-helper", action="store_true",
                        help="emit exact managed CoreModule Euler wrapper around a required engine radians provider")
    parser.add_argument("--unity-quaternion-vector-helper", action="store_true",
                        help="emit independently audited pure CoreModule Quaternion-vector rotation")
    parser.add_argument("--unity-rect-helper", action="store_true",
                        help="emit exact audited CoreModule Rect math and center helpers")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--layout", type=Path, help="optional field binding JSON for the selected assembly")
    parser.add_argument("--type-index", type=Path, help="managed type index from a fresh local audit")
    parser.add_argument("--original-game-assembly", type=Path,
                        help="read fresh raw original SetupCollider Layers enum metadata")
    parser.add_argument("--cc", default=os.environ.get("ARM11_CC", "arm-none-eabi-gcc"))
    args = parser.parse_args(argv)
    try:
        if args.unity_quaternion_vector_helper or args.unity_quaternion_euler_helper or args.unity_rect_helper:
            require(sum((args.unity_quaternion_vector_helper, args.unity_quaternion_euler_helper, args.unity_rect_helper)) == 1,
                    "select only one CoreModule helper per object")
            require(args.type_index is not None and not (args.layout or args.method or args.factory)
                    and args.assembly == "UnityEngine.CoreModule.dll",
                    "helper requires --assembly UnityEngine.CoreModule.dll and --type-index only")
            index = json.loads(args.type_index.read_text(encoding="utf-8"))
            helper = (core_rect_source if args.unity_rect_helper else
                      core_euler_source if args.unity_quaternion_euler_helper else core_quaternion_source)
            source = helper(read_methods(args.methods_jsonl, args.assembly), index)
            compile_object(source, args.output, shlex.split(args.cc))
            return 0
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
        managed_strings = False
        managed_ascii_casing = False
        unity_fixed_time = False
        settings_hot_path = False
        settings_hot = None
        bounds_positions = bounds_slots_setup = nullable_float = transform_reset = False
        transform_parent_property = parent_property_proven = level_bounds_insert = False
        level_world_activation = activation_proven = raycast_geometry = False
        raycast_geometry_proof = raycast_world_position_proof = None
        raycast_world_position = raycast_owner_math = raycast_platform_lookup = False
        raycast_platform_proof = None
        player_input_awake = False
        player_input_awake_proof = None
        raycast_color = False
        raycast_color_proof = None
        raycast_owner_math_proof = None
        transform_helpers = None
        unity_vector2_math = False
        unity_camera_values = False
        fixed_time = vector2_math = camera_values = None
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
                    and k != "0x02000000" and type(n) is int and n in (4, 8, 12, 16)
                    for k, n in value_types.items()), "invalid value_types binding")
            unity_camera_values = layout.get("unity_camera_values", False)
            require(type(unity_camera_values) is bool, "unity_camera_values must be Boolean")
            raycast_platform_lookup = layout.get("raycast_platform_lookup", False)
            require(type(raycast_platform_lookup) is bool, "raycast_platform_lookup must be Boolean")
            raycast_color = layout.get("raycast_color",False)
            require(type(raycast_color) is bool, "raycast_color must be Boolean")
            player_input_awake = layout.get("player_input_awake", False)
            require(type(player_input_awake) is bool, "player_input_awake must be Boolean")
            raycast_owner_math = layout.get("raycast_owner_math", False)
            require(type(raycast_owner_math) is bool, "raycast_owner_math must be Boolean")
            raycast_world_position = layout.get("raycast_world_position", False)
            require(type(raycast_world_position) is bool, "raycast_world_position must be Boolean")
            raycast_geometry = layout.get("raycast_geometry", False)
            require(type(raycast_geometry) is bool, "raycast_geometry must be Boolean")
            level_world_activation = layout.get("level_world_activation", False)
            require(type(level_world_activation) is bool, "level_world_activation must be Boolean")
            level_bounds_insert = layout.get("level_bounds_insert", False)
            require(type(level_bounds_insert) is bool, "level_bounds_insert must be Boolean")
            transform_parent_property = layout.get("transform_parent_property", False)
            require(type(transform_parent_property) is bool, "transform_parent_property must be Boolean")
            transform_reset = layout.get("transform_helpers", False)
            require(type(transform_reset) is bool, "transform_helpers must be Boolean")
            nullable_float = layout.get("nullable_float", False)
            require(type(nullable_float) is bool, "nullable_float must be Boolean")
            bounds_slots_setup = layout.get("bounds_slots_setup", False)
            require(type(bounds_slots_setup) is bool, "bounds_slots_setup must be Boolean")
            bounds_positions = layout.get("bounds_positions", False)
            require(type(bounds_positions) is bool, "bounds_positions must be Boolean")
            unity_vector2_math = layout.get("unity_vector2_math", False)
            require(type(unity_vector2_math) is bool, "unity_vector2_math must be Boolean")
            settings_hot_path = layout.get("settings_hot_path", False)
            require(type(settings_hot_path) is bool, "settings_hot_path must be Boolean")
            managed_ascii_casing = layout.get("managed_ascii_casing", False)
            require(type(managed_ascii_casing) is bool, "managed_ascii_casing must be Boolean")
            managed_strings = layout.get("managed_strings", False)
            require(type(managed_strings) is bool, "managed_strings must be Boolean")
            unity_fixed_time = layout.get("unity_fixed_time", False)
            require(type(unity_fixed_time) is bool, "unity_fixed_time must be Boolean")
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
            if settings_hot_path:
                settings_hot = audit_settings_hot_path(index, args.assembly)
                require(ref_types.get(settings_hot[0]) == "SettingsData", "settings hot path needs the typed arena SettingsData binding")
            if unity_fixed_time:
                fixed_time = audit_fixed_time(index, args.assembly)
            reference_classes = {x.get("metadata_token"): x.get("full_name") for x in index["classes"]
                if x.get("assembly") == args.assembly and x.get("base_type") not in (None, "System.ValueType", "System.Enum")}
            check_external_types(externals, index, args.assembly)
            require(all((externals.get(k) if k.startswith("0x01") else reference_classes.get(k)) == n
                        for k, n in ref_types.items()),
                    "reference bindings disagree with the managed type index")
            require(all(verified.get(k) == v for k, v in (enum32 or {}).items()),
                    "explicit enum bindings disagree with the managed type index")
            check_prefixes(base_prefixes, index, args.assembly, ref_types)
            if unity_vector2_math:
                vector2_math = audit_vector2_math(index, externals, value_types)
            if unity_camera_values:
                require(vector2_math is not None, "camera values require audited Vector2 math")
                camera_values = audit_camera_values(index, externals, value_types)
            check_value_types(value_types, index, args.assembly, verified, fields or {}, externals, camera_values, bounds_positions, nullable_float or transform_reset or raycast_world_position)
            type_defs = {c.get("metadata_token") for c in index["classes"] if c["assembly"] == args.assembly}
            require(not managed_strings or MANAGED_STRING_TAG not in type_defs,
                    "native string tag collides with an audited TypeDef")
            require(all(isinstance(v, dict) and v.get("tag") not in type_defs for v in closed_lists.values()),
                    "native list tag collides with an audited TypeDef")
            if raycast_color:
                require(args.assembly=="Assembly-CSharp.dll", "raycast Color needs original game scope")
                raycast_color_proof = audit_raycast_color(index,read_methods(args.methods_jsonl,"UnityEngine.CoreModule.dll"))
            if raycast_owner_math:
                require(args.assembly=="Assembly-CSharp.dll", "raycast owner/Abs requires original game assembly")
                raycast_owner_math_proof = audit_raycast_owner_math(index,
                    read_methods(args.methods_jsonl,"UnityEngine.CoreModule.dll"),
                    read_methods(args.methods_jsonl,"mscorlib.dll"))
                if "0x04004546" in (fields or {}):
                    hits = [r for r in index["classes"] if r.get("assembly")==args.assembly
                            and r.get("metadata_token")==RAYCAST_MOTOR_HIT and r.get("full_name")=="Hit"]
                    require(len(hits)==1, "missing exact original nested Hit for gameObject store")
                    field_meta = [f for f in hits[0].get("field_metadata",[]) if f.get("metadata_token")=="0x04004546"]
                    require(len(field_meta)==1 and field_meta[0].get("name")=="gameObject"
                            and field_meta[0].get("static") is False and field_meta[0].get("signature_hex")==
                            fields["0x04004546"].get("signature_hex")=="061249", "wrong original Hit.gameObject field binding")
            if raycast_world_position:
                require(args.assembly == "Assembly-CSharp.dll", "raycast world pose requires original game scope")
                raycast_world_position_proof = audit_raycast_world_position(
                    index,read_methods(args.methods_jsonl,"UnityEngine.CoreModule.dll"))
            if raycast_geometry:
                require(args.assembly == "Assembly-CSharp.dll", "raycast geometry requires the original game assembly")
                raycast_geometry_proof = audit_raycast_directions(
                    index, read_methods(args.methods_jsonl,"UnityEngine.CoreModule.dll"), vector2_math)
                props = [c for c in index["classes"] if c.get("assembly") == args.assembly
                         and c.get("metadata_token") == RAYCAST_COLLIDER_PROPS and c.get("full_name") == "ColliderProperties"]
                if (fields or {}).keys() & {"0x0400449e","0x0400449f"}:
                    require(len(props)==1, "missing exact original raycast ColliderProperties TypeDef")
                    found = {f.get("metadata_token"):f for f in props[0].get("field_metadata",[])}
                    for fid,name in (("0x0400449e","center"),("0x0400449f","size")):
                        if fid not in fields:
                            continue
                        raw = found.get(fid,{})
                        require(raw.get("name")==name and raw.get("static") is False
                                and raw.get("signature_hex")==fields[fid].get("signature_hex")=="06112d",
                                "original ColliderProperties field metadata mismatch")
                if "0x04004545" in (fields or {}):
                    hits = [c for c in index["classes"] if c.get("assembly") == args.assembly
                            and c.get("metadata_token")==RAYCAST_MOTOR_HIT and c.get("full_name")=="Hit"]
                    require(len(hits)==1, "missing exact original nested LevelPlayerMotor.Hit TypeDef")
                    original = [f for f in hits[0].get("field_metadata",[]) if f.get("metadata_token")=="0x04004545"]
                    require(len(original)==1 and original[0].get("static") is False and original[0].get("name")=="pos"
                            and original[0].get("signature_hex")==fields["0x04004545"].get("signature_hex")=="06112d",
                            "original nested Hit.pos field metadata mismatch")
            if level_world_activation:
                require(args.assembly == "Assembly-CSharp.dll", "world activation requires original game scope")
                activation_proven = audit_gameobject_activation(
                    index, read_methods(args.methods_jsonl,"UnityEngine.CoreModule.dll"))
            if transform_parent_property:
                require(args.assembly == "Assembly-CSharp.dll", "Transform parent property requires original game scope")
                parent_property_proven = audit_transform_parent_property(
                    index, read_methods(args.methods_jsonl,"UnityEngine.CoreModule.dll"))
            if transform_reset:
                require(args.assembly == "Assembly-CSharp.dll", "Transform helpers require the original game assembly")
                transform_helpers = audit_transform_reset_constants(index, read_methods(args.methods_jsonl,"UnityEngine.CoreModule.dll"))
            if nullable_float:
                require(args.assembly == "Assembly-CSharp.dll" and NULLABLE_F32_TAG not in type_defs,
                        "Nullable<Single> requires exact original assembly without reserved-tag conflicts")
                audit_nullable_float(index, read_methods(args.methods_jsonl, "mscorlib.dll"))
                if value_types.get(BOUNDS_ABI["vec3"]) == 12:
                    vec = [c for c in index["classes"] if c["assembly"] == "UnityEngine.CoreModule.dll"
                           and c.get("full_name") == "UnityEngine.Vector3"]
                    require(len(vec) == 1 and vec[0].get("layout_kind") == "sequential"
                            and vec[0].get("base_type") == "System.ValueType",
                            "Nullable position lowering needs the audited CoreModule Vector3 layout")
                    components = vec[0].get("field_metadata") or []
                    require(all(type(f.get("static")) is bool for f in components)
                            and [(f.get("name"), f.get("signature_hex")) for f in components if not f["static"]]
                            == [("x","060c"),("y","060c"),("z","060c")],
                            "Nullable position lowering needs three ordered binary32 components")
            if bounds_positions or bounds_slots_setup or level_bounds_insert:
                for name, expected in (("Rect", ("m_XMin", "m_YMin", "m_Width", "m_Height")),
                                       ("Vector3", ("x", "y", "z"))) if bounds_positions else ():
                    core_types = [c for c in index["classes"] if c["assembly"] == "UnityEngine.CoreModule.dll"
                                  and c.get("full_name") == "UnityEngine." + name]
                    require(len(core_types) == 1 and core_types[0].get("base_type") == "System.ValueType"
                            and core_types[0].get("layout_kind") == "sequential",
                            "Bounds positions require exact CoreModule layout for " + name)
                    core_fields = core_types[0].get("field_metadata", [])
                    require(all(type(f.get("static")) is bool for f in core_fields)
                            and [(f.get("name"), f.get("signature_hex")) for f in core_fields if not f["static"]]
                            == [(n, "060c") for n in expected], "Bounds positions require exact CoreModule fields for " + name)
                require(args.assembly == "Assembly-CSharp.dll" and BOUNDS_ABI["tag"] not in type_defs,
                        "Bounds positions require original game assembly and nonconflicting native tag")
                bounds_type = [c for c in index["classes"] if c["assembly"] == args.assembly
                               and c.get("metadata_token") == BOUNDS_ABI["owner"] and c.get("full_name") == "Bounds"]
                require(len(bounds_type) == 1, "missing exact audited Bounds TypeDef")
                original_fields = {f.get("metadata_token"): f for f in bounds_type[0].get("field_metadata", [])}
                picked_fields = (BOUNDS_INIT_FIELDS if bounds_slots_setup else BOUNDS_FIELDS if bounds_positions
                                 else {"colliders": BOUNDS_FIELDS["colliders"]})
                for name, (rid, sig) in picked_fields.items():
                    tag = f"0x04{rid:06x}"
                    audited = original_fields.get(tag, {})
                    field = (fields or {}).get(tag, {})
                    require(audited.get("name") == name and audited.get("static") is False
                            and audited.get("signature_hex") == field.get("signature_hex") == sig,
                            "unverified original Bounds field layout")
            if "Rewired.Player" in externals.values():
                require(f"0x{REWIRED_PLAYER_TAG:08x}" not in type_defs,
                        "native Rewired.Player tag collides with an audited TypeDef")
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
        require(not managed_strings or args.type_index is not None, "managed strings require an audited type index")
        require(not unity_fixed_time or fixed_time is not None, "fixed time requires a fresh audited type index")
        require(not unity_vector2_math or vector2_math is not None, "Vector2 math requires an audited type index")
        require(not unity_camera_values or camera_values is not None, "camera values require an audited type index")
        require(not settings_hot_path or settings_hot is not None, "settings hot path requires an audited type index")
        require(not raycast_color or raycast_color_proof is not None,
                "raycast Color requires original CoreModule metadata")
        require(not raycast_owner_math or raycast_owner_math_proof is not None,
                "raycast owner/Abs requires original CoreModule and mscorlib metadata")
        require(not raycast_world_position or raycast_world_position_proof is not None,
                "raycast world position requires original scoped CoreModule metadata")
        require(not raycast_geometry or raycast_geometry_proof is not None, "raycast geometry requires original scoped CoreModule metadata")
        require(not transform_parent_property or parent_property_proven, "Transform parent property needs original CoreModule proof")
        require(not transform_reset or transform_helpers is not None, "Transform helpers require original CoreModule metadata")
        require(not nullable_float or args.type_index is not None, "Nullable<Single> requires audited CoreLib metadata")
        methods = read_methods(args.methods_jsonl, args.assembly)
        setup_layer_names = None
        if raycast_platform_lookup:
            require(args.original_game_assembly is not None and args.type_index is not None
                    and args.assembly == "Assembly-CSharp.dll" and 0x06003dae in methods,
                    "raycast platform lookup needs original raw managed DLL and fresh canonical audit")
            raycast_platform_proof = prove_raycast_platform_getcomponent(args.original_game_assembly,methods[0x06003dae],methods.get(0x06003db0))
        if player_input_awake:
            require(args.original_game_assembly is not None and args.type_index is not None
                    and args.assembly == "Assembly-CSharp.dll", "PlayerInput.Awake needs original raw assembly and type index")
            player_input_awake_proof = prove_player_input_awake(args.original_game_assembly,methods,ref_types)
        if args.original_game_assembly is not None and (not (raycast_platform_lookup or player_input_awake) or level_bounds_insert
                                                        or level_world_activation or SETUP_COLLIDER in args.method):
            require(args.assembly == "Assembly-CSharp.dll" and SETUP_COLLIDER in methods,
                    "original game assembly requires decoded SetupCollider audit")
            setup_layer_names = prove_setup_layer_names(args.original_game_assembly, methods[SETUP_COLLIDER])
        if level_bounds_insert:
            require(args.original_game_assembly is not None and args.type_index is not None,
                    "Level Bounds insertion requires fresh original managed metadata")
            prove_setup_bounds_add(args.original_game_assembly, methods[SETUP_COLLIDER])
        if level_world_activation:
            require(activation_proven and args.original_game_assembly is not None and args.type_index is not None,
                    "world activation requires fresh original CoreModule and game metadata")
            prove_setup_activation(args.original_game_assembly,methods[SETUP_COLLIDER])
        source = emit_c(methods, args.method, fields, enum32, ref_types,
                        method_owners, local_signatures, args.factory, object_sizes, arena_ref_writes, base_prefixes, unity_registry, value_types, closed_lists, externals, array_types, fixed_time=fixed_time, vector2_math=vector2_math, camera_values=camera_values, settings_hot=settings_hot,
                        managed_strings=managed_strings, managed_ascii_casing=managed_ascii_casing, bounds_positions=bounds_positions, bounds_slots_setup=bounds_slots_setup, nullable_float=nullable_float, setup_layer_names=setup_layer_names, transform_helpers=transform_helpers, transform_parent_property=parent_property_proven, level_bounds_insert=level_bounds_insert, level_world_activation=activation_proven, raycast_geometry=raycast_geometry_proof, raycast_world_position_proof=raycast_world_position_proof, raycast_owner_math_proof=raycast_owner_math_proof, raycast_platform_proof=raycast_platform_proof, player_input_awake_proof=player_input_awake_proof, raycast_color_proof=raycast_color_proof)
        compile_object(source, args.output, shlex.split(args.cc))
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"ARM11 AOT: {exc}\n")


if __name__ == "__main__":
    main()
