"""Authenticate the original PlayerInput.Start camera-reference producer.

Metadata proof only: never execute a camera query, infer a camera from the
prefab, or assume a rotating level's runtime state.
"""
import argparse
import json
import os
from pathlib import Path

try:
    from . import cuphead_arm11_aot as aot
    from .cuphead_collision_layout import Metadata, blob, rows, table_name, type_name
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from .cuphead_player_find_binding import checked_method, get
except ImportError:
    import cuphead_arm11_aot as aot
    from cuphead_collision_layout import Metadata, blob, rows, table_name, type_name
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from cuphead_player_find_binding import checked_method, get

GAME = "Assembly-CSharp.dll"
CORE = "UnityEngine.CoreModule"
PLAYER, LEVEL = 0x02000ac9, 0x02000491
START, CURRENT, ROTATES = 0x06004248, 0x06001269, 0x060012a8
CAN_ROTATE, CAMERA = 0x040048ba, 0x040048bb
START_OPS = (
    "call", "ldnull", "call", "brfalse", "call", "callvirt", "brfalse",
    "ldarg.0", "ldc.i4.1", "stfld", "ldarg.0", "call", "callvirt", "stfld", "ret",
)
# Index, full game-side token, decoded canonical symbol.
START_MEMBERS = (
    (0, CURRENT, "Level::get_Current"),
    (2, 0x0a000167, "UnityEngine.Object::op_Inequality"),
    (4, CURRENT, "Level::get_Current"),
    (5, ROTATES, "Level::get_CameraRotates"),
    (9, CAN_ROTATE, "PlayerInput::canRotateInput"),
    (11, 0x0a0003e3, "UnityEngine.Camera::get_main"),
    (12, 0x0a00017f, "UnityEngine.Component::get_transform"),
    (13, CAMERA, "PlayerInput::cameraTransform"),
)
# game-side identity followed by exact linked CoreModule definition.
ENGINE = (
    (0x0a000167, "UnityEngine.Object", "op_Inequality", "000202128205128205",
     0x020000c3, 0x06000fb1, "00020212830c12830c", True, False),
    (0x0a0003e3, "UnityEngine.Camera", "get_main", "00001235",
     0x02000023, 0x0600031d, "000012808c", True, True),
    (0x0a00017f, "UnityEngine.Component", "get_transform", "2000120d",
     0x02000028, 0x0600035f, "20001283a4", False, True),
)
TABLE = {4: "Field", 6: "MethodDef", 10: "MemberRef"}


class CameraProofError(ValueError):
    pass


def need(ok, label):
    if not ok:
        raise CameraProofError(label)


def check_start_shape(record):
    need((record.get("assembly"), record.get("declaring_type_token"), record.get("type"),
          record.get("name"), record.get("signature_hex"), record.get("is_static"))
         == (GAME, "0x02000ac9", "PlayerInput", "Start", "200001", False),
         "camera_start_identity_mismatch")
    ops = record.get("instructions") or []
    need(tuple(i.get("opcode") for i in ops) == START_OPS
         and ops[3].get("operand") == ops[6].get("operand") == ops[-1].get("offset"),
         "camera_start_guard_changed")
    for index, token, symbol in START_MEMBERS:
        arg = ops[index].get("operand")
        need(isinstance(arg, dict)
             and (arg.get("table"), arg.get("rid"), arg.get("symbol"))
             == (TABLE[token >> 24], token & 0xffffff, symbol),
             "camera_start_member_changed")
    for index, signature in ((2, ENGINE[0][3]), (11, ENGINE[1][3]), (12, ENGINE[2][3])):
        arg = ops[index]["operand"]
        need(arg.get("signature_hex") == signature and arg.get("scope_assembly") == CORE,
             "camera_start_managed_scope_changed")
    return ops


def field(tables, owner, token, name, sig, static):
    cls = get(rows(tables, "TypeDef"), owner)
    f = get(rows(tables, "Field"), token)
    need(any(e.row is f for e in cls.FieldList) and str(f.Name) == name
         and blob(f.Signature).hex() == sig and bool(f.Flags.fdStatic) == static,
         "camera_field_metadata_changed")


