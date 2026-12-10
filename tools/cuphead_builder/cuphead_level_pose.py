"""Private authored transform inputs for the original Veggies collider anchor."""
import re
import struct

try:
    from .cuphead_level_contract import assembly_class, reference_target
    from .cuphead_parent_boot import ParentBootError, require
except ImportError:
    from cuphead_level_contract import assembly_class, reference_target
    from cuphead_parent_boot import ParentBootError, require


COMPONENT = re.compile(r"/m_Component/[0-9]+/component\Z")
CHILD = re.compile(r"/m_Children/[0-9]+\Z")
ONE = 0x3f800000


def local_pointer(source, path, expected, index):
    hits = [r for r in source.get("references", ()) if r["field"] == path]
    require(len(hits) == 1 and hits[0].get("status") == "resolved_local" and
            hits[0].get("file_id") == 0 and type(hits[0].get("path_id")) is int,
            "unverified_local_pose_pointer")
    node = reference_target(source, path, index)
    require(node is not None and node["type"] == expected, "unverified_local_pose_target")
    return node


def count_backrefs(source, field_format, key, kind):
    return sum(r.get("status") == "resolved_local" and r.get("file_id") == 0
               and r.get("path_id") == key and r.get("target_type") == kind
               and field_format.fullmatch(r["field"]) is not None
               for r in source.get("references", ()))


def vector_words(node, field, axes):
    vec = node.get("fields", {}).get(field)
    require(isinstance(vec, dict) and all(type(vec.get(a)) is float for a in axes),
            "missing_authored_float_pose")
    try:
        bits = struct.unpack(f"<{len(axes)}I", struct.pack(f"<{len(axes)}f", *(vec[a] for a in axes)))
    except (OverflowError, struct.error):
        raise ParentBootError("invalid_authored_float_pose") from None
    require(all((b & 0x7f800000) != 0x7f800000 for b in bits), "invalid_authored_float_pose")
    return bits


def extract_private_veggies_anchor_pose(serialized_file, local_nodes, closure, parent_rows):
    """Return root-to-leaf authored words; never use as observed live world TRS."""
    require(serialized_file == "level12" and isinstance(closure, dict) and isinstance(parent_rows, list),
            "original_veggies_anchor_graph_unverified")
    index = {}
    for node in [*({**n, "file": serialized_file} for n in local_nodes), *closure["nodes"]]:
        key = node["file"], node["path_id"]
        require(key not in index, "ambiguous_authored_pose_namespace")
        index[key] = node
    matches = [n for (f, _), n in index.items() if f == serialized_file and
               n.get("status") == "script_generated" and assembly_class(n, index) == "VeggiesLevel"]
    require(len(matches) == 1, "original_veggies_anchor_script_unverified")
    level = matches[0]
    owner = local_pointer(level, "/m_GameObject", "GameObject", index)
    require(owner.get("status") == "decoded" and
            count_backrefs(owner, COMPONENT, level["path_id"], "MonoBehaviour") == 1,
            "unverified_veggies_anchor_script_owner")
    leaves = [i for i, r in enumerate(parent_rows) if r["owner_path_id"] == owner["path_id"]]
    require(len(leaves) == 1, "unverified_veggies_anchor_transform")
    slot = leaves[0]
    chain = []
    while True:
        row = parent_rows[slot]
        node = index.get((serialized_file, row["transform_path_id"]))
        require(node is not None and node["type"] == "Transform" and node["status"] == "decoded",
                "unverified_authored_transform")
        game_object = local_pointer(node, "/m_GameObject", "GameObject", index)
        require(game_object["path_id"] == row["owner_path_id"] and game_object.get("status") == "decoded"
                and count_backrefs(game_object, COMPONENT, node["path_id"], "Transform") == 1,
                "unverified_authored_transform_owner")
        chain.append({
            "transform_path_id": node["path_id"], "owner_path_id": game_object["path_id"],
            "local_position_words": vector_words(node, "m_LocalPosition", "xyz"),
            "local_rotation_words": vector_words(node, "m_LocalRotation", "xyzw"),
            "local_scale_words": vector_words(node, "m_LocalScale", "xyz"),
        })
        parent = row["parent_index"]
        if parent is None:
            root = [r for r in node["references"] if r["field"] == "/m_Father"]
            require(len(root) == 1 and root[0].get("status") == "null" and
                    root[0].get("file_id") == root[0].get("path_id") == 0,
                    "unverified_authored_transform_root")
            break
        require(type(parent) is int and 0 <= parent < slot, "invalid_authored_transform_ancestry")
        source_parent = local_pointer(node, "/m_Father", "Transform", index)
        require(source_parent["path_id"] == parent_rows[parent]["transform_path_id"]
                and count_backrefs(source_parent, CHILD, node["path_id"], "Transform") == 1,
                "nonreciprocal_authored_transform_parent")
        slot = parent
    return list(reversed(chain))


def summarize_veggies_anchor_pose(serialized_file, local_nodes, closure, parent_rows):
    try:
        rows = extract_private_veggies_anchor_pose(serialized_file, local_nodes, closure, parent_rows)
    except ParentBootError as exc:
        return {"status": str(exc), "covers_live_pose": False}
    unit_basis = all(r["local_rotation_words"] == (0,0,0,ONE) and
                     r["local_scale_words"] == (ONE,ONE,ONE) for r in rows)
    return {"status": "verified_authored_veggies_collider_anchor_ancestry",
            "depth": len(rows), "all_authored_bases_identity": unit_basis,
            "all_authored_trs_exact_identity": unit_basis and
            all(r["local_position_words"] == (0,0,0) for r in rows),
            "covers_live_pose": False}
