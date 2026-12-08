#!/usr/bin/env python3
"""Select real Cuphead PNG exports, convert them to T3X, and stage an SD-card tree.

The selector is deliberately evidence-driven: it only writes entries backed by
an exported PNG in sprite-manifest.json. Missing categories remain absent and
the native renderer keeps its fallback geometry.
"""
from __future__ import annotations

import argparse
import array
import binascii
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import wave
import zlib
from pathlib import Path

def token_pattern(*words):
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(re.escape(x) for x in words) + r")(?![a-z0-9])", re.I)


PLAYER_NAME = token_pattern("cuphead")
PLAYER_BUNDLE = re.compile(r"^atlas_player$", re.I)
PLAYER_EXCLUDE = re.compile(r"world_map|plane|dust|fx|shadow|parry|intro|super|ghost|revive|mask|outline|icon|portrait|cutscene|cinema|ending|menu|map|achievement|mugman|spread|weapon|heart|duck|ex_", re.I)
CUTSCENE = re.compile(r"cutscene|cinema|ending|intro|portrait|dialogue|whites", re.I)
ANIMATIONS = {
    "idle": token_pattern("idle", "stand", "neutral", "wait"),
    "run": token_pattern("run", "walk"),
    "jump": token_pattern("jump", "fall", "land"),
    "shoot": token_pattern("shoot"),
    "hit": token_pattern("hit", "hurt"),
}
ROOTPACK = token_pattern("rootpack", "veggie", "veggies", "veggieslevel", "vegetable", "potato", "onion", "carrot", "garden", "farm", "botanic")
ENEMY = token_pattern("potato", "onion", "carrot", "veggie", "veggies", "vegetable", "rootpack", "enemy", "boss", "minion", "frog", "slime")
ENEMY_PROJECTILE = re.compile(r"enemy[_ -]?bullet|blimp|smoke|trail|impact|popcornfx", re.I)
BACKGROUND = token_pattern("background", "bg", "stage", "level", "world", "horizon", "sky", "scene")
GROUND = token_pattern("ground", "floor", "platform", "terrain", "tile", "grass")
PROJECTILE = re.compile(r"weapon_peashot_main_[0-9]+", re.I)
HP_FULL = token_pattern("heart_full", "health_full", "hp_full", "life_full")
UNRELATED_STAGE = re.compile(r"baroness|bee|devil|casino|cowgirl|pirate|dragon|carnival|cala|sally|saltbaker|moonshine|cagney|hilda|grim|dr.?kahl", re.I)
TITLE_BUNDLE = re.compile(r"^atlas_(?:title|title_assets|mdhr_logo)$", re.I)
AUDIO_CHOICES = {
    "menu_bgm": (re.compile(r"^bgm_title_screen$", re.I), re.compile(r"^bgm_map_world_1$", re.I),
                 re.compile(r"bgm_map_world_1", re.I)),
    "stage_bgm": (re.compile(r"^mus_botanicpanic$", re.I), re.compile(r"mus_botanicpanic", re.I),
                  re.compile(r"^bgm_level_veggies$", re.I), re.compile(r"bgm_level_veggies", re.I)),
    "shoot": (re.compile(r"player.*shoot|shoot.*player|weapon.*shoot", re.I),
              re.compile(r"(?:sfx|sound|audio).*(?:shoot|fire)|(?:shoot|fire).*(?:sfx|sound)", re.I)),
    "jump": (re.compile(r"player.*jump|jump.*player", re.I),
             re.compile(r"(?:sfx|sound|audio).*jump|jump.*(?:sfx|sound)", re.I)),
    "hit": (re.compile(r"player.*(?:hit|hurt|damage)|(?:hit|hurt|damage).*player", re.I),
            re.compile(r"(?:sfx|sound|audio).*(?:hit|hurt|damage)|(?:hit|hurt|damage).*(?:sfx|sound)", re.I)),
    "menu_select": (re.compile(r"(?:ui|menu).*(?:select|confirm)|(?:select|confirm).*(?:ui|menu)", re.I),
                    re.compile(r"(?:button|select|confirm).*(?:sfx|sound)|(?:sfx|sound).*(?:button|select|confirm)", re.I)),
}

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


