"""Compile untouched original HandleRaycasts to a disposable ARM object, never link or run it.

The receiver slots are a compile-only structural mapping, not an engine or game ABI.
Only metadata-derived identities and existing, independently audited intrinsics are bound.
"""
import argparse
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
import re
import shlex
import struct
import subprocess
import sys
import tempfile

try:
    from . import cuphead_arm11_aot as aot
    from .cuphead_collision_layout import Metadata, blob, rows, table_name, type_name
    from .cuphead_raycast_debug import WRAPPER, prove_debug_draw_line
    from .cuphead_platform_virtual_slot import prove_original_platform_addchild
    from .cuphead_ground_action_proof import prove_ground_action
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from .cuphead_transform_list_proof import LIST_SIGNATURE, TransformListProofError, prove_transform_list
    from .cuphead_transform_list_growth_probe import prove_growth_probe
except ImportError:
    import cuphead_arm11_aot as aot
    from cuphead_collision_layout import Metadata, blob, rows, table_name, type_name
    from cuphead_raycast_debug import WRAPPER, prove_debug_draw_line
    from cuphead_platform_virtual_slot import prove_original_platform_addchild
    from cuphead_ground_action_proof import prove_ground_action
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from cuphead_transform_list_proof import LIST_SIGNATURE, TransformListProofError, prove_transform_list
    from cuphead_transform_list_growth_probe import prove_growth_probe

GAME = "Assembly-CSharp.dll"
CORE = "UnityEngine.CoreModule.dll"
ROOT = 0x06003DAE


def dry_slots(index, tables):
    """Use exact original field identities, but allocate private compiler-only slots."""
    raw_classes = rows(tables, "TypeDef")
    raw_fields = rows(tables, "Field")
    classes = {c["metadata_token"]: c for c in index["classes"] if c["assembly"] == GAME
               and c.get("base_type") not in (None, "System.ValueType", "System.Enum")}
    prefixes = {}
    for token, row in classes.items():
        parent = row.get("base_type_token")
        if parent in classes:
            rid, parent_rid = (int(t,16) & 0xffffff for t in (token,parent))
            aot.require(0 < rid <= len(raw_classes) and 0 < parent_rid <= len(raw_classes),
                        "compile probe inheritance has an invalid TypeDef")
            base = raw_classes[rid-1].Extends
            aot.require(table_name(base) == "TypeDef" and base.row is raw_classes[parent_rid-1],
                        "compile probe inheritance disagrees with original metadata")
            prefixes[token] = parent
    refs = {t: c["full_name"] for t, c in classes.items()}
    aot.check_prefixes(prefixes, index, GAME, refs)

    def chain(token):
        while token in prefixes:
            token = prefixes[token]
            yield token

    fields = {}
    for token, entry in classes.items():
        # ARM11 value ABI bindings currently used by this probe need at most
        # 16 bytes per field; a 16-byte reserved slot never overlaps its neighbor.
        base_count = sum(len(classes[p].get("field_metadata", [])) for p in chain(token))
        rid = int(token, 16) & 0xffffff
        aot.require(0 < rid <= len(raw_classes), "compile probe has an invalid TypeDef")
        raw_owner = raw_classes[rid-1]
        aot.require(type_name(raw_owner) == entry["full_name"], "compile probe TypeDef identity mismatch")
        owners = {id(i.row) for i in raw_owner.FieldList}
        metadata = entry.get("field_metadata", [])
        for n, field in enumerate(metadata):
            if field.get("static") is not False:
                continue
            fid = field["metadata_token"]
            frid = int(fid, 16) & 0xffffff
            aot.require(0 < frid <= len(raw_fields), "compile probe has an invalid FieldDef")
            raw = raw_fields[frid-1]
            aot.require(id(raw) in owners and not raw.Flags.fdStatic
                        and str(raw.Name) == field["name"]
                        and blob(raw.Signature).hex() == field["signature_hex"],
                        "compile probe FieldDef identity mismatch")
            fields[fid] = dict(owner=entry["full_name"], owner_token=token,
                               symbol=entry["full_name"]+"::"+field["name"], signature_hex=field["signature_hex"],
                               offset=16*(base_count+n), object_size=16*(base_count+len(metadata)))
    return fields, refs, prefixes


