#!/usr/bin/env python3
"""Diagnostic-driven Cuphead player-asset builder for the native 3DS preview.

This deliberately exports only the verified player animation frames from
StreamingAssets/AssetBundles/atlas_player. It does not pretend to rebuild
Unity scenes or provide the complete Cuphead game runtime.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import shutil
import subprocess
import sys
import time

try:
    import UnityPy
except ImportError:
    UnityPy = None

ANIMATIONS = {
    "idle": re.compile(r"^cuphead_idle_(\d+)$"),
    "run": re.compile(r"^cuphead_run_(\d+)$"),
    "jump": re.compile(r"^cuphead_jump_(\d+)$"),
    "shoot": re.compile(r"^cuphead_shoot_straight_(\d+)$"),
}
EXPECTED = {"idle": 5, "run": 16, "jump": 8, "shoot": 3}


def locate_data(path: pathlib.Path) -> pathlib.Path:
    path = path.expanduser().resolve()
    if (path / "Cuphead_Data").is_dir():
        return path / "Cuphead_Data"
    if path.name.lower() == "cuphead_data" and path.is_dir():
        return path
    raise ValueError("Selecione a pasta que contém Cuphead_Data.")


def sprite_group(name: str):
    for group, pattern in ANIMATIONS.items():
        match = pattern.fullmatch(name)
        if match:
            return group, int(match.group(1))
    return None, None


def discover_player_sprites(bundle: pathlib.Path):
    if UnityPy is None:
        raise RuntimeError("UnityPy ausente. Execute: py -m pip install UnityPy Pillow")
    env = UnityPy.load(str(bundle))
    found = {key: [] for key in ANIMATIONS}
    errors = []
    for obj in env.objects:
        if getattr(getattr(obj, "type", None), "name", "") != "Sprite":
            continue
        try:
            item = obj.read()
            name = str(obj.peek_name() or getattr(item, "m_Name", "") or "")
            group, frame = sprite_group(name)
            if group is not None:
                found[group].append((frame, name, obj, item))
        except Exception as exc:
            errors.append({"path_id": str(getattr(obj, "path_id", "")), "error": str(exc)[:400]})
    for group in found:
        found[group].sort(key=lambda row: row[0])
    return found, errors


def export_player_sprites(found, png_dir: pathlib.Path):
    png_dir.mkdir(parents=True, exist_ok=True)
    manifest = []
    for group in ("idle", "run", "jump", "shoot"):
        for frame, name, _obj, item in found[group]:
            image = item.image
            if image is None or not callable(getattr(image, "save", None)):
                raise RuntimeError("Sprite sem imagem PIL válida: " + name)
            filename = "{}_{:04d}.png".format(group, frame)
            target = png_dir / filename
            image.save(target, format="PNG")
            manifest.append({
                "animation": group, "frame": frame, "name": name,
                "file": filename, "width": int(image.width), "height": int(image.height)
            })
    return manifest


def convert_textures(manifest, png_dir, t3x_dir, tex3ds):
    t3x_dir.mkdir(parents=True, exist_ok=True)
    converted = []
    for item in manifest:
        source = png_dir / item["file"]
        target = t3x_dir / (source.stem + ".t3x")
        proc = subprocess.run([str(tex3ds), "-i", str(source), "-o", str(target)],
                              capture_output=True, text=True)
        if proc.returncode != 0 or not target.is_file():
            raise RuntimeError("tex3ds falhou em {}: {}".format(source.name, proc.stderr[-1200:]))
        converted.append({**item, "file": target.name})
    return converted


def stage_sd(converted, t3x_dir, sd_root):
    sd_root.mkdir(parents=True, exist_ok=True)
    lines = []
    counts = {key: 0 for key in ANIMATIONS}
    for item in converted:
        source = t3x_dir / item["file"]
        shutil.copy2(source, sd_root / source.name)
        lines.append("{}|{}".format(item["animation"], source.name))
        counts[item["animation"]] += 1
    (sd_root / "cuphead-preview-animations.txt").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )
    (sd_root / "README.txt").write_text(
        "Cuphead 3DS asset preview package. Copy this folder to sdmc:/3ds/Cuphead3DS/.\n"
        "Run cuphead_preview.3dsx from Homebrew Menu. This is an asset/rendering and "
        "input prototype, not the complete Cuphead game.\n", encoding="utf-8"
    )
    return counts


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game", help="Cuphead installation folder or Cuphead_Data")
    parser.add_argument("--output", default="build/cuphead-player-build")
    parser.add_argument("--tex3ds", default=shutil.which("tex3ds"))
    parser.add_argument("--preview-3dsx", default="")
    parser.add_argument("--build-preview", action="store_true",
                        help="Compile cuphead_preview with make and DEVKITARM")
    parser.add_argument("--allow-partial", action="store_true",
                        help="Continue when one or more expected animation groups are incomplete")
    args = parser.parse_args(argv)

    started = time.time()
    output = pathlib.Path(args.output).expanduser().resolve()
    try:
        data = locate_data(pathlib.Path(args.game))
        bundle = data / "StreamingAssets" / "AssetBundles" / "atlas_player"
        if not bundle.is_file():
            raise FileNotFoundError("AssetBundle atlas_player não encontrado: " + str(bundle))
        if not args.tex3ds or not pathlib.Path(args.tex3ds).is_file():
            raise FileNotFoundError("tex3ds.exe não encontrado. Instale devkitPro ou informe --tex3ds.")
        output.mkdir(parents=True, exist_ok=True)
        print("[1/5] Lendo atlas_player com UnityPy...", flush=True)
        found, errors = discover_player_sprites(bundle)
        discovered = {key: len(value) for key, value in found.items()}
        print("Frames encontrados:", json.dumps(discovered), flush=True)
        missing = {key: EXPECTED[key] - discovered[key] for key in EXPECTED
                   if discovered[key] < EXPECTED[key]}
        if missing and not args.allow_partial:
            raise RuntimeError("Atlas incompleto para as animações esperadas: " + json.dumps(missing))
        print("[2/5] Exportando sprites PNG...", flush=True)
        manifest = export_player_sprites(found, output / "png")
        (output / "cuphead-player-sprites.json").write_text(
            json.dumps({"source_bundle": str(bundle), "discovered": discovered,
                        "exported": manifest, "read_errors": errors},
                       indent=2, ensure_ascii=False), encoding="utf-8")
        print("[3/5] Convertendo PNG para T3X...", flush=True)
        converted = convert_textures(manifest, output / "png", output / "t3x", args.tex3ds)
        print("[4/5] Preparando estrutura da SD...", flush=True)
        sd_root = output / "sdcard" / "3ds" / "Cuphead3DS"
        counts = stage_sd(converted, output / "t3x", sd_root)

        preview_path = pathlib.Path(args.preview_3dsx) if args.preview_3dsx else None
        native = {"built": False, "path": None, "reason": "preview 3DSX não fornecido"}
        if args.build_preview:
            if not shutil.which("make"):
                raise RuntimeError("make não encontrado no PATH.")
            if not __import__("os").environ.get("DEVKITARM"):
                raise RuntimeError("DEVKITARM não configurado.")
            repo = pathlib.Path(__file__).resolve().parents[2]
            proc = subprocess.run(["make", "-C", str(repo / "cuphead_preview")])
            built = repo / "cuphead_preview" / "cuphead_preview.3dsx"
            if proc.returncode or not built.is_file():
                raise RuntimeError("Falha ao compilar cuphead_preview.3dsx.")
            preview_path = built
        if preview_path and preview_path.is_file():
            target = sd_root / "cuphead_preview.3dsx"
            shutil.copy2(preview_path, target)
            native = {"built": bool(args.build_preview), "path": str(target), "reason": None}

        report = {
            "schema": 1, "game": "Cuphead", "status": "assets_ready",
            "unity_version": "2017.4.9f1", "source_bundle": str(bundle),
            "sprites_discovered": discovered, "sprites_exported": len(manifest),
            "textures_converted": len(converted), "animation_counts_staged": counts,
            "missing_expected_frames": missing, "unity_read_errors": errors[:50],
            "sd_package": str(output / "sdcard"), "native_preview": native,
            "elapsed_seconds": round(time.time() - started, 2),
            "limitations": [
                "This builder prepares verified player sprites and a native preview package.",
                "It does not reconstruct Unity scenes, MonoBehaviour gameplay, enemies, bosses, physics, audio, or progression.",
                "It does not produce a playable full-game CIA."
            ]
        }
        (output / "cuphead-build-report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print("[5/5] Concluído. Relatório:", output / "cuphead-build-report.json")
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    except Exception as exc:
        report = {"schema": 1, "game": "Cuphead", "status": "blocked",
                  "error": str(exc), "elapsed_seconds": round(time.time() - started, 2)}
        output.mkdir(parents=True, exist_ok=True)
        (output / "cuphead-build-report.json").write_text(
            json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print("BUILD BLOQUEADO:", str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
