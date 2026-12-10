"""Verify authored Veggies player SpriteRenderer links from the original installation.

Only the CLI counts are public. Resolved identities are scoped to an exact local
serialized file and class. This proves references, not loaded graphics objects.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import re

try:
    from .cuphead_stage_graph import LocalExternalResolver, resolve_reference
    from .cuphead_stage_index import data_directory
except ImportError:
    from cuphead_stage_graph import LocalExternalResolver, resolve_reference
    from cuphead_stage_index import data_directory


class SpriteLinkError(ValueError):
    """Never provide paths or authored values in diagnostics."""


def need(value, message):
    if not value:
        raise SpriteLinkError(message)


@dataclass(frozen=True)
class Link:
    status: str
    target: tuple | None = field(default=None, repr=False)


@dataclass(frozen=True)
class SpriteLinks:
    renderer: tuple = field(repr=False)
    sprite: Link
    materials: tuple[Link, ...]
    material_vector_verified: bool
    source_verified: bool


def namespace(resolver, name):
    """Use the exact case-preserving identity and refuse ambiguous siblings."""
    need(isinstance(name, str) and ".." not in name
         and re.fullmatch(r"(?:level[0-9]+|[A-Za-z0-9_][A-Za-z0-9_.-]*\.assets)", name, re.I),
         "sprite_link_bad_namespace")
    matches = resolver.entries.get(name.casefold(), ())
    need(len(matches) == 1 and matches[0].name == name, "sprite_link_bad_namespace")
    path = matches[0]
    need(not path.is_symlink() and path.is_file() and path.resolve(strict=True).parent == resolver.data
         and resolver._load(path) is not None, "sprite_link_bad_namespace")
    return path


def identity(row, kind):
    need(isinstance(row, (list, tuple)) and len(row) == 3 and isinstance(row[0], str)
         and type(row[1]) is int and -(1 << 63) <= row[1] < (1 << 63) and row[1] != 0
         and row[2] == kind, "sprite_link_bad_identity")
    return tuple(row)


def read(source, resolver):
    path = namespace(resolver, source[0])
    need(resolver.cache[path].get(source[1]) == source[2], "sprite_link_wrong_source_class")
    row = resolver.readers[path][source[1]]
    decode = getattr(row, "parse_as_dict", None) or row.read_typetree
    tree = decode(check_read=True)
    need(isinstance(tree, dict), "sprite_link_bad_source_tree")
    return path, tree


def follow(source_path, pointer, expected_class, resolver):
    if (not isinstance(pointer, dict) or set(pointer) != {"m_FileID", "m_PathID"}
            or type(pointer["m_FileID"]) is not int or type(pointer["m_PathID"]) is not int
            or not 0 <= pointer["m_FileID"] < (1 << 31)
            or not -(1 << 63) <= pointer["m_PathID"] < (1 << 63)):
        return Link("invalid_pointer")
    file_id, path_id = pointer["m_FileID"], pointer["m_PathID"]
    if path_id == 0:
        return Link("explicit_null" if file_id == 0 else "invalid_pointer")
    hit = resolve_reference("", file_id, path_id, resolver.cache[source_path],
                            resolver.external_lists[source_path], resolver)
    stage = hit["status"]
    if stage not in {"resolved_local", "resolved_external"}:
        return Link({"unresolved_local": "missing_local", "unresolved_external": "unverified_external"}
                    .get(stage, "invalid_pointer"))
    file = source_path.name if stage == "resolved_local" else hit["target_file"]
    if (stage == "resolved_external" and file == source_path.name):
        return Link("unverified_external")
    if hit.get("target_type") != expected_class:
        return Link("wrong_target_class")
    # Check that the hit is still the exact source-indexed file/object, not an
    # unverified alias or a lookup by path ID in another serialized file.
    try:
        path = namespace(resolver, file)
    except (OSError, SpriteLinkError):
        return Link("unverified_namespace")
    if resolver.cache[path].get(path_id) != expected_class:
        return Link("wrong_target_class")
    return Link(stage, (file, path_id, expected_class))


def renderers(plan, resolver):
    """Return local-only typed rows in original owner/component order."""
    need(isinstance(plan, dict) and plan.get("status") == "verified_original_player_template_structure"
         and plan.get("covers_runtime_instantiation") is False
         and plan.get("covers_reference_materialization") is False
         and identity(plan.get("source_level"), "MonoBehaviour")[0] == "level12",
         "sprite_link_unverified_plan")
    owners = plan.get("owners")
    need(isinstance(owners, list) and 0 < len(owners) <= 512, "sprite_link_bad_plan_rows")
    result, seen, count = [], set(), 0
    for row in owners:
        owner_id = identity(row["owner"], "GameObject")
        components = row.get("components")
        need(isinstance(components, list) and count + len(components) <= 1024, "sprite_link_bad_plan_rows")
        count += len(components)
        for n, component in enumerate(components):
            if component["identity"][2] != "SpriteRenderer":
                continue
            rid = identity(component["identity"], "SpriteRenderer")
            need(rid not in seen and type(component["ordinal"]) is int and component["ordinal"] == n
                 and component.get("metadata_status") == "decoded", "sprite_link_bad_plan_rows")
            seen.add(rid)
            try:
                owner_path, owner = read(owner_id, resolver)
                source_path, tree = read(rid, resolver)
                slot = owner["m_Component"][n]["component"]
                back = follow(source_path, tree.get("m_GameObject"), "GameObject", resolver)
                forwards = follow(owner_path, slot, "SpriteRenderer", resolver)
                need(back.target == owner_id and forwards.target == rid, "sprite_link_wrong_source_owner")
            except Exception:
                result.append(SpriteLinks(rid, Link("unverified_source"), (), False, False))
                continue
            sprite = follow(source_path, tree.get("m_Sprite"), "Sprite", resolver)
            materials = tree.get("m_Materials")
            verified = isinstance(materials, list) and len(materials) <= 128
            links = tuple(follow(source_path, value, "Material", resolver) for value in materials) if verified else ()
            result.append(SpriteLinks(rid, sprite, links, verified, True))
    return tuple(result)


def summary(rows):
    resolved = {"resolved_local", "resolved_external"}
    exact = resolved | {"explicit_null"}

    def count(links):
        states = ("resolved_local", "resolved_external", "explicit_null", "missing_local",
                  "unverified_external", "wrong_target_class", "invalid_pointer",
                  "unverified_namespace", "unverified_source")
        return {s: sum(link.status == s for link in links) for s in states}

    return {"status": "original_player_sprite_link_inventory",
            "total_renderer_rows": len(rows),
            "verified_source_rows": sum(row.source_verified for row in rows),
            "verified_material_vectors": sum(row.material_vector_verified for row in rows),
            "sprite_links": count([row.sprite for row in rows]),
            "material_links": count([link for row in rows for link in row.materials]),
            "fully_resolved_authored_rows": sum(row.sprite.status in exact and row.material_vector_verified
                and all(link.status in exact for link in row.materials) for row in rows),
            "covers_runtime_asset_binding": False, "covers_rendering": False}


def inspect(install, plan, loader=None):
    if loader is None:
        import UnityPy
        loader = UnityPy.load
    return renderers(plan, LocalExternalResolver(data_directory(install), loader))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Count verified authored SpriteRenderer links only.")
    parser.add_argument("installation", type=Path)
    parser.add_argument("private_plan", type=Path)
    args = parser.parse_args(argv)
    try:
        export = json.loads(args.private_plan.read_text(encoding="utf-8"))
        need(type(export.get("schema")) is int and export["schema"] == 1, "sprite_link_bad_schema")
        counts = summary(inspect(args.installation, export["plan"]))
    except Exception:
        print('{"status":"original_player_sprite_link_inventory_unverified"}')
        return 1
    print(json.dumps(counts, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
