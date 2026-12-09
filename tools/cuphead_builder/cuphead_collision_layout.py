#!/usr/bin/env python3
"""Prove the original motor's collision-array element layout for the ARM32 port.

Reads metadata from the user's original installation. Does not run Unity,
execute a physics query, or emit game IL or binary assets.
"""
import argparse
import hashlib
import pathlib
import re

try:
    from .cuphead_arm11_aot import compressed_uint
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader, dnfile
except ImportError:
    from cuphead_arm11_aot import compressed_uint
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader, dnfile


def require(condition, message):
    if not condition:
        raise ValueError(message)


def rows(tables, name):
    return getattr(getattr(tables, name, None), "rows", ())


def one(items, message):
    found = list(items)
    require(len(found) == 1, message)
    return found[0]


def blob(field):
    return bytes(getattr(field, "value", field) or b"")


def type_name(row):
    return (f"{row.TypeNamespace}.{row.TypeName}").lstrip(".")


def table_name(index):
    return getattr(getattr(index, "table", None), "name", None)


def align(n, boundary):
    return (n + boundary - 1) & ~(boundary - 1)


def identity(row):
    key = blob(row.PublicKey)
    if key and getattr(row.Flags, "afPublicKey", False):
        key = hashlib.sha1(key).digest()[-8:][::-1]  # CLR public key token.
    return (str(row.Name), row.MajorVersion, row.MinorVersion, row.BuildNumber,
            row.RevisionNumber, str(row.Culture or ""), key)


def field_shape(signature, resolve_value):
    """Return width, alignment and GC reference slots for the supported subset."""
    require(len(signature) >= 2 and signature[0] == 6, "not a CLR field signature")
    kind = signature[1]
    if kind in (0x08, 0x09, 0x0c) and len(signature) == 2:  # i4/u4/r4
        return 4, 4, ()
    if kind == 0x02 and len(signature) == 2:  # managed bool (not P/Invoke BOOL)
        return 1, 1, ()
    if kind in (0x11, 0x12):
        coded, end = compressed_uint(signature, 2)
        require(end == len(signature) and coded >> 2 and coded & 3 in (0, 1),
                "unsupported collision field type token")
        if kind == 0x12:  # CLR class instance reference, not pointer-sized inline data.
            return 4, 4, (0,)
        return resolve_value(coded)
    raise ValueError("unsupported field kind for ARM32 collision value")


