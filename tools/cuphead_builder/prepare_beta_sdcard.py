#!/usr/bin/env python3
"""Select real Cuphead PNG exports, convert them to T3X, and stage an SD-card tree.

The selector is deliberately evidence-driven: it only writes entries backed by
an exported PNG in sprite-manifest.json. Missing categories remain absent and
the native renderer keeps its fallback geometry.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path

PLAYER = re.compile(r"cuphead|mugman|player", re.I)
ANIMATIONS = {
    "idle": re.compile(r"idle|stand|neutral|wait", re.I),
    "run": re.compile(r"run|walk|dash", re.I),
    "jump": re.compile(r"jump|air|fall|land", re.I),
    "shoot": re.compile(r"shoot|fire|attack|aim|peashot", re.I),
    "hit": re.compile(r"hit|hurt|damage|death|knock", re.I),
}
ENEMY = re.compile(r"enemy|boss|frog|potato|onion|carrot|veggie|slime|flower|minion", re.I)
BACKGROUND = re.compile(r"background|stage|level|world|forest|island|horizon|sky|scene", re.I)
GROUND = re.compile(r"ground|floor|platform|terrain|tile|grass", re.I)
PROJECTILE = re.compile(r"bullet|projectile|shot|peashot|spread|fireball", re.I)
HP_FULL = re.compile(r"heart|health|hp|life", re.I)


def load_entries(manifest_path: Path):
    doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or "sprites" not in doc or not isinstance(doc["sprites"], list):
        raise ValueError("sprite-manifest.json precisa conter uma lista 'sprites'")
    entries = doc["sprites"]
    return doc, [e for e in entries if isinstance(e, dict) and e.get("file")]


def label(entry):
    return " ".join(str(entry.get(k, "")) for k in ("name", "source_bundle", "file"))


def image_path(entry, source_dir: Path) -> Path | None:
    # Manifest files are emitted as basenames by unitypy_export_sprites.py.
    name = Path(str(entry.get("file", ""))).name
    candidate = source_dir / name
    return candidate if candidate.is_file() else None


def best(entries, pattern, source_dir, exclude=None, largest=False):
    candidates = []
    exclude = exclude or set()
    for entry in entries:
        p = image_path(entry, source_dir)
        if p is None or p.name in exclude:
            continue
        text = label(entry)
        if pattern.search(text):
            area = int(entry.get("width", 0) or 0) * int(entry.get("height", 0) or 0)
            # Prefer a semantically specific name over a generic bundle match.
            score = sum(2 for token in pattern.pattern.split("|") if token.lower() in text.lower())
            candidates.append((score, area, text.lower(), entry, p))
    if not candidates:
        return None
    candidates.sort(key=lambda x: ((x[0], x[1]) if largest else (x[0], -x[1]), x[2]), reverse=True)
    return candidates[0][3], candidates[0][4]


def prepare_input_png(source: Path, cache_dir: Path, width=None, height=None):
    """Resize oversized art to the 3DS tex3ds 1024x1024 input limit."""
    if width and height and int(width) <= 1024 and int(height) <= 1024:
        return source, False
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError("Pillow is required to downscale textures larger than 1024px; install Pillow.") from exc
    with Image.open(source) as image:
        width, height = image.size
        if width <= 1024 and height <= 1024:
            return source, False
        scale = min(1024.0 / width, 1024.0 / height)
        size = (max(1, int(round(width * scale))), max(1, int(round(height * scale))))
        cache_dir.mkdir(parents=True, exist_ok=True)
        target = cache_dir / (source.stem + "_3ds.png")
        image.convert("RGBA").resize(size, Image.Resampling.LANCZOS).save(target, format="PNG")
        return target, True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--manifest", required=True, type=Path)
    ap.add_argument("--source-dir", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path,
                    help="Root of the generated sdmc/3ds/Cuphead3DS directory")
    ap.add_argument("--tex3ds", default="tex3ds")
    args = ap.parse_args(argv)
    manifest_path = args.manifest.resolve()
    source_dir = args.source_dir.resolve()
    output = args.output.resolve()
    if not manifest_path.is_file():
        ap.error("Manifesto não encontrado: " + str(manifest_path))
    if not source_dir.is_dir():
        ap.error("Pasta de PNGs não encontrada: " + str(source_dir))
    _, entries = load_entries(manifest_path)
    output.mkdir(parents=True, exist_ok=True)

    selected = []
    used = set()

    def add(key, chosen):
        if not chosen:
            return
        entry, png = chosen
        used.add(png.name)
        selected.append({"key": key, "name": entry.get("name", ""),
                         "source_bundle": entry.get("source_bundle", ""),
                         "png": png.name, "width": entry.get("width"),
                         "height": entry.get("height")})

    player_entries = [e for e in entries if PLAYER.search(label(e)) and image_path(e, source_dir)]
    for anim, pattern in ANIMATIONS.items():
        frames = []
        for entry in player_entries:
            if pattern.search(label(entry)):
                p = image_path(entry, source_dir)
                if p and p.name not in used:
                    frames.append((entry, p))
        # Stable order by name/path_id to keep animation frames deterministic.
        frames.sort(key=lambda x: (str(x[0].get("name", "")).lower(),
                                   int(x[0].get("path_id", 0) or 0), x[1].name))
        for index, (entry, png) in enumerate(frames[:16]):
            key = f"player_{anim}_{index:02d}"
            add(key, (entry, png))

    # If names do not expose animation state, still stage the best Cuphead art
    # as an idle frame; do not fabricate run/jump/shoot frames.
    if not any(x["key"].startswith("player_idle_") for x in selected) and player_entries:
        choice = best(player_entries, re.compile(r".*", re.I), source_dir, largest=True)
        if choice:
            add("player_idle_00", choice)

    add("stage_bg", best(entries, BACKGROUND, source_dir, largest=True))
    add("ground", best(entries, GROUND, source_dir, exclude=used))
    add("shot", best(entries, PROJECTILE, source_dir, exclude=used))
    enemy_candidates = []
    for entry in entries:
        p = image_path(entry, source_dir)
        if p and ENEMY.search(label(entry)) and p.name not in used:
            enemy_candidates.append((entry, p))
    enemy_candidates.sort(key=lambda x: (str(x[0].get("name", "")).lower(), x[1].name))
    for i, pair in enumerate(enemy_candidates[:2]):
        add(f"enemy_{i}", pair)

    # Hearts are optional and may be a single sprite used for both states.
    add("hp_full", best(entries, HP_FULL, source_dir, exclude=used))
    if any(x["key"] == "hp_full" for x in selected):
        add("hp_empty", best(entries, re.compile(r"empty|off|disabled|heart", re.I),
                             source_dir, exclude=used))

    converted = {}
    resized = []
    cache_dir = output / ".source-png-cache"
    for item in selected:
        source_png = source_dir / item["png"]
        png, was_resized = prepare_input_png(source_png, cache_dir, item.get("width"), item.get("height"))
        if was_resized:
            resized.append({"png": item["png"], "converted_input": png.name,
                            "original_width": item.get("width"), "original_height": item.get("height")})
        target_name = item["key"] + ".t3x"
        target = output / target_name
        if item["png"] not in converted:
            proc = subprocess.run(
                [args.tex3ds, "-f", "rgba8888", "-z", "auto", "-o", str(target), str(png)],
                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
            )
            if proc.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
                raise RuntimeError(f"tex3ds falhou para {png.name}: {proc.stdout[-1500:]}")
            converted[item["png"]] = target_name
        else:
            shutil.copy2(output / converted[item["png"]], target)

    anim_lines = []
    for item in selected:
        match = re.match(r"player_(idle|run|jump|shoot|hit)_(\d+)$", item["key"])
        if match:
            anim_lines.append(f"{match.group(1)}|{item['key']}.t3x")
    (output / "cuphead-preview-animations.txt").write_text(
        "\n".join(anim_lines) + ("\n" if anim_lines else ""), encoding="utf-8")

    map_keys = {"stage_bg", "ground", "shot", "enemy_0", "enemy_1", "hp_full", "hp_empty"}
    map_lines = [f"{x['key']}|{x['key']}.t3x" for x in selected if x["key"] in map_keys]
    (output / "beta-sprite-map.txt").write_text(
        "# Generated only from verified exported Cuphead sprites\n" +
        "\n".join(map_lines) + ("\n" if map_lines else ""), encoding="utf-8")

    report = {
        "schema": 1,
        "source_manifest": str(manifest_path),
        "source_png_directory": str(source_dir),
        "output_directory": str(output),
        "selected_count": len(selected),
        "converted_count": len(converted),
        "resized_count": len(resized),
        "resized": resized,
        "selected": selected,
        "animation_frames": {a: sum(1 for x in selected if x["key"].startswith("player_" + a + "_"))
                             for a in ANIMATIONS},
        "missing": [k for k in ("stage_bg", "ground", "shot", "enemy_0", "enemy_1",
                                "hp_full", "hp_empty") if not any(x["key"] == k for x in selected)],
        "note": "Name-based selection; inspect the report and replace ambiguous matches. Missing assets use runtime fallbacks."
    }
    (output / "cuphead-beta-sprite-selection.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    if cache_dir.exists():
        shutil.rmtree(cache_dir)
    print(json.dumps({"selected": len(selected), "converted": len(converted),
                      "resized": len(resized), "animations": report["animation_frames"], "missing": report["missing"]},
                     indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
