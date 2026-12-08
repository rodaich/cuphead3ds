#!/usr/bin/env python3
"""Build a capped functional sprite manifest for the first Cuphead 3DS beta."""
import argparse
import json
import re
from pathlib import Path

RULES = {
    "player": re.compile(r"(cuphead|mugman|player|char|run|idle|jump|shoot|aim|parry|hit)", re.I),
    "projectile_vfx": re.compile(r"(bullet|shot|peashot|spread|spark|muzzle|dust|smoke|fx|vfx|burst|hit_fx)", re.I),
    "enemy_boss": re.compile(r"(enemy|mob|minion|boss|veggie|potato|onion|carrot|slime|acorn|flower|cagney|goopy|hilda)", re.I),
    "stage_platform": re.compile(r"(bg|background|ground|floor|platform|plat|tile|tree|bush|cloud|horizon|terrain)", re.I),
    "hud_ui": re.compile(r"(hud|ui|hp|health|card|super|gauge|font|icon|menu|ready|wallop)", re.I),
}

def extract_entries(raw):
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        for key in ("sprites", "entries", "items", "assets"):
            if isinstance(raw.get(key), list):
                return raw[key]
    raise ValueError("Formato inesperado em sprite-manifest.json")

def sprite_label(entry):
    if isinstance(entry, str):
        return entry
    for field in ("name", "id", "sprite", "path", "texture"):
        if isinstance(entry.get(field), str) and entry[field]:
            return entry[field]
    return json.dumps(entry, ensure_ascii=False)

def classify(label):
    for category, pattern in RULES.items():
        if pattern.search(label):
            return category
    return "other"

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path("intake/beta-sprites/sprite-manifest.json"))
    parser.add_argument("--output", type=Path, default=Path("intake/beta-sprites/beta-playable-manifest.json"))
    parser.add_argument("--max-per-category", type=int, default=80)
    args = parser.parse_args()
    raw = json.loads(args.input.read_text(encoding="utf-8"))
    entries = extract_entries(raw)
    buckets = {k: [] for k in list(RULES) + ["other"]}
    for entry in entries:
        label = sprite_label(entry)
        cat = classify(label)
        if len(buckets[cat]) < args.max_per_category:
            buckets[cat].append({"label": label, "category": cat, "raw": entry})
    selected = []
    for cat in ("player", "projectile_vfx", "enemy_boss", "stage_platform", "hud_ui"):
        selected.extend(buckets[cat])
    payload = {
        "total_input_entries": len(entries),
        "beta_selected_count": len(selected),
        "counts_by_bucket": {k: len(v) for k, v in buckets.items()},
        "sprites": selected,
        "source_manifest": str(args.input),
        "classification_note": "Name-based heuristic; inspect source_bundle and sprite dimensions before runtime use."
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Resumo:", json.dumps(payload["counts_by_bucket"], ensure_ascii=False))
    print("Selecionados:", len(selected))
    print("Salvo em:", args.output)

if __name__ == "__main__":
    main()