class Metadata:
    def __init__(self, game):
        require(dnfile is not None and CilMethodBody is not None, "install dnfile and dncil")
        self.directory = game.parent
        self.files = {}
        self.game = self.load(game)

    def load(self, path):
        if path not in self.files:
            pe = dnfile.dnPE(str(path))
            self.files[path] = pe
            require(getattr(getattr(pe, "net", None), "mdtables", None) is not None,
                    "missing CLR metadata")
        return self.files[path]

    def close(self):
        for pe in self.files.values():
            pe.close()

    def resolve_ref(self, tables, ref):
        scope = ref.ResolutionScope
        require(table_name(scope) == "AssemblyRef", "unsupported TypeRef scope")
        reference = scope.row
        module = str(reference.Name)
        require(re.fullmatch(r"UnityEngine(?:\.[A-Za-z0-9_]+)*", module) is not None,
                "collision value scope is not a Unity Engine assembly")
        other = self.load(self.directory / (module + ".dll")).net.mdtables
        definition = one(rows(other, "Assembly"), "missing exact referenced assembly")
        require(identity(definition) == identity(reference), "Unity assembly identity mismatch")
        name = type_name(ref)
        row = one((r for r in rows(other, "TypeDef") if type_name(r) == name),
                  f"no unique Unity definition for {name}")
        return other, row, module

    def value_layout(self, tables, row, seen=()):
        require(id(row) not in seen, "recursive CLR value layout")
        base = row.Extends
        require(table_name(base) == "TypeRef" and type_name(base.row) == "System.ValueType",
                "not a CLR value type")
        base_scope = base.row.ResolutionScope
        require(table_name(base_scope) == "AssemblyRef" and str(base_scope.row.Name) == "mscorlib",
                "unexpected CLR base assembly")
        require(row.Flags.tdSequentialLayout and not row.Flags.tdExplicitLayout,
                "only sequential Unity value types can be proved")
        layouts = [r for r in rows(tables, "ClassLayout") if r.Parent.row is row]
        require(len(layouts) <= 1, "duplicate class layout metadata")
        packing = layouts[0].PackingSize if layouts else 0
        size_floor = layouts[0].ClassSize if layouts else 0
        require(packing in (0, 1, 2, 4, 8, 16, 32, 64, 128), "invalid CLR packing")
        pack = packing or 8

        def resolve_value(coded):
            definitions = rows(tables, "TypeDef" if coded & 3 == 0 else "TypeRef")
            rid = coded >> 2
            require(1 <= rid <= len(definitions), "missing nested value type")
            child_tables, child = tables, definitions[rid - 1]
            if coded & 3:
                child_tables, child, _ = self.resolve_ref(tables, child)
            require(type_name(child) == "UnityEngine.Vector2", "unverified nested Unity value")
            require([blob(e.row.Signature) for e in child.FieldList if not e.row.Flags.fdStatic]
                    == [b"\x06\x0c", b"\x06\x0c"], "Vector2 fields are not exact binary32 values")
            out = self.value_layout(child_tables, child, (*seen, id(row)))
            require(out[:3] == (8, 4, ()), "Vector2 layout is not two aligned floats")
            return out[:3]

        end, maximum, slots, offsets = 0, 1, [], []
        for entry in row.FieldList:
            field = entry.row
            if field.Flags.fdStatic:
                continue
            width, alignment, refs = field_shape(blob(field.Signature), resolve_value)
            alignment = min(alignment, pack)
            offset = align(end, alignment)
            require(all((offset + ref) % 4 == 0 for ref in refs),
                    "unaligned managed reference slot")
            slots.extend(offset + ref for ref in refs)
            offsets.append((offset, width))
            end, maximum = offset + width, max(maximum, alignment)
        require(end and (size_floor == 0 or size_floor >= end), "invalid explicit class size")
        return align(max(end, size_floor), maximum), maximum, tuple(slots), tuple(offsets)

    def prove(self):
        tables = self.game.net.mdtables
        motor = one((t for t in rows(tables, "TypeDef") if type_name(t) == "LevelPlayerMotor"),
                    "no unique LevelPlayerMotor")
        ctor = one((e.row for e in motor.MethodList if str(e.row.Name) == ".ctor"
                    and blob(e.row.Signature) == b"\x20\x00\x01"), "no unique original motor constructor")
        body = CilMethodBody(_DnfileMethodBodyReader(self.game, ctor))
        instructions = body.instructions
        index = one((n for n, i in enumerate(instructions) if i.opcode.name == "newarr"),
                    "motor constructor did not have a unique allocation")
        require(index >= 2 and index + 1 < len(instructions)
                and instructions[index - 2].opcode.name == "ldarg.0"
                and instructions[index - 1].opcode.name in ("ldc.i4", "ldc.i4.s")
                and instructions[index - 1].operand == 25
                and instructions[index + 1].opcode.name == "stfld",
                "motor no longer allocates a 25-element buffer on this")
        array = instructions[index]
        token = array.operand.value
        rid = token & 0xffffff
        refs = rows(tables, "TypeRef")
        require(token >> 24 == 1 and 1 <= rid <= len(refs), "motor allocation needs external TypeRef")
        ref = refs[rid - 1]
        require(type_name(ref) == "UnityEngine.RaycastHit2D", "motor array element changed")
        hit_buffer = one((entry.row for entry in motor.FieldList
                          if str(entry.row.Name) == "hitBuffer"), "motor hit buffer missing")
        field_token = instructions[index + 1].operand.value
        field_rid = field_token & 0xffffff
        fields = rows(tables, "Field")
        require(field_token >> 24 == 4 and 1 <= field_rid <= len(fields)
                and fields[field_rid - 1] is hit_buffer, "allocation does not store into hitBuffer")
        signature = blob(hit_buffer.Signature)
        require(signature[:3] == b"\x06\x1d\x11", "motor hit buffer is not a value-type array")
        coded, end = compressed_uint(signature, 3)
        require(coded == (rid << 2) | 1 and end == len(signature),
                "motor hit buffer and allocation disagree on element type")
        scope, definition, assembly = self.resolve_ref(tables, ref)
        width, alignment, gc_slots, offsets = self.value_layout(scope, definition)
        return assembly, width, alignment, gc_slots, offsets


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("dll", type=pathlib.Path, help="Original Assembly-CSharp.dll beside Unity modules")
    args = cli.parse_args(argv)
    metadata = None
    try:
        metadata = Metadata(args.dll)
        scope, width, align_bytes, slots, fields = metadata.prove()
    except (ValueError, OSError, AttributeError, TypeError) as exc:
        cli.exit(1, f"ARM32 collision layout wasn't verified: {exc}\n")
    finally:
        if metadata is not None:
            metadata.close()
    print(f"PASS: original collision array element {scope}.RaycastHit2D "
          f"stride={width} alignment={align_bytes} reference_offsets={list(slots)} "
          f"field_widths={list(fields)} (metadata only)")


if __name__ == "__main__":
    main()
