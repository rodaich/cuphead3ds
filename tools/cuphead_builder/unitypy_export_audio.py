#!/usr/bin/env python3
"""Export selected Unity AudioClip objects to WAV/OGG/M4A files with a manifest."""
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
    return sorted(p for p in root.rglob("*") if p.is_file() and (
        p.suffix.lower() in (".assets", ".bundle", ".assetbundle", ".resource") or not p.suffix
    ))


def safe_name(value):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", str(value)).strip("._") or "audio"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input")
    ap.add_argument("-o", "--output", default="build/cuphead-audio")
    ap.add_argument("--contains", action="append", default=[])
    ap.add_argument("--max", type=int, default=100)
    a = ap.parse_args(argv)
    root = pathlib.Path(a.input).expanduser().resolve()
    if not root.exists():
        ap.error("Input path does not exist")
    out = pathlib.Path(a.output)
    out.mkdir(parents=True, exist_ok=True)
    patterns = [x.lower() for x in a.contains]
    exported, errors, seen = [], [], set()
    matched = 0
    for path in candidates(root):
        try:
            env = UnityPy.load(str(path))
        except Exception as exc:
            errors.append({"bundle": path.name, "stage": "load", "error": str(exc)[:300]})
            continue
        for obj in env.objects:
            if getattr(obj.type, "name", str(obj.type)) != "AudioClip":
                continue
            try:
                clip = obj.parse_as_object()
                name = str(getattr(clip, "m_Name", "") or obj.peek_name() or "audio")
                if patterns and not any(p in (name + " " + path.name).lower() for p in patterns):
                    continue
                matched += 1
                identity = (path.name, int(getattr(obj, "path_id", 0)))
                if identity in seen:
                    continue
                seen.add(identity)
                samples = clip.samples
                if not samples:
                    continue
                for sample_name, data in samples.items():
                    raw = bytes(data)
                    ext = ".wav" if raw[:4] == b"RIFF" else ".ogg" if raw[:4] == b"OggS" else ".m4a" if raw[4:8] == b"ftyp" else ".bin"
                    stem = safe_name(name)
                    target = out / (stem + ext)
                    suffix = 1
                    while target.exists():
                        target = out / (stem + "_" + str(suffix) + ext)
                        suffix += 1
                    target.write_bytes(raw)
                    exported.append({
                        "name": name, "sample_name": str(sample_name), "file": target.name,
                        "format": ext.lstrip("."), "bytes": len(raw),
                        "source_bundle": path.name, "path_id": identity[1],
                    })
                if len(seen) >= max(1, a.max):
                    break
            except Exception as exc:
                errors.append({
                    "bundle": path.name, "path_id": int(getattr(obj, "path_id", 0)),
                    "stage": "decode_audio", "error": str(exc)[:500],
                    "traceback": traceback.format_exc(limit=3)[-1000:],
                })
        if len(seen) >= max(1, a.max):
            break
    report = {
        "schema": 1, "source": str(root), "audio_clips_matched": matched,
        "clips_exported": len(seen), "samples_exported": len(exported),
        "errors": errors[:300], "samples": exported,
    }
    (out / "audio-manifest.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("audio_clips_matched", "clips_exported", "samples_exported")}, indent=2))
    if not exported:
        print("No audio samples exported; inspect audio-manifest.json")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