def body_matches(pe, method, canonical, opcodes, tokens):
    raw = CilMethodBody(_DnfileMethodBodyReader(pe, method))
    need(not raw.exception_handlers and raw.local_var_sig_tok is None
         and canonical.get("exception_handlers") == []
         and canonical.get("local_signature_hex") == ""
         and canonical.get("rva") == int(method.Rva)
         and canonical.get("body_status") == "decoded", "camera_method_header_changed")
    ins = canonical.get("instructions") or []
    need(len(raw.instructions) == len(ins) == len(opcodes)
         and tuple(i.opcode.name for i in raw.instructions) == opcodes,
         "camera_method_cil_shape_changed")
    for i, a in zip(raw.instructions, ins):
        need((i.opcode.name, int(i.offset), i.get_bytes().hex())
             == (a.get("opcode"), a.get("offset"), a.get("bytes"))
             and (type(i.operand) is not int or i.operand == a.get("operand")),
             "camera_method_audit_disagrees")
    for index, token in tokens:
        need(getattr(raw.instructions[index].operand, "value", None) == token,
             "camera_method_raw_operand_changed")


def prove_start_camera(game_path, audit_path):
    game_path = Path(game_path)
    methods = aot.read_methods(Path(audit_path), GAME)
    check_start_shape(methods[START])
    md = Metadata(game_path)
    try:
        tables = md.game.net.mdtables
        dll = rows(tables, "Assembly")
        need(len(dll) == 1 and str(dll[0].Name) == "Assembly-CSharp", "camera_game_scope_changed")
        start = checked_method(tables, PLAYER, START, "PlayerInput", "Start", "200001", False)
        current = checked_method(tables, LEVEL, CURRENT, "Level", "get_Current", "0000129244", True)
        rotates = checked_method(tables, LEVEL, ROTATES, "Level", "get_CameraRotates", "200002", False)
        need(not start.Flags.mdVirtual and not rotates.Flags.mdVirtual, "camera_dispatch_changed")
        field(tables, PLAYER, CAN_ROTATE, "canRotateInput", "0602", False)
        field(tables, PLAYER, CAMERA, "cameraTransform", "06120d", False)
        field(tables, LEVEL, 0x04001bda, "<Current>k__BackingField", "06129244", True)
        field(tables, LEVEL, 0x04001c13, "<CameraRotates>k__BackingField", "0602", False)
        body_matches(md.game, start, methods[START], START_OPS,
                     tuple((i, t) for i, t, _ in START_MEMBERS))
        body_matches(md.game, current, methods[CURRENT], ("ldsfld", "ret"), ((0, 0x04001bda),))
        body_matches(md.game, rotates, methods[ROTATES], ("ldarg.0", "ldfld", "ret"), ((1, 0x04001c13),))
        for member, type_, name, sig, owner, target, linked, static, internal in ENGINE:
            r = get(rows(tables, "MemberRef"), member)
            need(table_name(r.Class) == "TypeRef" and type_name(r.Class.row) == type_
                 and str(r.Name) == name and blob(r.Signature).hex() == sig,
                 "camera_engine_member_changed")
            engine, klass, module = md.resolve_ref(tables, r.Class.row)
            need(module == CORE and klass is get(rows(engine, "TypeDef"), owner),
                 "camera_engine_type_changed")
            native = checked_method(engine, owner, target, type_, name, linked, static)
            need(bool(native.ImplFlags.miInternalCall) == internal
                 and ((int(native.Rva) == 0) == internal), "camera_engine_implementation_changed")
        # Resolve the same Transform class referenced by the verified field and
        # by the game-side callvirt signature rather than relying on its name.
        transform = get(rows(tables, "TypeRef"), 0x01000003)
        _, actual, module = md.resolve_ref(tables, transform)
        need(module == CORE and type_name(actual) == "UnityEngine.Transform",
             "camera_engine_transform_changed")
    finally:
        md.close()
    return {"status": "playerinput_original_camera_producer_verified",
            "requires_live_level_and_rotation": True,
            "authored_camera_claimed": False, "runtime_camera_executed": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original_game_assembly", type=Path)
    parser.add_argument("private_canonical_methods", type=Path)
    args = parser.parse_args(argv)
    try:
        for file in (args.original_game_assembly, args.private_canonical_methods):
            need(file.is_file() and not file.is_symlink(), "camera_missing_original_audit_inputs")
        from contextlib import redirect_stderr, redirect_stdout
        with open(os.devnull, "w") as discard, redirect_stdout(discard), redirect_stderr(discard):
            result = prove_start_camera(args.original_game_assembly, args.private_canonical_methods)
    except Exception:
        print('{"status":"playerinput_original_camera_producer_unverified"}')
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
