"""Classify original Windows scene-0 callback entry order using private receipts."""

import itertools
import re
import sys
from pathlib import Path

from .cuphead_opening_time_observation import GAME_SHA, _read

LIMIT = 32
RT = re.compile(r"rt((?: -?(?:0|[1-9][0-9]{0,9})){11})")
ROW = re.compile(r"cuphead-opening-effect-entry-v2((?: -?(?:0|[1-9][0-9]{0,9})){8})")


def classify(root):
    try:
        return _classify(root)
    except FileNotFoundError:
        return "not_observed", 0
    except (OSError, ValueError):
        return "refused", 0


def _props(values):
    w,h,format_,filter_,wu,wv,srgb,samples,mips,dim,created = values
    if (not 0 < w <= 32768 or not 0 < h <= 32768 or
            not -1 <= format_ < 1024 or not -1 <= filter_ < 32 or not -1 <= min(wu,wv) <= max(wu,wv) < 32 or
            not 1 <= samples <= 64 or any(v not in (0,1) for v in (srgb,mips,dim,created))):
        raise ValueError("texture properties")
    return (format_==0 and filter_ in (0,1) and all(v in (0,1,2,3) for v in (wu,wv)) and
            not srgb and samples==1 and not mips and dim and created)


def _observed(root):
    identities = _read(root / "identity.private.txt", 512)
    fields = dict(line.split("=", 1) for line in identities)
    if (len(identities) != 3 or set(fields) !=
            {"prepatch_managed_sha256", "loaded_engine_sha256", "manager_complete"} or
            fields["prepatch_managed_sha256"].lower() != GAME_SHA or
            not re.fullmatch(r"[a-fA-F0-9]{64}", fields["loaded_engine_sha256"]) or
            fields["manager_complete"] not in ("true", "false")):
        raise ValueError("identity")
    rows = []
    gap = False
    for i in range(LIMIT):
        r = root / f"opening-effect-entry-{i:02d}.private.txt"
        entered = Path(str(r) + ".entered").is_file()
        if any(Path(str(r)+suffix).exists() for suffix in (".refused", ".duplicate")):
            raise ValueError("ambiguous")
        if not r.is_file():
            if entered:
                raise ValueError("incomplete")
            gap = True
            continue
        lines = _read(r, 256)
        match = ROW.fullmatch(lines[0]) if len(lines) == 3 and lines[2] == "end" else None
        props = RT.fullmatch(lines[1]) if match else None
        if gap or not entered or not match or not props:
            raise ValueError("shape")
        ordinal, frame, scene, camera, effect, kind, source, dest = map(int, match[1].split())
        if (ordinal != i or frame < 0 or (rows and frame < rows[-1][0]) or
                not all(-(1 << 31) <= word < (1 << 31) for word in
                        (frame, scene, camera, effect, source, dest)) or
                not all((scene, camera, effect, source)) or kind not in (1, 2) or source == dest):
            raise ValueError("values")
        rows.append((frame, scene, camera, effect, kind, source, dest, _props(tuple(map(int,props[1].split())))))
    return rows


def _classify(root):
    rows = _observed(root)
    if not rows:
        return "not_observed", 0
    if len({row[1:3] for row in rows}) != 1:
        return "multiple_camera_scopes", 0
    for kind in (1, 2):
        if len({row[3] for row in rows if row[4] == kind}) > 1:
            return "multiple_effect_instances", 0
    observed = set()
    consecutive = best = 0
    prior = -2
    for frame, group in itertools.groupby(rows, key=lambda row: row[0]):
        pair = list(group)
        if len(pair) == 1:
            consecutive = 0
            continue
        if len(pair) != 2:
            return "ambiguous_frame", 0
        a, b = pair
        if a[3] == b[3] or a[4] == b[4] or not a[6] or a[6] != b[5]:
            return "unlinked_callbacks", 0
        observed.add((a[4], b[4]))
        consecutive = consecutive+1 if frame == prior+1 else 1
        best = max(best, consecutive)
        prior = frame
    if len(observed) > 1:
        return "changing_order", 0
    # Only claim the order for multiple consecutive paired observations.
    if best < 3:
        return "insufficient_paired_frames", best
    return ("grain_then_blur" if observed == {(1, 2)} else "blur_then_grain"), best


def classify_source(root):
    try:
        rows = _observed(root)
        samples = [entry[7] for entry in rows if entry[4]==2]
        return ("only_scoped_argb32" if all(samples) else "other_view_observed") if samples else "not_observed"
    except FileNotFoundError:
        return "not_observed"
    except (OSError,ValueError):
        return "refused"


if __name__ == "__main__":
    root = Path(sys.argv[1])
    phase, frames = classify(root)
    print(f"Original Windows scene-0 effect order: phase={phase} consecutive_frames={frames} callbacks_entered_only=true azahar=false")
    print(f"Original Windows scene-0 BlurGamma source: phase={classify_source(root)} at_entry=true azahar=false")