# Allowlist static reason categories rather than printing compiler error strings,
# mutable operand annotations, source paths, or decoded original values.
SAFE_REJECTIONS = {
    "HandleRaycasts MethodSpec 0x88 requires exact fresh original raw metadata proof": "platform_call_identity",
    "OnGrounded MethodSpec 0x88 requires exact fresh original raw metadata proof": "grounded_platform_call_identity",
    "original platform lookup requires GameObject and LevelPlatform locals": "platform_local_or_receiver_binding",
    "original platform lookup requires exact GameObject receiver and LevelPlatform local": "platform_local_or_receiver_binding",
    "evaluation stack type mismatch": "evaluation_stack_type",
    "evaluation stack underflow": "evaluation_stack_underflow",
    "inconsistent stack type at merge": "control_flow_stack_merge",
    "opcode not implemented": "opcode_missing",
    "original AddChild requires raw virtual slot dispatch proof": "platform_virtual_slot",
    "original AddChild received wrong managed types": "platform_virtual_call_types",
    "invalid original player revive slot proof": "revive_slot_proof",
    "invalid original player revive field proof": "revive_field_proof",
    "invalid original death effect typed clone proof": "death_effect_clone_proof",
    "invalid original SetSprites renderer and material proof": "sprite_material_proof",
    "original player revive target has wrong by-value Vector3 ABI": "revive_vector_abi",
    # Integrated startup validates these cross-service receipts before any IL locator exists.
    "invalid original player scene query proof": "scene_query_proof",
    "invalid original deferred GameObject cleanup proof": "scene_cleanup_proof",
    "invalid original player array site bindings": "player_arrays",
    "invalid original PlayerManager character choice proof": "character_choice",
    "invalid original PlayerManager players dictionary proof": "controller_dictionary",
    "invalid original PlayerManager players dictionary field provenance": "controller_dictionary_fields",
    "invalid original PlayerId named formatting proof": "player_name_format",
    "invalid original controller Object.set_name proof": "player_name_binding",
    "invalid original plane player activation proof": "plane_visibility",
    "invalid original StartDead owner and activation proof": "startdead_activation",
    "invalid original PauseManager closed children receipt": "pause_collection",
    "invalid original PauseManager.state linked receipt": "pause_state",
    "invalid original ground center cached component proof": "ground_center_components",
    "invalid original ground center cached component site": "ground_center_component_site",
    "invalid original ground center cached component field layout": "ground_center_layout",
    "invalid original ground center offset/vector proof": "ground_center_vector",
    "invalid original ground LevelPlayerController.OnDeath proof": "ground_death_dispatch",
    "invalid original normal PlanePlayerController.OnDeath proof": "plane_death_dispatch",
    "invalid original ArcadePlayerController.OnDeath proof": "arcade_death_dispatch",
    "invalid original PlanePlayerController.StartDead proof": "plane_startdead",
    "invalid original StartDead position proof": "revive_start_position",
    "invalid original player revive position proof": "revive_position",
    "invalid original player death backing field proof": "death_event_layout",
    "invalid original controller PlayerId death-slot proof": "death_virtual_slot",
    "invalid original player factory LevelInit virtual slot": "levelinit_virtual_slot",
    "invalid original player factory spawn position proof": "player_spawn_position",
    "invalid original PlayerData puzzle layout": "save_puzzle_layout",
    "invalid original PlayerData puzzle array proof": "save_puzzle_array",
    "invalid original PlayerData puzzle native RNG proof": "save_puzzle_rng",
    "invalid original PlayerData save-slot static layout proof": "save_slot_statics",
    "invalid original private coin manager registration": "coin_registry",
    "invalid original private coin ctor/caller scope": "coin_call_scope",
    "invalid original private coin manager parent layout": "coin_parent_layout",
    "invalid original private coin manager parent field binding": "coin_parent_fields",
    "missing original private coin manager site": "coin_call_site",
    "invalid original private level manager registration": "levels_registry",
    "invalid original private level ctor/caller scope": "levels_call_scope",
    "missing or repeated original private level manager site": "levels_call_site",
    "invalid original PlayerData dialogue layout": "dialogue_layout",
    "invalid original PlayerData dialogue method receipt": "dialogue_method_proof",
    "invalid original Dialoguer.Initialize native receipt": "dialogue_init_proof",
    "invalid original camera LevelInit receipt": "camera_init_proof",
    "original camera Rect and inherited Transform ABI required": "camera_rect_abi",
    "original PlayerCameraController.LevelInit CIL fingerprint changed": "camera_init_body",
    "invalid original WeaponPrefabs enum-array proof": "weapon_enum_array",
    "invalid original WeaponPrefabs dictionary proof": "weapon_dictionary",
    "invalid original WeaponManager Curse weapon array proof": "weapon_curse_array",
    "unsupported managed signature": "managed_signature",
    "missing method body": "missing_body",

}


