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


def scalar_type(blob, index, enum32):
    require(index < len(blob), "truncated signature")
    marker = blob[index]
    if marker in SCALAR | {1, 0x0c}:
        return marker, index + 1
    if marker == 0x11:  # ELEMENT_TYPE_VALUETYPE, TypeDefOrRefEncoded follows.
        coded, end = compressed_uint(blob, index + 1)
        rid = coded >> 2
        require(coded & 3 == 0 and 0 < rid <= 0xffffff, "enum must be a local TypeDef")
        token = f"0x{0x02000000 | rid:08x}"
        require(enum32.get(token) in {"08", "09"}, f"no verified int32 enum binding for {token}")
        return int(enum32[token], 16), end
    raise Unsupported("signature must use bool, int32, uint32, single, a bound int32 enum, or a void return")


def signature(record, enum32=None):
    blob = bytes.fromhex(record.get("signature_hex") or "")
    require(len(blob) >= 3 and blob[0] in {0, 0x20} and blob[1] <= 32,
            "requires a non-generic default signature")
    enum32 = enum32 or {}
    result, index = scalar_type(blob, 2, enum32)
    args = []
    for _ in range(blob[1]):
        param, index = scalar_type(blob, index, enum32)
        require(param != 1, "void is not a parameter type")
        args.append(param)
    require(index == len(blob), "trailing bytes in method signature")
    return tuple(args), result, bool(blob[0] & 0x20)


def value_kind(marker):
    return "float" if marker == 0x0c else "value"


def ctype(marker):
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


