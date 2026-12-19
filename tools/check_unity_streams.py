"""Read-only Unity 2017 scene and stream audit. Run from the data directory with UnityPy installed."""

import UnityPy
import collections
from pathlib import Path
import sys
import os

files = {}
pending = list(sys.argv[1:] or ["level0", "level1", "level2", "level12"])
while pending:
    n = pending.pop()
    if n in files:
        continue
    if Path(n).name != n or "/" in n or "\\" in n or ":" in n or not Path(n).is_file():
        raise SystemExit("Missing or invalid dependency: " + n)
    e = UnityPy.load(Path(n).read_bytes())
    files[n] = e.file
    for x in e.file.externals:
        if x.path.lower() not in (
            "resources/unity_builtin_extra",
            "library/unity default resources",
        ):
            pending.append(x.path)
sizes = {p.name: p.stat().st_size for p in Path(".").iterdir() if p.is_file()}
streams = collections.Counter()
bad = []
counts = collections.Counter()
for n, f in files.items():
    for o in f.objects.values():
        t = o.type.name
        if t not in ("Texture2D", "AudioClip", "Sprite"):
            continue
        d = o.read_typetree()
        counts[t] += 1
        if t == "Sprite":
            p = d["m_RD"]["texture"]
            i = p["m_FileID"]
            target = n if not i else f.externals[i - 1].path
            if p["m_PathID"] and (
                target not in files or p["m_PathID"] not in files[target].objects
            ):
                bad.append((n, target))
            continue
        p = d.get("m_StreamData") or d.get("m_Resource") or {}
        name = os.path.basename(p.get("path") or p.get("m_Source") or "")
        if not name:
            continue
        end = p.get("offset", p.get("m_Offset", 0)) + p.get("size", p.get("m_Size", 0))
        streams[name] += 1
        if end > sizes.get(name, -1):
            bad.append((name, end))
print(
    "Serialized files:",
    len(files),
    "objects:",
    dict(counts),
    "external ranges:",
    sum(streams.values()),
)
if bad:
    raise SystemExit(f"{len(bad)} unresolved references or ranges: {bad[:4]}")

if os.environ.get("CHECK_TEXTURES") == "1":
    from UnityPy.export.Texture2DConverter import parse_image_data

    decoded = 0
    for f in files.values():
        for o in f.objects.values():
            if o.type.name != "Texture2D":
                continue
            t = o.read()
            stream = t.m_StreamData
            if stream and stream.path:
                with open(os.path.basename(stream.path), "rb") as fp:
                    fp.seek(stream.offset)
                    payload = fp.read(stream.size)
            else:
                payload = t.image_data
            with parse_image_data(
                payload, t.m_Width, t.m_Height, t.m_TextureFormat, o.version, o.platform
            ) as img:
                img.load()
                if img.size != (t.m_Width, t.m_Height):
                    raise ValueError("Unexpected dimensions")
            decoded += 1
    print("Decoded textures:", decoded)