def safe_frontier(exc):
    text = str(exc)
    match = re.match(r"^(0x06[0-9a-f]{6}) [^:\n]+::[^:\n]+: IL_([0-9a-f]+) ([a-z0-9_.]+): ", text)
    if match:
        reason = SAFE_REJECTIONS.get(text[match.end():])
        loc = "unsupported managed instruction: method %s, IL_%s, opcode %s" % match.groups()
        return loc + ("; reason " + reason if reason else "")
    # Whole-method validation and preflight can fail before an IL offset
    # exists. Preserve its numeric MethodDef and only fixed reason codes;
    # method/field names and source-bearing operands stay private.
    whole = re.match(r"^(?:MethodDef |)(0x06[0-9a-f]{6})(?: [^:\n]+::[^:\n]+)?: ", text)
    if whole:
        tail = text[whole.end():]
        nested = re.match(r"^MethodDef (0x06[0-9a-f]{6}): ", tail)
        cause = tail[nested.end():] if nested else tail
        label = SAFE_REJECTIONS.get(cause)
        loc = "unsupported managed closure: method " + whole.group(1)
        if nested and nested.group(1) != whole.group(1):
            loc += ", dependency " + nested.group(1)
        return loc + ("; reason " + label if label else "")
    label = SAFE_REJECTIONS.get(text)
    return "unsupported managed closure or ABI (no instruction locator)" + ("; reason " + label if label else "")


def prove_grounded_probe_string(pe, record):
    """Bind only this original dry probe to the raw original #US string."""
    methods = rows(pe.net.mdtables, "MethodDef")
    owners = rows(pe.net.mdtables, "TypeDef")
    aot.require(len(methods) >= 0x3db0 and len(owners) >= 0xa1f,
                "grounded managed string needs original metadata")
    method, owner = methods[0x3db0-1], owners[0xa1f-1]
    aot.require(record.get("metadata_token")=="0x06003db0" and record.get("assembly")==GAME
                and record.get("declaring_type_token")=="0x02000a1f"
                and record.get("name")=="OnGrounded" and record.get("type")=="LevelPlayerMotor"
                and record.get("signature_hex")=="200001" and record.get("exception_handlers")==[]
                and type_name(owner)=="LevelPlayerMotor" and any(e.row is method for e in owner.MethodList)
                and str(method.Name)=="OnGrounded" and int(method.Rva)==record.get("rva")
                and blob(method.Signature).hex()=="200001",
                "grounded managed string caller differs from original")
    body = CilMethodBody(_DnfileMethodBodyReader(pe, method))
    raw = [ins for ins in body.instructions if ins.opcode.name=="ldstr"]
    decoded = [ins for ins in record.get("instructions", []) if ins.get("opcode")=="ldstr"]
    aot.require(not body.exception_handlers and len(raw)==len(decoded)==1,
                "grounded managed string site differs from original")
    original, entry = raw[0], decoded[0]
    token = getattr(original.operand, "value", None)
    encoded = original.get_bytes()
    aot.require(type(token) is int and token>>24==0x70 and token&0xffffff
                and len(encoded)==5 and encoded[0]==0x72
                and int.from_bytes(encoded[1:],"little")==token
                and original.offset==entry.get("offset")==0x21e6ab and encoded.hex()==entry.get("bytes"),
                "grounded managed string token differs from original")
    text = pe.net.user_strings.get(token&0xffffff)
    value = getattr(text, "value", None)
    operand = entry.get("operand")
    aot.require(value=="HangTime" and isinstance(operand,dict) and operand.get("kind")=="string"
                and operand.get("value")==value,
                "grounded managed string differs from exact original heap")
    return True