def lower_method(token, record, get_sig, methods, fields, enum32):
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
    states = {0: ()}
    pending = deque([0])
    code = {}
    max_height = 0
    float_slots = set()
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
            return f"{'f' if kind == 'float' else 's'}_{height - depth}"

        def predicate():
            kind = types[-1] if height >= 2 else "value"
            require(kind in {"value", "float"}, "unsupported operand type for comparison")
            return (kind, kind), (compare_float if kind == "float" else compare)(op, stack(2, kind), stack(1, kind))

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
            elif op == "ldc.r4":
                encoded = bytes.fromhex(ins.get("bytes") or "")
                require(len(encoded) == 5 and encoded[0] == 0x22, "ldc.r4 requires the original binary32 literal")
                bits = int.from_bytes(encoded[1:], "little")
                adds, pushed = 1, ("float",)
                statement = f"{stack(0, 'float')} = cup_f32(0x{bits:08x}u);"
            elif op == "dup":
                require(height >= 1, "evaluation stack underflow")
                drops, adds = 1, 2
                required, pushed = (types[-1],), (types[-1], types[-1])
                if types[-1] != "self":
                    statement = f"{stack(0, types[-1])} = {stack(1, types[-1])};"
            elif op == "pop":
                require(height >= 1, "evaluation stack underflow")
                drops, required = 1, (types[-1],)
            elif op in {"ldfld", "stfld"}:
                require(instance, "field access requires a known instance receiver")
                offset, width, marker = field_layout(record, operand, fields, enum32)
                kind = value_kind(marker)
                slot = f"(self + {offset}u)"
                if op == "ldfld":
                    drops, adds, required, pushed = 1, 1, ("self",), (kind,)
                    expr = f"({slot}[0] != 0)" if width == 1 else " | ".join(
                        f"((u32){slot}[{byte}] << {8*byte})" for byte in range(4))
                    if kind == "float":
                        expr = f"cup_f32({expr})"
                    statement = f"{stack(1, kind)} = {expr};"
                else:
                    drops, required = 2, ("self", kind)
                    if width == 1:
                        statement = f"{slot}[0] = ({stack(1)} != 0);"
                    else:
                        source = stack(1, kind)
                        if kind == "float":
                            source = f"cup_u32({source})"
                        statement = " ".join(f"{slot}[{byte}] = (unsigned char)({source} >> {8*byte});"
                                             for byte in range(4))
            elif op in BIN:
                drops, adds = 2, 1
                statement = f"{stack(2)} = {stack(2)} {BIN[op]} {stack(1)};"
            elif op in {"neg", "not"}:
                drops = adds = 1
                statement = f"{stack(1)} = {'0u - ' if op == 'neg' else '~'}{stack(1)};"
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
                        drops = 1
                        expr = f"{'!' if op == 'brfalse' else ''}{stack(1)}"
                    else:
                        drops = 2
                        required, expr = predicate()
                    statement = f"if ({expr}) goto L{dest};"
            elif op == "call":
                require(isinstance(operand, dict) and operand.get("kind") == "metadata_token"
                        and operand.get("table") == "MethodDef", "call requires a same-module MethodDef")
                rid = operand.get("rid")
                require(type(rid) is int and 0 < rid <= 0xffffff, "invalid call RID")
                callee = 0x06000000 | rid
                callee_params, callee_result, receiver = get_sig(callee)
                callee_args = len(callee_params)
                callee_kinds = tuple(map(value_kind, callee_params))
                callee_return = value_kind(callee_result)
                if receiver:
                    require(instance and record.get("type") == methods[callee].get("type"),
                            "instance calls require a same-type receiver")
                drops = callee_args + int(receiver)
                required = ("self",) * int(receiver) + callee_kinds
                adds = int(callee_result != 1)
                pushed = (callee_return,) if adds else ()
                dependencies.add(callee)
                args = (["self"] if receiver else []) + [stack(callee_args-i, kind)
                                                          for i, kind in enumerate(callee_kinds)]
                statement = f"{stack(drops, callee_return) + ' = ' if adds else ''}{export_name(callee)}({', '.join(args)});"
            elif op == "ret":
                drops = int(returns)
                require(height == drops, "incorrect stack height at return")
                successors = []
                required = (value_kind(result),) if returns else ()
                statement = f"return {stack(1, value_kind(result))};" if returns else "return;"
            else:
                raise Unsupported("opcode not implemented")
            require(height >= drops, "evaluation stack underflow")
            required = required if required is not None else ("value",) * drops
            require(types[height-drops:] == required, "evaluation stack type mismatch")
            next_types = types[:height-drops] + (pushed if pushed is not None else ("value",) * adds)
            require(len(next_types) <= 1024, "evaluation stack exceeds supported bound")
            max_height = max(max_height, len(next_types))
            float_slots.update(i for i, kind in enumerate(next_types) if kind == "float")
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

    require(len(code) == len(items), "unreachable instructions are not supported")
    labels = {positions[x["operand"]] for x in items if normalize(x["opcode"]) in BRANCH}
    lines = [declaration(token, get_sig(token)) + " {"]
    if instance:
        lines.append("    if (!self) __builtin_trap();")
    lines.extend(f"    (void)arg{i};" for i in range(nargs))
    lines.extend(f"    u32 s_{i} = 0; (void)s_{i};" for i in range(max_height))
    lines.extend(f"    float f_{i} = 0; (void)f_{i};" for i in sorted(float_slots))
    for i, statement in sorted(code.items()):
        if i in labels:
            lines.append(f"L{i}: ;")
        if statement:
            lines.append(f"    {statement}")
    return "\n".join([*lines, "}"]), dependencies


def field_layout(record, operand, fields, enum32):
    """Validate explicit byte layout for a scalar field of this receiver type."""
    require(isinstance(operand, dict) and operand.get("kind") == "metadata_token"
            and operand.get("table") == "Field", "requires a local FieldDef")
    rid = operand.get("rid")
    require(type(rid) is int and 0 < rid <= 0xffffff, "invalid FieldDef RID")
    binding = fields.get(f"0x{0x04000000 | rid:08x}")
    require(isinstance(binding, dict), "no runtime binding for this field")
    require(binding.get("owner") == record.get("type") and
            binding.get("symbol") == operand.get("symbol") and
            isinstance(binding.get("owner"), str) and
            isinstance(binding.get("symbol"), str) and
            binding["symbol"].startswith(binding["owner"] + "::") and
            isinstance(binding.get("signature_hex"), str),
            "field identity or representation mismatch")
    blob = bytes.fromhex(binding["signature_hex"])
    require(len(blob) >= 2 and blob[0] == 0x06, "invalid field signature")
    marker, end = scalar_type(blob, 1, enum32)
    require(end == len(blob) and marker != 1, "invalid field type")
    offset, size = binding.get("offset"), binding.get("object_size")
    width = 1 if marker == 0x02 else 4
    require(type(offset) is int and type(size) is int and 0 <= offset <= size - width
            and offset % width == 0 and size <= 0x7fffffff, "field is outside the supplied layout or unaligned")
    return offset, width, marker