def best(entries, pattern, source_dir, exclude=None, largest=False, reject=None):
    candidates = []
    exclude = exclude or set()
    for entry in entries:
        p = image_path(entry, source_dir)
        if p is None or p.name in exclude:
            continue
        text = label(entry)
        if reject and reject.search(text):
            continue
        if pattern.search(text):
            area = int(entry.get("width", 0) or 0) * int(entry.get("height", 0) or 0)
            # Prefer a semantically specific name over a generic bundle match.
            score = sum(2 for token in pattern.pattern.split("|") if token.lower() in text.lower())
            candidates.append((score, area, text.lower(), entry, p))
    if not candidates:
        return None
    candidates.sort(key=lambda x: ((x[0], x[1]) if largest else (x[0], -x[1]), x[2]), reverse=True)
    return candidates[0][3], candidates[0][4]


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    body = kind + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", binascii.crc32(body) & 0xffffffff)


def write_rgba_png(path: Path, width: int, height: int, pixels: bytes):
    """Write a non-interlaced 8-bit RGBA PNG using only Python's standard library."""
    if len(pixels) != width * height * 4:
        raise ValueError("RGBA pixel buffer size does not match dimensions")
    raw = b"".join(b"\0" + pixels[y * width * 4:(y + 1) * width * 4]
                   for y in range(height))
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + _png_chunk(b"IHDR", ihdr) +
                     _png_chunk(b"IDAT", zlib.compress(raw, 6)) +
                     _png_chunk(b"IEND", b""))


def read_png_rgba(path: Path):
    """Decode common 8-bit PNG color types (RGB/RGBA/gray/gray-alpha/palette)."""
    data = path.read_bytes()
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Not a PNG file: " + str(path))
    pos = 8
    width = height = bit_depth = color_type = interlace = None
    compressed = bytearray()
    palette = None
    transparency = b""
    while pos + 12 <= len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            width, height, bit_depth, color_type, comp, filt, interlace = struct.unpack(">IIBBBBB", chunk)
            if comp != 0 or filt != 0:
                raise ValueError("Unsupported PNG compression/filter method")
        elif kind == b"IDAT":
            compressed.extend(chunk)
        elif kind == b"PLTE":
            palette = chunk
        elif kind == b"tRNS":
            transparency = chunk
        elif kind == b"IEND":
            break
    if not width or not height or bit_depth != 8 or interlace != 0:
        raise ValueError("Only non-interlaced 8-bit PNGs are supported for resizing")
    channels = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}.get(color_type)
    if channels is None or (color_type == 3 and not palette):
        raise ValueError("Unsupported PNG color type")
    bpp = channels
    row_bytes = width * channels
    raw = zlib.decompress(bytes(compressed))
    if len(raw) != height * (row_bytes + 1):
        raise ValueError("Unexpected decompressed PNG data length")
    rows = []
    previous = bytearray(row_bytes)
    cursor = 0
    for _ in range(height):
        filt = raw[cursor]
        scan = bytearray(raw[cursor + 1:cursor + 1 + row_bytes])
        cursor += row_bytes + 1
        for i in range(row_bytes):
            left = scan[i - bpp] if i >= bpp else 0
            up = previous[i]
            upper_left = previous[i - bpp] if i >= bpp else 0
            if filt == 1:
                predictor = left
            elif filt == 2:
                predictor = up
            elif filt == 3:
                predictor = (left + up) // 2
            elif filt == 4:
                p = left + up - upper_left
                pa, pb, pc = abs(p - left), abs(p - up), abs(p - upper_left)
                predictor = left if pa <= pb and pa <= pc else up if pb <= pc else upper_left
            elif filt == 0:
                predictor = 0
            else:
                raise ValueError("Unsupported PNG row filter")
            scan[i] = (scan[i] + predictor) & 255
        rows.append(scan)
        previous = scan

    rgba = bytearray(width * height * 4)
    out = 0
    for row in rows:
        if color_type == 6:
            rgba[out:out + width * 4] = row
            out += width * 4
        elif color_type == 2:
            for i in range(0, len(row), 3):
                rgba[out:out + 4] = bytes((row[i], row[i + 1], row[i + 2], 255))
                out += 4
        elif color_type == 0:
            for value in row:
                rgba[out:out + 4] = bytes((value, value, value, 255))
                out += 4
        elif color_type == 4:
            for i in range(0, len(row), 2):
                value, alpha = row[i], row[i + 1]
                rgba[out:out + 4] = bytes((value, value, value, alpha))
                out += 4
        else:
            for index in row:
                p = index * 3
                if p + 2 >= len(palette):
                    raise ValueError("PNG palette index out of range")
                alpha = transparency[index] if index < len(transparency) else 255
                rgba[out:out + 4] = bytes((palette[p], palette[p + 1], palette[p + 2], alpha))
                out += 4
    return width, height, bytes(rgba)


