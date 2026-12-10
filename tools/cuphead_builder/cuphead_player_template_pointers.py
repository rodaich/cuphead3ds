"""Private exact-field plan for scoped original prefab pointer materialization.

No clone writes or layout inference. A caller supplies fresh audited original
managed metadata and, optionally, its separately proved runtime layout.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

ASSEMBLY = "Assembly-CSharp.dll"
UNITY_TRANSFORM_SIGNATURE = "06120d"
UNITY_TRANSFORM_TYPEREF = "0x01000003"
# FieldDef allowlist audited from the original install; retained original names
# are exact serialized PPtr paths, not naming heuristics or inferred offsets.
_FIELDS = {
    "LevelPlayerAnimationController": ("0x02000a11", {
        "runDustRoot": "0x0400443b", "sparkleRoot": "0x0400443c",
    }),
    "LevelPlayerWeaponManager": ("0x02000a39", {
        "exRoot": "0x04004571", "weaponsRoot": "0x04004581", "aim": "0x04004582",
    }),
    "PlayerInput": ("0x02000ac9", {"cameraTransform": "0x040048bb"}),
}


class PlayerPointerError(ValueError):
    """Generic reason codes only; never pass internal identifiers to logs."""


def need(ok, reason):
    if not ok:
        raise PlayerPointerError(reason)


def compiler_fields(metadata, assembly_sha256):
    need(type(assembly_sha256) is str and re.fullmatch(r"[a-f0-9]{64}", assembly_sha256),
         "player_pointers_invalid_original_fingerprint")
    digest = [x.get("sha256") for x in metadata["assemblies"] if x.get("file") == ASSEMBLY]
    need(digest == [assembly_sha256], "player_pointers_original_assembly_mismatch")
    out = {}
    for name, (token, wanted) in _FIELDS.items():
        owners = [x for x in metadata["classes"] if x.get("assembly") == ASSEMBLY
                  and x.get("metadata_token") == token and x.get("full_name") == name
                  and x.get("namespace") == ""]
        need(len(owners) == 1, "player_pointers_original_type_unproven")
        for field, member in wanted.items():
            rows = [x for x in owners[0]["field_metadata"] if x.get("metadata_token") == member]
            need(len(rows) == 1 and rows[0].get("name") == field
                 and rows[0].get("signature_hex") == UNITY_TRANSFORM_SIGNATURE,
                 "player_pointers_original_field_unproven")
            out[(name, "/" + field)] = (token, member, name + "::" + field)
    return out


def layout_slot(layout, owner, token, symbol):
    # Compiler layout explicitly binds the raw TypeRef to the exact external
    # wrapper. This is not a claim that code can use a missing or stale layout.
    fields = layout.get("fields", {})
    row = fields.get(token) if isinstance(fields, dict) else None
    if row is None:
        return None
    size = row.get("object_size")
    offset = row.get("offset")
    rt_sizes = layout.get("object_sizes", {})
    need(row.get("owner_token") == owner and row.get("symbol") == symbol
         and row.get("signature_hex") == UNITY_TRANSFORM_SIGNATURE
         and type(size) is int and 4 <= size <= 0x7fffffff
         and type(offset) is int and offset % 4 == 0 and 0 <= offset <= size-4
         and rt_sizes.get(owner) == size, "player_pointers_invalid_layout_slot")
    return offset, size


def plan_private_player_pointer_slots(template, metadata, assembly_sha256, *, layout=None):
    need(template.get("status") == "verified_original_player_template_structure"
         and template.get("covers_runtime_instantiation") is False,
         "player_pointers_unverified_template")
    known = compiler_fields(metadata, assembly_sha256)
    if layout is not None:
        need(layout.get("assembly") == ASSEMBLY and layout.get("assembly_sha256") == assembly_sha256
             and layout.get("external_types", {}).get(UNITY_TRANSFORM_TYPEREF) == "UnityEngine.Transform",
             "player_pointers_unverified_layout_provenance")
    exact_transforms, components, ptrs = {}, {}, {}
    owners = template.get("owners")
    need(isinstance(owners, list) and bool(owners), "player_pointers_missing_owners")
    for row in owners:
        tref = row["transform"]
        need(tref not in exact_transforms and tref[2] in ("Transform", "RectTransform"),
             "player_pointers_ambiguous_transform")
        exact_transforms[tref] = row
        for component in row["components"]:
            cid = component["identity"]
            need(cid not in components, "player_pointers_ambiguous_component")
            components[cid] = component
    for row in template["pointers"]:
        cid = row["source"]
        need(cid not in ptrs, "player_pointers_ambiguous_pointer_row")
        ptrs[cid] = {}
        for pointer in row["references"]:
            field = pointer["field"]
            need(field not in ptrs[cid], "player_pointers_ambiguous_pointer_field")
            ptrs[cid][field] = pointer
    planned, blocked, reserved = [], {}, set()

    def block(label):
        blocked[label] = blocked.get(label, 0) + 1

    for cid, comp in components.items():
        script = comp.get("script")
        if (cid[2] != "MonoBehaviour" or not script or script[0] not in ("Assembly-CSharp", ASSEMBLY)
                or script[1] != "" or script[2] not in _FIELDS):
            continue
        name = script[2]
        for field in _FIELDS[name][1]:
            path = "/" + field
            p = ptrs.get(cid, {}).get(path)
            if comp.get("metadata_status") not in ("decoded", "script_generated") or p is None:
                block("missing_verified_serialized_field")
                continue
            target = p.get("target")
            if p.get("classification") == "internal_template" and target in exact_transforms and target in components:
                mode = "internal"
            elif (p.get("classification") == "explicit_null" and target is None
                  and type(p.get("source_file_id")) is int and type(p.get("source_path_id")) is int
                  and p["source_file_id"] == p["source_path_id"] == 0):
                mode = "null"
            else:
                block("unverified_or_non_template_target")
                continue
            owner, field_token, symbol = known[name, path]
            slot = layout_slot(layout, owner, field_token, symbol) if layout is not None else None
            if slot is not None:
                need((cid, slot[0]) not in reserved, "player_pointers_overlapping_slots")
                reserved.add((cid, slot[0]))
            planned.append({"source": cid, "field_token": field_token, "declaring_type_token": owner,
                            "target_kind": mode, "template_target": target, "slot": slot})
    return {"status": "verified_original_scoped_pointer_plan", "private_bindings": planned,
            "blocked_counts": blocked, "bindings_with_supplied_layout": sum(x["slot"] is not None for x in planned),
            "covers_reference_materialization": False,
            "covers_runtime_instantiation": False}


def scoped_pointer_counts(private_plan, private_metadata, game_dll):
    """Replay a same-run install audit and return only counts; never save bindings."""
    try:
        from .cuphead_player_prefab_awake import read_private_plan
    except ImportError:
        from cuphead_player_prefab_awake import read_private_plan
    template = read_private_plan(private_plan)

    def identity(value):
        need(isinstance(value,list) and len(value)==3 and type(value[0]) is str
             and type(value[1]) is int and value[1]!=0 and type(value[2]) is str,
             "player_pointers_invalid_private_identity")
        return tuple(value)

    for row in template["pointers"]:
        row["source"] = identity(row["source"])
        for item in row["references"]:
            if item["target"] is not None:
                item["target"] = identity(item["target"])
    with game_dll.open("rb") as f:
        h = hashlib.sha256()
        for block in iter(lambda: f.read(1<<20), b""):
            h.update(block)
    plan = plan_private_player_pointer_slots(
        template,json.loads(private_metadata.read_text(encoding="utf-8")),h.hexdigest())
    return {"status":plan["status"],"requested_original_fields":sum(len(f) for _,f in _FIELDS.values()),
            "verified_target_counts":dict(sorted(Counter(x["target_kind"] for x in plan["private_bindings"]).items())),
            "blocked_counts":plan["blocked_counts"],"bindings_with_supplied_layout":0,
            "covers_reference_materialization":False,"covers_runtime_instantiation":False}


def main():
    parser = argparse.ArgumentParser(description="Report safe counts from the original player pointer plan")
    parser.add_argument("private_plan",type=Path)
    parser.add_argument("private_metadata",type=Path)
    parser.add_argument("original_game_assembly",type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(scoped_pointer_counts(args.private_plan,args.private_metadata,args.original_game_assembly),
                         sort_keys=True))
    except Exception as exc:
        reason = str(exc) if isinstance(exc,PlayerPointerError) else type(exc).__name__
        print("Original scoped player pointers unverified: "+reason)
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
