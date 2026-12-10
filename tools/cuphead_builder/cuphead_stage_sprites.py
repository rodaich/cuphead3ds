"""Read original scene SpriteRenderer identities and TRS, without exporting assets."""
import argparse
import json
import math
from pathlib import Path
import sys

try:
    from .cuphead_stage_graph import LocalExternalResolver, resolve_reference
    from .cuphead_stage_index import StageIndexError, create_index, data_directory, select_scene
except ImportError:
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


def sprite_texture(sprite, read, follow):
    tree = read(sprite)
    atlas = follow(sprite, tree["m_SpriteAtlas"], {"SpriteAtlas"})
    if atlas is None:
        require(not tree.get("m_AtlasTags"), "unbound dynamic SpriteAtlas")
        owner, rd = sprite, tree["m_RD"]
    else:
        entries = [value for key, value in pairs(read(atlas)["m_RenderDataMap"])
                   if key == tree["m_RenderDataKey"]]
        require(len(entries) == 1, "SpriteAtlas render key absent or ambiguous")
        owner, rd = atlas, entries[0]
    tex = follow(owner, rd["texture"], {"Texture2D"})
    require(tex is not None, "sprite texture is not linked")
    rect = vector(rd["textureRect"], ("x", "y", "width", "height"))
    require(rect["width"] > 0 and rect["height"] > 0, "empty sprite texture rectangle")
    bits = rd["settingsRaw"]
    require(type(bits) is int and 0 <= bits <= 0xffffffff, "invalid Sprite packing settings")
    out = {"sprite": sprite, "atlas": atlas, "texture": tex,
           "alpha_texture": follow(owner, rd["alphaTexture"], {"Texture2D"}),
           "texture_rect": rect, "settings_raw": bits}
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


def plan(install, scene, loader=None):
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

    result = []
    for pid, kind in sorted(index.items()):
        if kind != "SpriteRenderer":
            continue
        renderer = (level.name, pid, kind)
        row = {"renderer": renderer}
        try:
            properties = read(renderer)
            sprite = follow(renderer, properties["m_Sprite"], {"Sprite"})
            materials = [follow(renderer, p, {"Material"}) for p in properties["m_Materials"]]
            owner = follow(renderer, properties["m_GameObject"], {"GameObject"})
            require(owner is not None, "renderer owner missing")
            appearance = {k: properties[k] for k in ("m_SortingLayerID", "m_SortingOrder",
                              "m_FlipX", "m_FlipY", "m_Enabled") if k in properties}
            if "m_Color" in properties:
                appearance["m_Color"] = vector(properties["m_Color"], ("r", "g", "b", "a"))
            row.update(owner=owner, transforms=transform_chain(owner, read, follow), appearance=appearance,
                       sprite=None if sprite is None else sprite_texture(sprite, read, follow),
                       materials=[material_textures(x, read, follow) if x else None for x in materials],
                       status="pending_sprite_assignment" if sprite is None else "metadata_resolved")
        except (KeyError, ValueError, TypeError, OSError) as exc:
            row.update(status="unresolved", problem=str(exc) if isinstance(exc, StageIndexError) else type(exc).__name__)
        result.append(row)
    counts = {s: sum(r["status"] == s for r in result) for s in
              ("metadata_resolved", "unresolved", "pending_sprite_assignment")}
    return {"scene": selection, "summary": counts, "renderers": result}


def main(argv=None):
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("installation", type=Path)
    cli.add_argument("--scene", required=True)
    cli.add_argument("--summary-only", action="store_true")
    args = cli.parse_args(argv)
    try:
        output = plan(args.installation, args.scene)
    except (ImportError, StageIndexError, OSError) as exc:
        cli.exit(1, f"stage graphics: {exc}\n")
    if args.summary_only:
        output.pop("renderers")
    print(json.dumps(output, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
