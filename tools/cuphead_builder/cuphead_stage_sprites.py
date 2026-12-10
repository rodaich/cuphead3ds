"""Read original scene SpriteRenderer identities and TRS, without exporting assets."""
import argparse
from collections import Counter
import json
import math
from pathlib import Path
import sys

try:
    from .cuphead_sprite_mesh import read_sprite_mesh
    from .cuphead_stage_atlas import BundleAtlases
    from .cuphead_stage_graph import LocalExternalResolver, resolve_reference
    from .cuphead_stage_index import StageIndexError, create_index, data_directory, select_scene
except ImportError:
    from cuphead_sprite_mesh import read_sprite_mesh
    from cuphead_stage_atlas import BundleAtlases
    from cuphead_stage_graph import LocalExternalResolver, resolve_reference
    from cuphead_stage_index import StageIndexError, create_index, data_directory, select_scene


def require(ok, message):
    if not ok:
        raise StageIndexError(message)


def vector(v, keys):
    require(isinstance(v, dict) and all(type(v.get(k)) in (int, float) and math.isfinite(v[k]) for k in keys),
            "malformed serialized vector")
    return {k: v[k] for k in keys}


def pairs(value):
    require(isinstance(value, (list, tuple)) and all(isinstance(x, (list, tuple)) and len(x) == 2 for x in value),
            "malformed serialized map")
    return value


def sprite_texture(sprite, read, follow, dynamic=None):
    tree = read(sprite)
    atlas = follow(sprite, tree["m_SpriteAtlas"], {"SpriteAtlas"})
    tags = tree.get("m_AtlasTags")
    if atlas is None and tags:
        require(dynamic is not None, "unbound dynamic SpriteAtlas")
        atlas, tex, alpha, rd = dynamic.texture_row(tags, tree["m_RenderDataKey"])
    else:
        if atlas is None:
            owner, rd = sprite, tree["m_RD"]
        else:
            entries = [value for key, value in pairs(read(atlas)["m_RenderDataMap"])
                       if key == tree["m_RenderDataKey"]]
            require(len(entries) == 1, "SpriteAtlas render key absent or ambiguous")
            owner, rd = atlas, entries[0]
        tex = follow(owner, rd["texture"], {"Texture2D"})
        alpha = follow(owner, rd["alphaTexture"], {"Texture2D"})
    require(tex is not None, "sprite texture is not linked")
    rect = vector(rd["textureRect"], ("x", "y", "width", "height"))
    require(rect["width"] > 0 and rect["height"] > 0, "empty sprite texture rectangle")
    bits = rd["settingsRaw"]
    require(type(bits) is int and 0 <= bits <= 0xffffffff, "invalid Sprite packing settings")
    source_relation = "unverified"
    try:
        source = follow(sprite, tree["m_RD"]["texture"], {"Texture2D"})
        source_relation = "null" if source is None else "same" if source == tex else "different"
    except (KeyError, ValueError, TypeError, OSError):
        pass
    out = {"sprite": sprite, "atlas": atlas, "texture": tex,
           "alpha_texture": alpha, "texture_rect": rect, "settings_raw": bits,
           "source_texture_relation": source_relation}
    dims = rd.get("_texture_metadata")
    if dims is not None:
        out["texture_dimensions"] = dims
    scale = rd.get("downscaleMultiplier")
    if type(scale) in (int, float) and math.isfinite(scale) and scale > 0:
        out["atlas_downscale_multiplier"] = scale
    for name, keys in (("textureRectOffset", "xy"), ("atlasRectOffset", "xy"), ("uvTransform", "xyzw")):
        if name in rd:
            out[name] = vector(rd[name], keys)
    return out


def material_textures(material, read, follow):
    tree = read(material)
    result = {}
    for key, item in pairs(tree["m_SavedProperties"]["m_TexEnvs"]):
        require(isinstance(key, str) and key not in result, "duplicate or invalid material texture property")
        result[key] = {"texture": follow(material, item["m_Texture"], {"Texture2D"}),
                       "offset": vector(item["m_Offset"], "xy"), "scale": vector(item["m_Scale"], "xy")}
    return {"material": material, "shader": follow(material, tree["m_Shader"], {"Shader"}), "textures": result}