def resize_png_to_3ds(source: Path, target: Path, max_dimension=1024):
    """Bilinearly resize PNG art while preserving aspect ratio within the requested limit."""
    width, height, pixels = read_png_rgba(source)
    scale = min(float(max_dimension) / width, float(max_dimension) / height)
    out_w = max(1, int(round(width * scale)))
    out_h = max(1, int(round(height * scale)))
    resized = bytearray(out_w * out_h * 4)
    for y in range(out_h):
        sy = max(0.0, min(height - 1.0, (y + 0.5) * height / out_h - 0.5))
        y0 = int(math.floor(sy))
        y1 = min(height - 1, y0 + 1)
        fy = sy - y0
        for x in range(out_w):
            sx = max(0.0, min(width - 1.0, (x + 0.5) * width / out_w - 0.5))
            x0 = int(math.floor(sx))
            x1 = min(width - 1, x0 + 1)
            fx = sx - x0
            dst = (y * out_w + x) * 4
            p00 = (y0 * width + x0) * 4
            p10 = (y0 * width + x1) * 4
            p01 = (y1 * width + x0) * 4
            p11 = (y1 * width + x1) * 4
            for channel in range(4):
                top = pixels[p00 + channel] * (1.0 - fx) + pixels[p10 + channel] * fx
                bottom = pixels[p01 + channel] * (1.0 - fx) + pixels[p11 + channel] * fx
                resized[dst + channel] = max(0, min(255, int(round(top * (1.0 - fy) + bottom * fy))))
    write_rgba_png(target, out_w, out_h, bytes(resized))
    return width, height, out_w, out_h


def prepare_input_png(source: Path, cache_dir: Path, width=None, height=None, max_dimension=1024):
    """Resize art to a per-resource texture budget before conversion."""
    if width and height and int(width) <= max_dimension and int(height) <= max_dimension:
        return source, False
    # Missing or oversized dimensions are checked against the actual PNG header.
    if width and height and int(width) > 0 and int(height) > 0:
        original_width, original_height = int(width), int(height)
    else:
        original_width, original_height, _ = read_png_rgba(source)
    if original_width <= max_dimension and original_height <= max_dimension:
        return source, False
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / (source.stem + "_3ds.png")
    resize_png_to_3ds(source, target, max_dimension=max_dimension)
    return target, True



