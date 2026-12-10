#!/usr/bin/env python3
"""Prove the original motor's collision-array element layout for the ARM32 port.

Reads metadata from the user's original installation. Does not run Unity,
execute a physics query, or emit game IL or binary assets.
"""
import argparse
import hashlib
import os
import pathlib
import re
import shlex
import struct
import subprocess
import tempfile

try:
    from .cuphead_arm11_aot import closed_list_ctor, compile_object, compressed_uint, emit_c, list_element
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader, _resolve_il_operand, dnfile
except ImportError:
    from cuphead_arm11_aot import closed_list_ctor, compile_object, compressed_uint, emit_c, list_element
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader, _resolve_il_operand, dnfile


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


def original_instruction(pe, insn, *, field_owners=None, field_types=None):
    """Carry exact CIL bytes, including the binary32 operand, to the AOT compiler."""
    return {"offset": int(insn.offset), "opcode": insn.opcode.name,
            "bytes": bytes(insn.get_bytes()).hex(),
            "operand": _resolve_il_operand(pe, insn.operand,
                                           field_owners=field_owners, field_type_tokens=field_types)}


def motor_scalar_stores(instructions, motor, fields):
    """Validate the named original field stores before the unexecuted base call."""
    expected = (("wallMask", "ldc.i4", b"\x06\x08", "<i"),
                ("ceilingMask", "ldc.i4", b"\x06\x08", "<i"),
                ("groundMask", "ldc.i4", b"\x06\x08", "<i"),
                ("timeSinceInputBuffered", "ldc.r4", b"\x06\x0c", "<f"))
    start = 4
    stop = start + 3 * len(expected)
    require(len(instructions) == stop + 3 and
            [i.opcode.name for i in instructions[stop:]] == ["ldarg.0", "call", "ret"],
            "motor scalar initialization boundary changed")
    slots = {}
    for i, (name, tag, signature, encoding) in enumerate(expected):
        receiver, value, store = instructions[start + i * 3:start + i * 3 + 3]
        require((receiver.opcode.name, value.opcode.name, store.opcode.name)
                == ("ldarg.0", tag, "stfld"), "motor scalar store no longer uses an inline CLR literal")
        token = store.operand.value
        rid = token & 0xffffff
        target = one((row.row for row in motor.FieldList if str(row.row.Name) == name), "missing scalar field")
        require(token >> 24 == 4 and 1 <= rid <= len(fields) and fields[rid - 1] is target
                and not target.Flags.fdStatic and blob(target.Signature) == signature and rid not in slots,
                "motor scalar store identity or field signature changed")
        slots[rid] = (name, signature.hex(), struct.pack(encoding, value.operand))
    return stop, slots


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

    def link_engine_base_chain(self, entry_member, game_tables, native_methods, owners, prefixes,
                               local_owner, local_base):
        """Relocate original engine/CLR MethodDefs for this specific constructor smoke."""
        game_refs = rows(game_tables, "MemberRef")
        rid = entry_member.rid
        require(entry_member.table == 0x0a and 1 <= rid <= len(game_refs), "invalid game engine MemberRef")
        entry = game_refs[rid - 1]
        require(table_name(entry.Class) == "TypeRef" and blob(entry.Signature) == b"\x20\x00\x01"
                and str(entry.Name) == ".ctor", "invalid Unity entry signature")
        engine_tables, engine_type, module = self.resolve_ref(game_tables, entry.Class.row)
        require(module == "UnityEngine.CoreModule" and type_name(engine_type) == "UnityEngine.MonoBehaviour",
                "motor's engine base identity changed")
        engine = self.load(self.directory / (module + ".dll"))
        engine_types, engine_methods = rows(engine_tables, "TypeDef"), rows(engine_tables, "MethodDef")

        def ctor(type_def):
            return one((n.row for n in type_def.MethodList if str(n.row.Name) == ".ctor"
                        and blob(n.row.Signature) == b"\x20\x00\x01"), "ambiguous base constructor")

        order = ("UnityEngine.MonoBehaviour", "UnityEngine.Behaviour", "UnityEngine.Component",
                 "UnityEngine.Object", "System.Object")
        method_ids = {name: 0x06e10001 + i for i, name in enumerate(order)}
        type_ids = {name: f"0x{0x02e10001 + i:08x}" for i, name in enumerate(order)}
        require(len(rows(game_tables, "MethodDef")) < 0xe10001
                and len(rows(game_tables, "TypeDef")) < 0xe10001, "engine relocation conflicts with game metadata")
        previous = local_owner
        for i, name in enumerate(order):
            require(type_name(engine_type) == name, "unexpected engine constructor hierarchy")
            owner = type_ids[name]
            owners[owner], prefixes[previous] = name, owner
            previous = owner
            unrelocated = ctor(engine_type)
            body = CilMethodBody(_DnfileMethodBodyReader(engine, unrelocated))
            expected = ["ret"] if name == "System.Object" else ["ldarg.0", "call", "ret"]
            require(not body.exception_handlers and [x.opcode.name for x in body.instructions] == expected,
                    "engine base constructor body differs from the required simple chain")
            insns = [original_instruction(engine, x) for x in body.instructions]
            native_methods[method_ids[name]] = {"name": ".ctor", "type": name,
                "signature_hex": "200001", "body_status": "decoded", "exception_handlers": [],
                "local_signature_hex": "", "declaring_type_token": owner, "instructions": insns}
            if name == "System.Object":
                break
            call = body.instructions[1].operand
            next_base = engine_type.Extends
            if name != "UnityEngine.Object":
                require(table_name(next_base) == "TypeDef" and next_base.row in engine_types
                        and call.table == 0x06 and 1 <= call.rid <= len(engine_methods)
                        and engine_methods[call.rid - 1] is ctor(next_base.row),
                        "Unity base constructor does not call the declared parent")
                engine_type = next_base.row
            else:
                refs = rows(engine_tables, "MemberRef")
                require(call.table == 0x0a and 1 <= call.rid <= len(refs) and table_name(next_base) == "TypeRef",
                        "UnityEngine.Object does not call the CLR base")
                member = refs[call.rid - 1]
                require(table_name(member.Class) == "TypeRef" and member.Class.row is next_base.row
                        and str(member.Name) == ".ctor" and blob(member.Signature) == b"\x20\x00\x01",
                        "CLR Object constructor identity changed")
                scope = next_base.row.ResolutionScope
                require(table_name(scope) == "AssemblyRef" and str(scope.row.Name) == "mscorlib",
                        "unexpected CLR base scope")
                engine = self.load(self.directory / "mscorlib.dll")
                core = engine.net.mdtables
                require(identity(one(rows(core, "Assembly"), "missing CLR assembly identity")) == identity(scope.row),
                        "CLR assembly identity mismatch")
                engine_type = one((row for row in rows(core, "TypeDef")
                                   if type_name(row) == "System.Object"), "missing CLR Object type")
            next_name = order[i + 1]
            insns[1]["operand"] = self.engine_call_operand(method_ids[next_name], next_name)

        # Repoint the verified external call to the relocated original body.
        local_base[1]["operand"] = self.engine_call_operand(method_ids[order[0]], order[0])
        return local_base

    @staticmethod
    def engine_call_operand(method, owner):
        return {"kind": "metadata_token", "table": "MethodDef",
                "rid": method & 0xffffff, "symbol": owner + "::.ctor"}

    def bind_local_base_chain(self, tables, motor, base_instructions, fixture_bytes, with_engine=False):
        """Bind original local constructor bodies, stopping before the external engine."""
        types = rows(tables, "TypeDef")
        methods = rows(tables, "MethodDef")
        fields = rows(tables, "Field")
        owner = motor
        owners, native_methods, prefixes, closed_lists, layout = {}, {}, {}, {}, {}
        current_token = self.receiver[0]
        native_list_tag = "0x02f00007"
        require(len(types) < int(native_list_tag, 16) - 0x02000000, "list tag overlaps game metadata")

        def noarg_ctor(row):
            return one((e.row for e in row.MethodList if str(e.row.Name) == ".ctor"
                        and blob(e.row.Signature) == b"\x20\x00\x01"), "missing base constructor")

        for name in ("AbstractLevelPlayerComponent", "AbstractPlayerComponent",
                     "AbstractCollidableObject", "AbstractPausableComponent", "AbstractMonoBehaviour"):
            parent = owner.Extends
            rid = parent.row_index
            require(table_name(parent) == "TypeDef" and 1 <= rid <= len(types), "unexpected local base class")
            base_type = types[rid - 1]
            require(type_name(base_type) == name, "original motor base hierarchy changed")
            parent_token = f"0x{0x02000000 | rid:08x}"
            ctor = noarg_ctor(base_type)
            method_rid = one((n for n, r in enumerate(methods, 1) if r is ctor), "unindexed base ctor")
            method_token = 0x06000000 | method_rid
            base_call = base_instructions[-2]
            require(base_call.opcode.name == "call" and base_call.operand.value == method_token,
                    "local constructor does not call its audited direct base")
            owners[parent_token] = name
            prefixes[current_token] = parent_token
            body = CilMethodBody(_DnfileMethodBodyReader(self.game, ctor))
            base_instructions = body.instructions
            require(not body.exception_handlers, "base ctor exception handlers not supported")
            expected = (["ldarg.0", "newobj", "stfld", "ldarg.0", "call", "ret"]
                        if name == "AbstractCollidableObject" else ["ldarg.0", "call", "ret"])
            require([i.opcode.name for i in base_instructions] == expected, "base constructor body changed")
            field_owners, field_types = {}, {}
            if name == "AbstractCollidableObject":
                field_id = base_instructions[2].operand.value
                field_rid = field_id & 0xffffff
                field = one((e.row for e in base_type.FieldList if str(e.row.Name) == "collisionChildren"),
                            "missing original collisionChildren field")
                require(field_id >> 24 == 4 and 1 <= field_rid <= len(fields) and fields[field_rid - 1] is field
                        and not field.Flags.fdStatic, "base constructor stores an unexpected field")
                sig = blob(field.Signature)
                require(sig[:2] == b"\x06\x15", "collisionChildren not an audited List field")
                spec = sig[1:].hex()
                element = list_element(spec)
                element_rid = int(element, 16) & 0xffffff
                require(element.startswith("0x02") and 1 <= element_rid <= len(types),
                        "collisionChildren has no game-local element TypeDef")
                child = types[element_rid - 1]
                require(type_name(child) == "CollisionChild" and table_name(child.Extends) == "TypeDef"
                        and child.Extends.row is base_type, "collisionChildren list has unexpected element")
                owners[element] = "CollisionChild"
                prefixes[element] = parent_token
                closed_lists[spec] = {"tag": native_list_tag, "capacity": 4}
                ctor_operand = _resolve_il_operand(self.game, base_instructions[1].operand)
                require(closed_list_ctor(ctor_operand, closed_lists) is not None,
                        "collisionChildren list constructor is not the scoped CLR List")
                field_owners[field_rid], field_types[field_rid] = name, parent_token
                layout[f"0x{field_id:08x}"] = {"owner": name, "owner_token": parent_token,
                    "symbol": name + "::collisionChildren", "signature_hex": sig.hex(),
                    "offset": fixture_bytes - 4, "object_size": fixture_bytes + 4}
            if name == "AbstractMonoBehaviour":
                # Cut the verification run before the actual engine call. Check
                # the exact edge rather than providing a fake Unity constructor.
                external = _resolve_il_operand(self.game, base_instructions[1].operand)
                require(external.get("table") == "MemberRef"
                        and external.get("symbol") == "UnityEngine.MonoBehaviour::.ctor"
                        and external.get("scope_assembly") == "UnityEngine.CoreModule"
                        and external.get("signature_hex") == "200001", "Unity base constructor edge changed")
                if with_engine:
                    insns = self.link_engine_base_chain(
                        base_instructions[1].operand, tables, native_methods, owners, prefixes,
                        parent_token, [original_instruction(self.game, i) for i in base_instructions])
                else:
                    insns = [original_instruction(self.game, base_instructions[-1])]
            else:
                next_base = base_type.Extends
                require(table_name(next_base) == "TypeDef", "unexpected base constructor scope")
                next_name = type_name(next_base.row)
                next_rid = base_instructions[-2].operand.rid
                insns = [dict(original_instruction(self.game, i, field_owners=field_owners,
                                                   field_types=field_types))
                         for i in base_instructions]
                insns[-2]["operand"] = _resolve_il_operand(
                    self.game, base_instructions[-2].operand, method_owners={next_rid: next_name})
            native_methods[method_token] = {"name": ".ctor", "type": name,
                "signature_hex": "200001", "body_status": "decoded", "exception_handlers": [],
                "local_signature_hex": "", "declaring_type_token": parent_token, "instructions": insns}
            current_token, owner = parent_token, base_type
        return native_methods, owners, prefixes, layout, closed_lists, native_list_tag

    def prove(self, with_base=False, with_engine=False):
        tables = self.game.net.mdtables
        motor = one((t for t in rows(tables, "TypeDef") if type_name(t) == "LevelPlayerMotor"),
                    "no unique LevelPlayerMotor")
        ctor = one((e.row for e in motor.MethodList if str(e.row.Name) == ".ctor"
                    and blob(e.row.Signature) == b"\x20\x00\x01"), "no unique original motor constructor")
        body = CilMethodBody(_DnfileMethodBodyReader(self.game, ctor))
        instructions = body.instructions
        index = one((n for n, i in enumerate(instructions) if i.opcode.name == "newarr"),
                    "motor constructor did not have a unique allocation")
        require(index == 2 and index + 1 < len(instructions) and not body.exception_handlers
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
        require(alignment == 4 and len(gc_slots) == 1, "named collision buffer needs one aligned reference slot")
        require(len(rows(tables, "TypeDef")) < 0xd00001, "reserved array tag overlaps a real TypeDef")
        self.binding = (f"0x{token:08x}", {
            "name": type_name(ref), "tag": "0x02d00001",
            "stride": width, "reference_offset": gc_slots[0],
        })
        owner_token = f"0x{0x02000000 | one((i for i, r in enumerate(rows(tables, 'TypeDef'), 1) if r is motor), 'unindexed motor'):08x}"
        ctor_token = 0x06000000 | one(
            (i for i, r in enumerate(rows(tables, "MethodDef"), 1) if r is ctor), "unindexed constructor")
        stop, scalars = motor_scalar_stores(instructions, motor, fields)
        owner_by_rid = {rid: "LevelPlayerMotor" for rid in [field_rid, *scalars]}
        type_by_rid = dict.fromkeys(owner_by_rid, owner_token)
        # A synthetic ret ends the smoke test before the original base call.
        # Receiver offsets are test-only, not the production motor layout.
        self.prefix = (ctor_token, {"name": ".ctor", "type": "LevelPlayerMotor",
            "signature_hex": blob(ctor.Signature).hex(), "body_status": "decoded",
            "exception_handlers": [], "local_signature_hex": "",
            "declaring_type_token": owner_token, "instructions": [
                original_instruction(self.game, i, field_owners=owner_by_rid, field_types=type_by_rid)
                for i in instructions[:stop]
            ] + [{"offset": instructions[stop].offset, "opcode": "ret", "operand": None}]})
        layout = {}
        self.expected_scalars = b"".join(bits for _, _, bits in scalars.values())
        for slot, (rid, name, field_sig) in enumerate([
            (field_rid, "hitBuffer", signature.hex()),
            *((rid, name, field_sig) for rid, (name, field_sig, _) in scalars.items()),
        ], start=1):
            layout[f"0x{0x04000000 | rid:08x}"] = {
                "owner": "LevelPlayerMotor", "owner_token": owner_token,
                "symbol": f"LevelPlayerMotor::{name}", "signature_hex": field_sig,
                "offset": slot * 4, "object_size": 12 + len(self.expected_scalars),
            }
        self.receiver = owner_token, layout
        self.engine_base = with_engine
        if with_base or with_engine:
            self.base = self.bind_local_base_chain(tables, motor, instructions,
                                                   12 + len(self.expected_scalars), with_engine=with_engine)
            first_rid = instructions[-2].operand.rid
            self.prefix[1]["instructions"][-1:] = [
                original_instruction(self.game, instructions[-3]),
                {**original_instruction(self.game, instructions[-2]), "operand": _resolve_il_operand(
                    self.game, instructions[-2].operand, method_owners={first_rid: "AbstractLevelPlayerComponent"})},
                original_instruction(self.game, instructions[-1]),
            ]
            for field in self.receiver[1].values():
                field["object_size"] += 4
        return assembly, width, alignment, gc_slots, offsets



    def prove_bounds_slots(self):
        """Prove the exact original Dictionary<Bounds.Side,BoxCollider2D> call sites."""
        tables = self.game.net.mdtables
        types = rows(tables, "TypeDef")
        refs = rows(tables, "TypeRef")
        bounds = one((t for t in types if type_name(t) == "Bounds"), "missing original Bounds type")
        level = one((t for t in types if type_name(t) == "Level"), "missing original Level type")
        field = one((e.row for e in bounds.FieldList if str(e.row.Name) == "colliders"
                     and not e.row.Flags.fdStatic), "missing original Bounds.colliders")
        sig = blob(field.Signature)
        require(sig.startswith(b"\x06\x15\x12"), "original Bounds.colliders is not generic class storage")
        dictionary, pos = compressed_uint(sig, 3)
        require(dictionary & 3 == 1 and 0 < dictionary >> 2 <= len(refs),
                "original dictionary definition is not an AssemblyRef TypeRef")
        reference = refs[(dictionary >> 2) - 1]
        scope = reference.ResolutionScope
        require(table_name(scope) == "AssemblyRef" and str(scope.row.Name) == "mscorlib"
                and type_name(reference) == "System.Collections.Generic.Dictionary`2",
                "original Bounds.colliders is not the scoped mscorlib Dictionary")
        core = self.load(self.directory / "mscorlib.dll").net.mdtables
        require(identity(one(rows(core, "Assembly"), "missing CLR assembly identity")) == identity(scope.row),
                "CLR assembly identity mismatch")
        one((row for row in rows(core, "TypeDef") if type_name(row) == type_name(reference)),
            "missing original mscorlib Dictionary type")
        require(sig[pos:pos+2] == b"\x02\x11", "original Bounds dictionary lacks exact enum key")
        side, pos = compressed_uint(sig, pos + 2)
        require(side & 3 == 0 and 0 < side >> 2 <= len(types), "invalid original Bounds.Side type")
        side_type = types[(side >> 2) - 1]
        require(str(side_type.TypeName) == "Side" and
                any(e.NestedClass.row is side_type and e.EnclosingClass.row is bounds
                    for e in rows(tables, "NestedClass")), "Bounds.Side does not belong to original Bounds")
        require(sig[pos:pos+1] == b"\x12", "original Bounds dictionary lacks collider reference")
        box, pos = compressed_uint(sig, pos + 1)
        require(box & 3 == 1 and 0 < box >> 2 <= len(refs) and pos == len(sig), "invalid original BoxCollider type")
        _, box_type, scope = self.resolve_ref(tables, refs[(box >> 2) - 1])
        require(scope == "UnityEngine.Physics2DModule" and type_name(box_type) == "UnityEngine.BoxCollider2D",
                "original Bounds dictionary has a different value type")

        members = rows(tables, "MemberRef")
        def dictionary_calls(owner, name):
            method = one((m.row for m in owner.MethodList if str(m.row.Name) == name),
                         "cannot uniquely identify original " + name)
            body = CilMethodBody(_DnfileMethodBodyReader(self.game, method))
            result = set()
            for ins in body.instructions:
                if ins.opcode.name not in ("call", "callvirt", "newobj"):
                    continue
                value = getattr(ins.operand, "value", 0)
                rid = value & 0xffffff
                if value >> 24 != 0x0a or not 1 <= rid <= len(members):
                    continue
                member = members[rid - 1]
                if table_name(member.Class) == "TypeSpec" and blob(member.Class.row.Signature) == sig[1:]:
                    result.add((str(member.Name), blob(member.Signature)))
            return result
        constructors = [(entry.row, str(entry.row.Name)) for entry in bounds.MethodList
                        if str(entry.row.Name) == ".ctor"]
        require(len(constructors) == 2, "original Bounds constructor set changed")
        require(dictionary_calls(bounds, "SetColliderPositions") == {
            ("ContainsKey", bytes.fromhex("2001021300")),
            ("get_Item", bytes.fromhex("200113011300"))}, "original Bounds dictionary read calls changed")
        require(dictionary_calls(level, "SetupCollider") == {("Add", bytes.fromhex("20020113001301"))},
                "original side insertion is not the exact Bounds dictionary Add")
        return True

    def prove_hit_access(self):
        """Independently prove exact original point/collider field getters."""
        require(hasattr(self, "binding"), "prove original collision allocation before its accessors")
        hit_token, _ = self.binding
        tables = self.game.net.mdtables
        refs = rows(tables, "TypeRef")
        rid = int(hit_token, 16) & 0xffffff
        require(1 <= rid <= len(refs), "hit access needs original assembly TypeRef")
        engine_tables, hit, scope = self.resolve_ref(tables, refs[rid - 1])
        require(scope == "UnityEngine.Physics2DModule" and type_name(hit) == "UnityEngine.RaycastHit2D",
                "hit access must resolve the original Physics2DModule value type")
        engine = self.load(self.directory / (scope + ".dll"))
        width, alignment, slots, offsets = self.value_layout(engine_tables, hit)
        require((width, alignment, slots) == (36, 4, (32,)), "unexpected original hit copy layout")
        instance = [entry.row for entry in hit.FieldList if not entry.row.Flags.fdStatic]
        result = {"hit": hit_token}
        for key, name, expected_name, expected_slot, marker in (
                ("point", "m_Point", "UnityEngine.Vector2", (8, 8), 0x11),
                ("collider", "m_Collider", "UnityEngine.Collider2D", (32, 4), 0x12)):
            n, field = one(((i, f) for i, f in enumerate(instance) if str(f.Name) == name),
                           "missing original hit field " + name)
            sig = blob(field.Signature)
            require(offsets[n] == expected_slot and sig[:2] == bytes((6, marker)),
                    "unexpected offset/representation for original hit field " + name)
            coded, end = compressed_uint(sig, 2)
            require(coded & 3 in (0, 1) and end == len(sig), "invalid original hit field type")
            definitions = rows(engine_tables, "TypeRef" if coded & 3 else "TypeDef")
            target_rid = coded >> 2
            require(1 <= target_rid <= len(definitions), "missing original hit field type")
            field_type = definitions[target_rid - 1]
            if coded & 3:
                _, field_type, _ = self.resolve_ref(engine_tables, field_type)
            require(type_name(field_type) == expected_name, "original hit field type identity changed")
            candidates = [(i, ref) for i, ref in enumerate(refs, 1) if type_name(ref) == expected_name]
            ref_rid, ref = one(candidates, "missing exact game TypeRef for hit accessor")
            _, game_target, _ = self.resolve_ref(tables, ref)
            require(game_target is field_type, "game TypeRef disagrees with the original hit field definition")
            getter = one((e.row for e in hit.MethodList if str(e.row.Name) == "get_" + key
                          and blob(e.row.Signature) == b"\x20\x00" + sig[1:]),
                         "missing exact hit getter " + key)
            body = CilMethodBody(_DnfileMethodBodyReader(engine, getter))
            code = body.instructions
            ops = [ins.opcode.name for ins in code]
            debug = ops == ["nop", "ldarg.0", "ldfld", "stloc.0", "br", "ldloc.0", "ret"]
            release = ops == ["ldarg.0", "ldfld", "ret"]
            require(not getter.Flags.mdStatic and not body.exception_handlers and (debug or release),
                    "hit getter is not the original pure field load")
            access = code[2 if debug else 1].operand.value
            fields = rows(engine_tables, "Field")
            field_rid = access & 0xffffff
            require(access >> 24 == 4 and 1 <= field_rid <= len(fields) and fields[field_rid - 1] is field
                    and (not debug or code[4].operand == code[5].offset),
                    "hit getter loads an unexpected field or changes its return path")
            result[key] = f"0x{0x01000000 | ref_rid:08x}"
            result[key + "_offset"] = expected_slot[0]
        return result


def run_arm11(metadata, compiler):
    from elftools.elf.elffile import ELFFile
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
    from unicorn.arm_const import (UC_ARM_REG_FPEXC, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                                   UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3,
                                   UC_ARM_REG_SP, UC_CPU_ARM_11MPCORE)

    element, binding = metadata.binding
    root, record = metadata.prefix
    receiver, fields = metadata.receiver
    states, owners, prefixes, base_fields, closed_lists, list_tag = getattr(
        metadata, "base", ({}, {}, {}, {}, {}, None))
    source = emit_c({root: record} | states, [root], fields=fields | base_fields,
                    ref_types={receiver: "LevelPlayerMotor"} | owners, base_prefixes=prefixes,
                    closed_lists=closed_lists, arena_ref_writes=True,
                    proven_collision_arrays={element: binding})
    arena_source = pathlib.Path(__file__).with_name("native") / "cuphead_object_arena.c"
    with tempfile.TemporaryDirectory(prefix="cuphead-collision-arm11-") as directory:
        directory = pathlib.Path(directory)
        obj, elf, script = (directory / n for n in ("prefix.o", "smoke.elf", "arm.ld"))
        compile_object(source, obj, compiler)
        script.write_text("ENTRY(cup_rt_bind_arena)\nSECTIONS { . = 0x10000; .text : { KEEP(*(.text*)) } }\n",
                          encoding="ascii")
        subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                        "-nostdlib", "-ffreestanding", "-O2", "-fno-sanitize=all", "-T", str(script),
                        str(obj), str(arena_source), str(arena_source.with_name("cuphead_ref_list.c")),
                        str(arena_source.with_name("cuphead_unity_objects.c")), "-o", str(elf)], check=True)
        cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        cpu.ctl_set_cpu_model(UC_CPU_ARM_11MPCORE)
        cpu.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
        with elf.open("rb") as stream:
            image = ELFFile(stream)
            require(image.header.e_machine == "EM_ARM" and image.little_endian, "expected ARM11 ELF")
            segments = list(image.iter_segments(type="PT_LOAD"))
            low = min(s["p_vaddr"] for s in segments) & ~4095
            high = (max(s["p_vaddr"] + s["p_memsz"] for s in segments) + 4095) & ~4095
            cpu.mem_map(low, high - low)
            for seg in segments:
                if seg.data():
                    cpu.mem_write(seg["p_vaddr"], seg.data())
            symbols = {s.name: s["st_value"] for s in image.get_section_by_name(".symtab").iter_symbols()}
        arena, stop = 0x400000, 0x401000
        cpu.mem_map(arena, 0x2000)

        def invoke(symbol, a0=0, a1=0, a2=0, a3=0):
            for reg, value in ((UC_ARM_REG_R0, a0), (UC_ARM_REG_R1, a1), (UC_ARM_REG_R2, a2),
                               (UC_ARM_REG_R3, a3), (UC_ARM_REG_SP, 0x402000), (UC_ARM_REG_LR, stop)):
                cpu.reg_write(reg, value)
            cpu.emu_start(symbols[symbol], stop, count=25000)
            require(cpu.reg_read(UC_ARM_REG_PC) == stop, "ARM11 proof exceeded instruction budget")
            return cpu.reg_read(UC_ARM_REG_R0)

        cpu.mem_write(arena, b"X" * 2048)
        require(invoke("cup_rt_bind_arena", arena, 2048) == 1, "cannot initialize arena")
        expected_scalars = getattr(metadata, "expected_scalars", b"")
        reference_bytes = 4 if list_tag else 0
        payload_bytes = 12 + len(expected_scalars) + reference_bytes
        obj = invoke("cup_rt_new", int(receiver, 16), payload_bytes)
        require(obj != 0, "cannot allocate test receiver")
        with_engine = getattr(metadata, "engine_base", False)
        if with_engine:
            # The scene creates/registers the native wrappers. The managed
            # constructor must not replace object identity or Transform owner.
            game_object = invoke("cup_rt_new", 0x02fffffc, 4)
            transform = invoke("cup_rt_new", 0x02fffffe, 4)
            require(game_object and transform
                    and invoke("cup_u_register", game_object, game_object) == 1
                    and invoke("cup_u_register", transform, game_object) == 1
                    and invoke("cup_u_register", obj, game_object) == 1, "failed to register scene fixture")
        cpu.mem_write(obj, b"LEAD" + bytes(4) + b"X" * len(expected_scalars) + bytes(reference_bytes) + b"TAIL")
        invoke(f"cup_aot_{root:08x}", obj)
        if with_engine:
            require(invoke("cup_u_get_transform", obj, 0x02fffffe) == transform,
                    "engine constructor chain changed the scene Transform association")
        payload = bytes(cpu.mem_read(obj, payload_bytes))
        array = struct.unpack("<I", payload[4:8])[0]
        tag, stride, offset = int(binding["tag"], 16), binding["stride"], binding["reference_offset"]
        require(payload[:4] == b"LEAD" and payload[-4:] == b"TAIL" and array,
                "original store did not preserve adjacent receiver slots")
        require(payload[8:8 + len(expected_scalars)] == expected_scalars,
                "recompiled motor scalar fields differ from original CLR literals")
        if list_tag:
            child_list = struct.unpack("<I", payload[-8:-4])[0]
            require(child_list and invoke("cup_rt_typeof", child_list) == int(list_tag, 16)
                    and invoke("cup_ref_list_count", child_list) == 0,
                    "base chain did not initialize the native empty collisionChildren list")
        require(invoke("cup_rt_typeof", array) == tag, "native array type mismatch")
        first = invoke("cup_rt_array_element", array, tag, 0)
        require(first and bytes(cpu.mem_read(first, 25 * stride)) == bytes(25 * stride),
                "original array payload was not zeroed")
        require(invoke("cup_rt_array_reference_slot", array, tag, 0) == first + offset
                and invoke("cup_rt_array_reference_slot", array, tag, 24) == first + 24 * stride + offset
                and invoke("cup_rt_array_reference_slot", array, tag, 25) == 0
                and invoke("cup_rt_array_reference_slot", array, tag + 1, 0) == 0,
                "array reference slots do not match the verified layout")
        require(invoke("cup_rt_new_mapped_array", tag, 25, stride, stride) == 0,
                "invalid reference offset was accepted")


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("dll", type=pathlib.Path, help="Original Assembly-CSharp.dll beside Unity modules")
    cli.add_argument("--execute-arm11-prefix", action="store_true")
    cli.add_argument("--local-base-chain", action="store_true", help="execute game-local base constructors only")
    cli.add_argument("--engine-base-chain", action="store_true", help="also execute verified original Unity and CLR constructor bodies")
    cli.add_argument("--cc", default=os.environ.get("ARM11_CC", "arm-none-eabi-gcc"))
    args = cli.parse_args(argv)
    metadata = None
    hit_access = None
    bounds_slots = False
    try:
        metadata = Metadata(args.dll)
        scope, width, align_bytes, slots, fields = metadata.prove(with_base=args.local_base_chain, with_engine=args.engine_base_chain)
        if args.engine_base_chain:
            hit_access = metadata.prove_hit_access()
            bounds_slots = metadata.prove_bounds_slots()
    except (ValueError, OSError, AttributeError, TypeError) as exc:
        cli.exit(1, f"ARM32 collision layout wasn't verified: {exc}\n")
    finally:
        if metadata is not None:
            metadata.close()
    print(f"PASS: original collision array element {scope}.RaycastHit2D "
          f"stride={width} alignment={align_bytes} reference_offsets={list(slots)} "
          f"field_widths={list(fields)} (metadata only)")
    if hit_access is not None:
        print("PASS: direct original RaycastHit2D point and collider getter bodies and offsets")
    if bounds_slots:
        print("PASS: original Bounds.Side and BoxCollider2D dictionary scope and call sites")
    if args.execute_arm11_prefix:
        run_arm11(metadata, shlex.split(args.cc))
        print("PASS: original motor allocation prefix zeroes and stores 25 RaycastHit2D elements on ARM11")
        print("PASS: original wall, ceiling and ground masks plus input-buffer timer match CLR literals on ARM11")
        if args.engine_base_chain:
            print("PASS: original LevelPlayerMotor constructor including verified Unity and CLR base bodies on ARM11")
            print("Scope: registered scene fixture and verified constructor state; no OnAwake, physics, or gameplay.")
        elif args.local_base_chain:
            print("PASS: original local base constructors initialized List<CollisionChild> on ARM11")
            print("Scope: stops before UnityEngine.MonoBehaviour construction; no physics or gameplay.")
        else:
            print("Scope: local field initialization only; the base constructor and physics are not executed.")


if __name__ == "__main__":
    main()