def transform_chain(owner, read, follow):
    candidates = [follow(owner, item["component"], None) for item in read(owner)["m_Component"]]
    matches = [x for x in candidates if x is not None and x[2] in {"Transform", "RectTransform"}]
    require(len(matches) == 1, "GameObject has no unique transform")
    current, chain, seen = matches[0], [], set()
    while current is not None:
        require(current not in seen and len(chain) < 256, "Transform parent cycle or depth limit")
        seen.add(current)
        tree = read(current)
        if not chain:
            require(follow(current, tree["m_GameObject"], {"GameObject"}) == owner, "Transform owner mismatch")
        parent = follow(current, tree["m_Father"], {"Transform", "RectTransform"})
        node = {"id": current, "parent": parent,
                "position": vector(tree["m_LocalPosition"], "xyz"),
                "rotation": vector(tree["m_LocalRotation"], "xyzw"),
                "scale": vector(tree["m_LocalScale"], "xyz")}
        if current[2] == "RectTransform":
            for name in ("m_AnchorMin", "m_AnchorMax", "m_AnchoredPosition", "m_SizeDelta", "m_Pivot"):
                node[name] = vector(tree[name], "xy")
        chain.append(node)
        current = parent
    return chain


def renderer_record(renderer, read, follow, dynamic=None):
    row = {"renderer": renderer, "problems": {}}
    problems = row["problems"]

    def capture(part, fn):
        try:
            return fn()
        except (KeyError, ValueError, TypeError, OSError) as exc:
            # Diagnostics use known stage labels and error types, never raw
            # parser messages which could contain local filenames.
            problems[part] = str(exc) if isinstance(exc, StageIndexError) else type(exc).__name__
            return None

    props = capture("renderer", lambda: read(renderer))
    if props is None:
        row["status"] = "unresolved"
        return row

    def transform():
        owner = follow(renderer, props["m_GameObject"], {"GameObject"})
        require(owner is not None, "renderer owner missing")
        row["owner"] = owner
        return transform_chain(owner, read, follow)

    def appearance():
        result = {k: props[k] for k in ("m_SortingLayerID", "m_SortingOrder",
                                       "m_FlipX", "m_FlipY", "m_Enabled", "m_DrawMode") if k in props}
        if "m_Color" in props:
            result["m_Color"] = vector(props["m_Color"], "rgba")
        return result

    def sprite():
        key = follow(renderer, props["m_Sprite"], {"Sprite"})
        return sprite_texture(key, read, follow, dynamic) if key is not None else None

    def materials():
        result = []
        for pointer in props["m_Materials"]:
            try:
                key = follow(renderer, pointer, {"Material"})
                result.append(material_textures(key, read, follow) if key is not None else None)
            except (KeyError, ValueError, TypeError, OSError) as exc:
                label = str(exc) if isinstance(exc, StageIndexError) else type(exc).__name__
                problems.setdefault("material", label)
                result.append(None)
        return result

    for part, fn in (("transforms", transform), ("appearance", appearance),
                     ("sprite", sprite), ("materials", materials)):
        row[part] = capture(part, fn)
    row["status"] = ("unresolved" if problems else "pending_sprite_assignment"
                     if row["sprite"] is None else "metadata_resolved")
    return row


