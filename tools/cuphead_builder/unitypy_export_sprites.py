#!/usr/bin/env python3
"""Export Unity Sprite objects to PNG with stage-specific diagnostics.

This path deliberately handles Sprite/Texture2D objects only. AudioClip extraction
is a separate concern and must never be required to export an image.
"""
import argparse
import json
import pathlib
import re
import traceback

try:
    import UnityPy
except ImportError:
    raise SystemExit("UnityPy is required: py -m pip install UnityPy")


def candidates(root):
    root = pathlib.Path(root)
    if root.is_file():
        return [root]
    return sorted(
        p for p in root.rglob("*")
        if p.is_file() and (
            p.suffix.lower() in (".assets", ".bundle", ".assetbundle", ".resource")
            or not p.suffix
        )
    )


def get_name(obj, item):
    try:
        name = obj.peek_name()
        if name:
            return str(name)
    except Exception:
        pass
    for attr in ("m_Name", "name", "name_string"):
        try:
            name = getattr(item, attr, None)
            if name:
                return str(name)
        except Exception:
            pass
    return "sprite_" + str(getattr(obj, "path_id", "unknown"))


def parse_sprite(obj):
    """Use UnityPy's explicit object parser, retaining compatibility with older builds."""
    parser = getattr(obj, "parse_as_object", None)
    if callable(parser):
        return parser()
    return obj.read()


def error_record(path, obj, stage, exc):
    record = {
        "bundle": path.name,
        "path_id": int(getattr(obj, "path_id", 0)) if obj is not None else None,
        "stage": stage,
        "error": str(exc)[:500],
    }
    # Include a short traceback sample: the message alone hides which UnityPy
    # property triggered a native dependency (for example fmod.dll).
    record["traceback"] = traceback.format_exc(limit=5)[-1800:]
    return record


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input")
    ap.add_argument("-o", "--output", default="build/cuphead-sprites")
    ap.add_argument("--prefix", action="append", default=[])
    ap.add_argument("--contains", action="append", default=[])
    ap.add_argument("--bundle-contains", action="append", default=[],
                    help="Prioritize AssetBundles whose filenames contain these terms, in argument order")
    ap.add_argument("--bundle-only", action="append", default=[],
                    help="Export only these exact AssetBundle stems (repeatable)")
    ap.add_argument("--max", type=int, default=500)
    ap.add_argument("--all", action="store_true")
    a = ap.parse_args(argv)

    root = pathlib.Path(a.input).expanduser().resolve()
    if not root.exists():
        ap.error("Input path does not exist")

    paths = candidates(root)
    if a.bundle_only:
        allowed = {x.lower().removesuffix(".bundle") for x in a.bundle_only}
        paths = [p for p in paths if p.stem.lower() in allowed]
        if not paths:
            ap.error("No input bundles matched --bundle-only")
    if a.bundle_contains:
        priorities = [x.lower() for x in a.bundle_contains]
        def bundle_rank(path):
            name = path.stem.lower()
            # Exact gameplay atlases come first; substring matches (for example
            # atlas_playerplane or atlas_map_player) are deliberately secondary.
            for rank, term in enumerate(priorities):
                if name in (term, "atlas_" + term):
                    return rank
            for rank, term in enumerate(priorities):
                if term in name:
                    return len(priorities) + rank
            return len(priorities) * 2
        paths.sort(key=lambda p: (bundle_rank(p), p.name.lower()))
    out = pathlib.Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    manifest = []
    seen = set()
    failures = []
    discovered = []
    matched = 0
    error_count = 0
    limit = None if a.all else max(1, a.max)

    def record_error(path, obj, stage, exc):
        nonlocal error_count
        error_count += 1
        if len(failures) < 500:
            failures.append(error_record(path, obj, stage, exc))

    for path in paths:
        try:
            env = UnityPy.load(str(path))
        except Exception as exc:
            record_error(path, None, "load_bundle", exc)
            continue

        for obj in env.objects:
            if getattr(obj.type, "name", str(obj.type)) != "Sprite":
                continue

            path_id = int(getattr(obj, "path_id", 0))
            try:
                item = parse_sprite(obj)
            except Exception as exc:
                record_error(path, obj, "parse_sprite", exc)
                continue

            name = get_name(obj, item)
            if len(discovered) < 200:
                discovered.append({
                    "name": name,
                    "bundle": path.name,
                    "path_id": path_id,
                })

            matches = (
                (not a.prefix and not a.contains)
                or a.all
                or any(name.startswith(x) for x in a.prefix)
                or any(x.lower() in (name + " " + path.name).lower() for x in a.contains)
            )
            if not matches:
                continue
            matched += 1

            key = (str(path.resolve()), path_id)
            if key in seen:
                continue
            seen.add(key)

            try:
                # UnityPy's documented Sprite.image API handles atlas cropping,
                # packed rotation and a separate alpha texture.
                image = item.image
                if image is None or not callable(getattr(image, "save", None)):
                    raise RuntimeError("UnityPy returned no PIL-compatible Sprite.image")
                safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", name).strip("._") or "sprite"
                target = out / (safe + ".png")
                suffix = 1
                while target.exists():
                    target = out / (safe + "_" + str(suffix) + ".png")
                    suffix += 1
                image.save(target, format="PNG")
                manifest.append({
                    "name": name,
                    "file": target.name,
                    "width": int(image.width),
                    "height": int(image.height),
                    "source_bundle": path.name,
                    "path_id": path_id,
                })
            except Exception as exc:
                record_error(path, obj, "decode_or_save_sprite_image", exc)

            if limit is not None and len(manifest) >= limit:
                break

        if limit is not None and len(manifest) >= limit:
            break

    doc = {
        "schema": 3,
        "source": str(root),
        "files_considered": len(paths),
        "matched_objects": matched,
        "exported": len(manifest),
        "error_count": error_count,
        "discovered_samples": discovered,
        "sprites": manifest,
        "errors": failures,
    }
    (out / "sprite-manifest.json").write_text(
        json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print("Sprite objects matched:", matched)
    print("Exported", len(manifest), "sprites to", out.resolve())
    print("Errors:", error_count)
    if not manifest:
        print("No sprites exported. Inspect sprite-manifest.json; each error now identifies its failing stage.")
        if failures:
            print("First failure:", json.dumps(failures[0], ensure_ascii=False, indent=2))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