def probe(folder, dll, compiler):
    log = folder / "CUPHEAD-MANAGED-METHODS.jsonl"
    types = folder / "CUPHEAD-MANAGED-TYPE-INDEX.json"
    aot.require(log.is_file() and types.is_file(), "canonical managed audit required")
    index = json.loads(types.read_text(encoding="utf-8"))
    game, core, mono, physics = (aot.read_methods(log, name) for name in
                                  (GAME, CORE, "mscorlib.dll", "UnityEngine.Physics2DModule.dll"))
    platform = aot.prove_raycast_platform_getcomponent(dll, game[ROOT], game[0x06003db0])
    md = Metadata(dll)
    try:
        md.prove()
        managed_strings = prove_grounded_probe_string(md.game, game[0x06003db0])
        hit_access = md.prove_hit_access()
        fields, refs, prefixes = dry_slots(index, md.game.net.mdtables)
        element, array = md.binding
    finally:
        md.close()
    action=prove_ground_action(dll,game[0x06003db0])
    allowed = aot.EXTERNAL_SCOPES
    externals = {r["metadata_token"]:r["full_name"] for r in index["type_references"]
                 if r["assembly"] == GAME and r["full_name"] in allowed
                 and r.get("scope_assembly") == allowed[r["full_name"]]}
    aot.check_external_types(externals, index, GAME)
    if not any(r["assembly"]==GAME and r["metadata_token"]==action["reference"]
               and r["full_name"]=="System.Action" and r.get("scope_assembly")==action["scope"]
               for r in index["type_references"]):
        raise ValueError("parameterless Action reference not in canonical audit")
    externals[action["reference"]]="System.Action"
    refs.update({token: name for token, name in externals.items() if name in aot.EXTERNAL_REF_NAMES})
    widths = {"UnityEngine.Vector2": 8, "UnityEngine.Vector3": 12, "UnityEngine.Quaternion": 16}
    values = {token: widths[name] for token, name in externals.items() if name in widths}
    v2 = aot.audit_vector2_math(index, externals, values)
    camera = aot.audit_camera_values(index, externals, values)
    enum32 = aot.enums_from_type_index(index, GAME)
    aot.check_value_types(values, index, GAME, enum32, fields, externals, camera,
                          nullable_float=True)  # world snapshot verifies the scoped Vector3 layout below
    try:
        growth=prove_growth_probe(dll,folder)
    except TransformListProofError:
        growth=None  # independent source-test group records the exact reason
    list_layout={"tag":aot.GROWING_TRANSFORM_LIST,"capacity":0} if growth else {"tag":"0x02f00133","capacity":4}
    proofs = dict(raycast_platform_proof=platform, raycast_owner_math_proof=aot.audit_raycast_owner_math(index,core,mono),
                  raycast_world_position_proof=aot.audit_raycast_world_position(index,core),
                  raycast_geometry=aot.audit_raycast_directions(index,core,v2),
                  raycast_color_proof=aot.audit_raycast_color(index,core),
                  raycast_debug_proof=prove_debug_draw_line(dll,game[WRAPPER]),
                  platform_addchild_dispatch=prove_original_platform_addchild(dll,game[0x06003db0]),
                  ground_action_proof=action,
                  transform_contains_proof=prove_transform_list(dll,folder),
                  single_boxcast_proof=aot.audit_single_boxcast_overload(physics))
    try:
        source = aot.emit_c(game, [ROOT], fields=fields, enum32=enum32, ref_types=refs,
                            base_prefixes=prefixes, arena_ref_writes=True, unity_registry=True,
                            managed_strings=managed_strings,
                            external_types=externals, value_types=values, vector2_math=v2, camera_values=camera,
                            hit_access=hit_access, boxcast_replay=True, proven_collision_arrays={element:array},
                            # The fixed fallback is compile-only, never a live gameplay list.
                            closed_lists={LIST_SIGNATURE:list_layout},transform_growth_proof=growth,
                            **proofs)
    except aot.Unsupported as exc:
        return safe_frontier(exc)
    with tempfile.TemporaryDirectory(prefix="cuphead-raycast-dry-") as tmp:
        obj = Path(tmp) / "managed.o"
        # Reuse normal compilation while keeping all child diagnostics private.
        subprocess.run([sys.executable, "-c",
                        "import sys; from tools.cuphead_builder.cuphead_arm11_aot import compile_object;"
                        "compile_object(sys.stdin.read(), sys.argv[1], sys.argv[2:])",
                        str(obj), *compiler], input=source, text=True, capture_output=True, check=True)
        data = obj.read_bytes()[:20]
        aot.require(len(data)==20 and data[:6]==b"\x7fELF\x01\x01"
                    and struct.unpack_from("<HH",data,16)==(1,40), "compiler did not emit an EM_ARM relocatable")
    return "EM_ARM relocatable emitted; no linking, execution or gameplay validation"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("canonical_audit", type=Path)
    parser.add_argument("original_game_assembly", type=Path)
    parser.add_argument("--cc", required=True)
    args = parser.parse_args()
    try:
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            result = probe(args.canonical_audit, args.original_game_assembly, shlex.split(args.cc))
    except Exception:
        print("Original HandleRaycasts probe failed metadata, allocation, or compiler preparation")
        return 2
    print("Original HandleRaycasts:", result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