def compact_wav_22050_mono16(source: Path, target: Path):
    """Downmix and resample PCM WAV to 22.05 kHz mono PCM16 for NDSP."""
    with wave.open(str(source), "rb") as wav:
        channels = wav.getnchannels()
        sample_width = wav.getsampwidth()
        rate = wav.getframerate()
        frames = wav.getnframes()
        if wav.getcomptype() != "NONE" or channels not in (1, 2) or sample_width not in (1, 2):
            return False
        raw = wav.readframes(frames)
    frame_bytes = channels * sample_width
    frames = len(raw) // frame_bytes
    if frames <= 0 or rate <= 0:
        return False
    step = max(1, int(round(rate / 22050.0)))
    out = array.array("h")
    if sample_width == 2:
        values = array.array("h")
        values.frombytes(raw)
        if sys.byteorder != "little":
            values.byteswap()
        for start in range(0, frames, step):
            total = 0
            count = 0
            for frame_index in range(start, min(frames, start + step)):
                offset = frame_index * channels
                total += sum(values[offset:offset + channels])
                count += channels
            out.append(max(-32768, min(32767, int(total / max(1, count)))))
    else:
        for start in range(0, frames, step):
            total = 0
            count = 0
            for frame_index in range(start, min(frames, start + step)):
                offset = frame_index * channels
                total += sum(raw[offset:offset + channels]) - 128 * channels
                count += channels
            sample = int(total / max(1, count))
            out.append(max(-32768, min(32767, sample << 8)))
    if sys.byteorder != "little":
        out.byteswap()
    target.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(target), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(22050)
        wav.writeframes(out.tobytes())
    return True

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--manifest", required=True, type=Path)
    ap.add_argument("--source-dir", required=True, type=Path)
    ap.add_argument("--output", required=True, type=Path,
                    help="Root of the generated sdmc/3ds/Cuphead3DS directory")
    ap.add_argument("--tex3ds", default="tex3ds")
    ap.add_argument("--audio-manifest", type=Path)
    ap.add_argument("--audio-source-dir", type=Path)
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

    player_entries = [e for e in entries
                      if PLAYER_NAME.search(str(e.get("name", "")))
                      and not PLAYER_EXCLUDE.search(label(e))
                      and not CUTSCENE.search(label(e))
                      and image_path(e, source_dir)]
    for anim, pattern in ANIMATIONS.items():
        frames = []
        for entry in player_entries:
            entry_label = label(entry)
            if anim == "run" and re.search(r"run[_ -]?shoot", entry_label, re.I):
                continue
            if anim == "shoot" and re.search(r"peashot|weapon_|run[_ -]?shoot", entry_label, re.I):
                continue
            if anim == "jump" and re.search(r"dust|shadow|fx", entry_label, re.I):
                continue
            if anim == "idle" and re.search(r"duck|world_map", entry_label, re.I):
                continue
            if pattern.search(entry_label):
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

    stage_backgrounds = [e for e in entries
                         if str(e.get("source_bundle", "")).lower() == "atlas_veggieslevel_bg"]
    # Botanic Panic is assembled from the original sky, cloud, tree/fence and
    # soil-strip layers instead of stretching one unrelated sprite as a backdrop.
    add("stage_bg", best(stage_backgrounds, re.compile(r"veggie_bg_0012", re.I), source_dir, largest=True))
    add("ground", best(stage_backgrounds, re.compile(r"veggie_bg_0004", re.I), source_dir, largest=True))
    add("stage_decor_0", best(stage_backgrounds, re.compile(r"veggie_bg_0010", re.I), source_dir, largest=True))
    add("stage_decor_1", best(stage_backgrounds, re.compile(r"veggie_bg_0001", re.I), source_dir, largest=True))
    add("stage_cloud_0", best(stage_backgrounds, re.compile(r"veggie_bg_clouds_0001", re.I), source_dir, largest=True))
    add("stage_cloud_1", best(stage_backgrounds, re.compile(r"veggie_bg_clouds_0005", re.I), source_dir, largest=True))
    title_entries = [e for e in entries if TITLE_BUNDLE.search(str(e.get("source_bundle", "")))]
    title_backgrounds = [e for e in title_entries
                         if str(e.get("source_bundle", "")).lower() == "atlas_title_assets"]
    add("menu_bg", best(title_backgrounds, re.compile(r"title_screen_background", re.I),
                        source_dir, largest=True))
    # The title background already contains the original Cuphead wordmark;
    # avoid layering a red MDHR logo atlas frame over it.
    add("shot", best([e for e in entries
                       if (PLAYER_BUNDLE.search(str(e.get("source_bundle", ""))) or
                           PLAYER_NAME.search(str(e.get("name", ""))))],
                      PROJECTILE, source_dir, exclude=used, reject=ENEMY_PROJECTILE))
    enemy_candidates = []
    potato_idle = re.compile(r"veggie_potato_idle_[0-9]+", re.I)
    for entry in entries:
        p = image_path(entry, source_dir)
        if p and potato_idle.search(str(entry.get("name", ""))) and not ENEMY_PROJECTILE.search(label(entry)) and p.name not in used:
            enemy_candidates.append((entry, p))
    enemy_candidates.sort(key=lambda x: (str(x[0].get("name", "")).lower(), x[1].name))
    for i, pair in enumerate(enemy_candidates[:2]):
        add(f"enemy_{i}", pair)

    # Hearts are optional and may be a single sprite used for both states.
    add("hp_full", best(entries, HP_FULL, source_dir, exclude=used))
    if any(x["key"] == "hp_full" for x in selected):
        add("hp_empty", best(entries, token_pattern("heart_empty", "health_empty", "hp_empty", "life_empty"),
                             source_dir, exclude=used))

    converted = {}
    resized = []
    cache_dir = output / ".source-png-cache"
    for item in selected:
        source_png = source_dir / item["png"]
        texture_budget = 512 if item["key"] in {"stage_bg", "ground", "menu_bg"} else 256 if item["key"].startswith(("stage_decor_", "stage_cloud_")) else 1024
        png, was_resized = prepare_input_png(source_png, cache_dir, item.get("width"), item.get("height"),
                                             max_dimension=texture_budget)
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

    map_keys = {"stage_bg", "ground", "stage_decor_0", "stage_decor_1", "stage_cloud_0", "stage_cloud_1", "shot", "enemy_0", "enemy_1", "hp_full", "hp_empty", "menu_bg", "menu_logo"}
    map_lines = [f"{x['key']}|{x['key']}.t3x" for x in selected if x["key"] in map_keys]
    (output / "beta-sprite-map.txt").write_text(
        "# Generated only from verified exported Cuphead sprites\n" +
        "\n".join(map_lines) + ("\n" if map_lines else ""), encoding="utf-8")

    audio_selected = []
    audio_map = []
    if args.audio_manifest and args.audio_source_dir:
        audio_doc = json.loads(args.audio_manifest.read_text(encoding="utf-8"))
        audio_dir = args.audio_source_dir.resolve()
        staged_audio_dir = output / "audio"
        staged_audio_dir.mkdir(parents=True, exist_ok=True)
        audio_samples = audio_doc.get("samples", [])
        for key, patterns in AUDIO_CHOICES.items():
            candidates = []
            for sample in audio_samples:
                if str(sample.get("format", "")).lower() != "wav":
                    continue
                source = audio_dir / Path(str(sample.get("file", ""))).name
                if not source.is_file():
                    continue
                name = str(sample.get("name", ""))
                rank = next((i for i, pattern in enumerate(patterns) if pattern.search(name)), None)
                if rank is not None:
                    candidates.append((rank, name.lower(), source, sample))
            if not candidates:
                continue
            candidates.sort(key=lambda item: (item[0], item[1]))
            _, _, source, sample = candidates[0]
            target_name = key + ".wav"
            target = staged_audio_dir / target_name
            if not compact_wav_22050_mono16(source, target):
                shutil.copy2(source, target)
            audio_map.append(f"{key}|audio/{target_name}")
            audio_selected.append({"key": key, "name": sample.get("name"),
                                   "source_file": source.name, "staged_file": "audio/" + target_name,
                                   "source_bytes": source.stat().st_size, "bytes": target.stat().st_size})
        (output / "cuphead-audio-map.txt").write_text(
            "# Selected original WAV clips; unsupported/missing clips remain silent\n" +
            "\n".join(audio_map) + ("\n" if audio_map else ""), encoding="utf-8")

    report = {
        "schema": 1,
        "source_manifest": str(manifest_path),
        "source_png_directory": str(source_dir),
        "output_directory": str(output),
        "selected_count": len(selected),
        "audio_selected": audio_selected,
        "converted_count": len(converted),
        "resized_count": len(resized),
        "resized": resized,
        "selected": selected,
        "animation_frames": {a: sum(1 for x in selected if x["key"].startswith("player_" + a + "_"))
                             for a in ANIMATIONS},
        "missing": [k for k in ("stage_bg", "ground", "shot", "enemy_0", "enemy_1",
                                "hp_full", "hp_empty", "menu_bg", "stage_decor_0", "stage_decor_1", "stage_cloud_0", "stage_cloud_1") if not any(x["key"] == k for x in selected)],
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