def emit_c(methods, roots, fields=None, enum32=None):
    """Lower selected methods and their same-module call closure."""
    signatures = {}
    definitions = {}
    enum32 = enum32 or {}

    def get_sig(token):
        require(token in methods, f"unresolved MethodDef {token:#010x}")
        if token not in signatures:
            try:
                signatures[token] = signature(methods[token], enum32)
            except ValueError as exc:
                raise Unsupported(f"MethodDef {token:#010x}: {exc}") from exc
        return signatures[token]

    pending = deque(roots)
    while pending:
        token = pending.popleft()
        if token in definitions:
            continue
        try:
            get_sig(token)
            definitions[token], deps = lower_method(token, methods[token], get_sig, methods, fields or {}, enum32)
        except Unsupported as exc:
            record = methods.get(token, {})
            raise Unsupported(f"{token:#010x} {record.get('type', '')}::{record.get('name', '')}: {exc}") from exc
        pending.extend(sorted(deps))
    require(bool(definitions), "select at least one root method")
    header = ["/* Generated from local managed CIL. */", "typedef unsigned int u32;",
              '_Static_assert(sizeof(u32) == 4, "32-bit stack slots required");']
    bodies = [definitions[t] for t in sorted(definitions)]
    if any("cup_f32(" in x or "cup_u32(" in x for x in bodies):
        header += ['_Static_assert(sizeof(float) == 4 && __FLT_RADIX__ == 2 && __FLT_MANT_DIG__ == 24 && __FLT_MAX_EXP__ == 128, "IEEE binary32 required");']
    if any("cup_f32(" in x for x in bodies):
        header += ["static inline float cup_f32(u32 b) { union { u32 bits; float f; } v = { .bits = b }; return v.f; }"]
    if any("cup_u32(" in x for x in bodies):
        header += ["static inline u32 cup_u32(float f) { union { u32 bits; float f; } v = { .f = f }; return v.bits; }"]
    decls = [declaration(t, get_sig(t)) + ";" for t in sorted(definitions)]
    return "\n\n".join(["\n".join(header + decls), *(definitions[t] for t in sorted(definitions))]) + "\n"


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
    parser.add_argument("--method", type=method_id, action="append", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--layout", type=Path, help="optional field binding JSON for the selected assembly")
    parser.add_argument("--type-index", type=Path, help="managed type index from a fresh local audit")
    parser.add_argument("--cc", default=os.environ.get("ARM11_CC", "arm-none-eabi-gcc"))
    args = parser.parse_args(argv)
    try:
        fields = None
        enum32 = None
        if args.layout:
            layout = json.loads(args.layout.read_text(encoding="utf-8"))
            require(isinstance(layout, dict) and layout.get("assembly") == args.assembly
                    and isinstance(layout.get("fields"), dict), "layout does not match selected assembly")
            fields = layout["fields"]
            enum32 = layout.get("enum32", {})
            require(isinstance(enum32, dict) and all(v in ("08", "09") for v in enum32.values()),
                    "enum32 must map local TypeDef tokens to verified int32/uint32 element types")
        if args.type_index:
            verified = enums_from_type_index(json.loads(args.type_index.read_text(encoding="utf-8")), args.assembly)
            require(all(verified.get(k) == v for k, v in (enum32 or {}).items()),
                    "explicit enum bindings disagree with the managed type index")
            enum32 = verified
        source = emit_c(read_methods(args.methods_jsonl, args.assembly), args.method, fields, enum32)
        compile_object(source, args.output, shlex.split(args.cc))
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"ARM11 AOT: {exc}\n")


if __name__ == "__main__":
    main()