def plan(install, scene, loader=None, bundle_root=None):
    if loader is None:
        import UnityPy
        loader = UnityPy.load
    data = data_directory(install)
    selection = select_scene(create_index(data, loader=loader), scene, require_level=True)
    level = data / selection["serialized_level"]
    resolver = LocalExternalResolver(data, loader)
    index = resolver._load(level)
    require(index is not None, "original serialized level could not be verified")
    resolver.paths_by_name[level.name] = level

    def read(identity):
        file, pid, expected = identity
        path = resolver.paths_by_name[file]
        require(resolver.cache[path].get(pid) == expected, "source object type mismatch")
        obj = resolver.readers[path][pid]
        parser = getattr(obj, "parse_as_dict", None) or obj.read_typetree
        result = parser()
        require(isinstance(result, dict), "typetree did not decode to a dictionary")
        return result

    def follow(identity, pointer, expected):
        path = resolver.paths_by_name[identity[0]]
        hit = resolve_reference("", pointer["m_FileID"], pointer["m_PathID"],
                                resolver.cache[path], resolver.external_lists[path], resolver)
        if hit["status"] == "null":
            return None
        require(hit["status"] in {"resolved_local", "resolved_external"},
                "unresolved graphics link: " + hit.get("reason", hit["status"]))
        kind = hit["target_type"]
        require(expected is None or kind in expected, "graphics reference type mismatch")
        return hit.get("target_file", identity[0]), hit["path_id"], kind

    renderers = [(level.name, pid, kind) for pid, kind in sorted(index.items()) if kind == "SpriteRenderer"]
    dynamic = None
    if bundle_root is not None:
        requested = set()
        for renderer in renderers:
            try:
                sprite = follow(renderer, read(renderer)["m_Sprite"], {"Sprite"})
                if sprite is not None:
                    headers = read(sprite).get("m_AtlasTags")
                    if isinstance(headers, (list, tuple)):
                        requested.update(tag for tag in headers if isinstance(tag, str) and tag)
            except (KeyError, ValueError, TypeError, OSError):
                pass  # The ordinary scoped render read reports this renderer's error.
        if requested:
            dynamic = BundleAtlases(bundle_root, requested)
    result = [renderer_record(renderer, read, follow, dynamic) for renderer in renderers]
    counts = {s: sum(r["status"] == s for r in result) for s in
              ("metadata_resolved", "unresolved", "pending_sprite_assignment")}
    counts["component_resolved_counts"] = {
        part: sum(part in row and part not in row["problems"] and
                  (part != "materials" or "material" not in row["problems"]) for row in result)
        for part in ("transforms", "appearance", "sprite", "materials")}
    counts["texture_metadata_resolved"] = sum(row.get("sprite") is not None for row in result)
    counts["unresolved_reason_counts"] = dict(sorted(Counter(
        f"{part}: {reason}" for row in result for part, reason in row["problems"].items()).items()))
    if dynamic is not None:
        counts["asset_bundle_atlas_inventory"] = dynamic.index.summary()
        mesh_cache, errors = {}, Counter()
        for row in result:
            sprite_data = row.get("sprite")
            if not sprite_data:
                continue
            original = sprite_data["sprite"]
            if original not in mesh_cache:
                file, pid, expected = original
                try:
                    path = resolver.paths_by_name[file]
                    require(resolver.cache[path].get(pid) == expected, "source sprite mesh identity mismatch")
                    mesh_cache[original] = read_sprite_mesh(resolver.readers[path][pid])
                except Exception as exc:
                    mesh_cache[original] = str(exc) if isinstance(exc, StageIndexError) else type(exc).__name__
            mesh = mesh_cache[original]
            if isinstance(mesh, dict):
                row["mesh"] = mesh
            else:
                errors[mesh] += 1
        counts["sprite_mesh_metadata_resolved"] = sum("mesh" in row for row in result)
        counts["sprite_local_uv0_resolved"] = sum(row.get("mesh", {}).get("sprite_raw_uv0") is not None
                                                   for row in result)
        counts["resolved_mesh_final_atlas_uv"] = 0
        counts["atlas_texture_dimensions_verified"] = sum(
            row.get("sprite") is not None and "texture_dimensions" in row["sprite"] for row in result)
        counts["sprite_mapping_classes"] = dict(sorted(Counter(
            mesh_mapping_class(row) for row in result if row.get("sprite") is not None).items()))
        counts["sprite_mesh_issue_counts"] = dict(sorted(errors.items()))
    return {"scene": selection, "summary": counts, "renderers": result}


def mesh_mapping_class(row):
    sprite = row["sprite"]
    atlas = sprite.get("atlas")
    bits = sprite["settings_raw"]
    # Unity 2017 SpriteSettings layout; do not infer a UV transform from these flags.
    packed, mode, rotation, mesh_type = bits & 1, (bits >> 1) & 1, (bits >> 2) & 15, (bits >> 6) & 1
    mode_name = {0: "tight", 1: "rectangle"}[mode]
    scale = sprite.get("atlas_downscale_multiplier")
    draw_mode = row.get("appearance", {}).get("m_DrawMode")
    draw = {0: "simple", 1: "sliced", 2: "tiled"}.get(draw_mode, "unknown")
    return (f"packed={packed};packing={mode_name};rotation={rotation};mesh={mesh_type};"
            f"atlas={'present' if atlas else 'absent'};draw={draw};"
            f"source_texture={sprite['source_texture_relation']};"
            f"scale={'unverified' if scale is None else 'unit' if scale == 1 else 'nonunit'}")

def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("installation", type=Path)
    cli.add_argument("--scene", required=True)
    cli.add_argument("--summary-only", action="store_true")
    cli.add_argument("--bundle-root", type=Path, help="one authoritative original UnityFS AssetBundle directory")
    args = cli.parse_args(argv)
    try:
        output = plan(args.installation, args.scene, bundle_root=args.bundle_root)
    except (ImportError, StageIndexError, OSError) as exc:
        cli.exit(1, f"stage graphics: {exc}\n")
    if args.summary_only:
        output.pop("renderers")
    print(json.dumps(output, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
