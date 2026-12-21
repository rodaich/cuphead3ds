"""Classify original Windows scene-0 callback entry order using private receipts."""

from dataclasses import dataclass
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


@dataclass(frozen=True)
class TargetSample:
    width: int
    height: int
    format: int
    filter: int
    wrap_u: int
    wrap_v: int
    srgb: int
    samples: int
    mips: int
    is_2d: int
    created: int

    def simple_argb32(self):
        return (self.format == 0 and self.filter in (0, 1) and
                all(w in (0, 1, 2, 3) for w in (self.wrap_u, self.wrap_v)) and
                not self.srgb and self.samples == 1 and not self.mips and self.is_2d and self.created)


@dataclass(frozen=True)
class TargetWindow:
    order: str
    first_frame: int
    frame_count: int
    source: TargetSample
    intermediate: TargetSample


def _props(values):
    w,h,format_,filter_,wu,wv,srgb,samples,mips,dim,created = values
    if (not 0 < w <= 32768 or not 0 < h <= 32768 or
            not -1 <= format_ < 1024 or not -1 <= filter_ < 32 or not -1 <= min(wu,wv) <= max(wu,wv) < 32 or
            not 1 <= samples <= 64 or any(v not in (0,1) for v in (srgb,mips,dim,created))):
        raise ValueError("texture properties")
    return TargetSample(*values)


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
    return _order(_observed(root))


def _order(rows):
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
        samples = [entry[7].simple_argb32() for entry in rows if entry[4]==2]
        return ("only_scoped_argb32" if all(samples) else "other_view_observed") if samples else "not_observed"
    except FileNotFoundError:
        return "not_observed"
    except (OSError,ValueError):
        return "refused"


def _sampling_window(rows):
    phase, consecutive = _order(rows)
    if phase not in ("grain_then_blur", "blur_then_grain"):
        return phase, None
    signature = None
    first = prior = None
    length = 0
    best = None
    for frame, group in itertools.groupby(rows, key=lambda row: row[0]):
        pair = list(group)
        if len(pair) != 2:
            # An unpaired callback proves nothing about both wrappers.
            first = prior = None
            length = 0
            continue
        if pair[0][5] == pair[1][6]:
            return "aliased_final_target", None
        source, intermediate = (row[7] for row in pair)
        if not source.simple_argb32() or not intermediate.simple_argb32():
            return "unsupported_sample_view", None
        if (source.width, source.height) != (intermediate.width, intermediate.height):
            return "mismatched_sample_extents", None
        current = source, intermediate
        if signature is not None and current != signature:
            # An otherwise good run is not a stable witnessed profile if a
            # later pair differs. The engine requires per-frame descriptors.
            return "changing_sample_properties", None
        signature = current
        if prior is None or frame != prior+1:
            first, length = frame, 0
        prior = frame
        length += 1
        if best is None or length > best.frame_count:
            best = TargetWindow(phase, first, length, source, intermediate)
    if best is None or best.frame_count < 3 or best.frame_count != consecutive:
        return "insufficient_paired_frames", None
    return "bounded_profile_observed", best


def sampling_window(root):
    """Return only same-camera entry-time sampling evidence from private files.

    Descriptors distinguish the first and intermediate physical wrappers.
    They do not certify a terminal target, native row/pixel format, viewport,
    callback return, or filter changes made later in either original callback.
    Never treat a witnessed Windows extent as the 3DS destination size.
    """
    try:
        return _sampling_window(_observed(root))
    except FileNotFoundError:
        return "not_observed", None
    except (OSError, ValueError):
        return "refused", None


START = re.compile(r"cuphead-opening-effect-start-v1((?: -?(?:0|[1-9][0-9]{0,9})){7})")


def classify_start(root):
    """Start order is independent of rendering order, even in one frame."""
    try:
        renders = _observed(root)
        starts = []
        gap = False
        for i in range(8):
            p = root / f"opening-effect-start-{i:02d}.private.txt"
            entered = Path(str(p) + ".entered").is_file()
            if any(Path(str(p) + suffix).exists() for suffix in (".refused", ".duplicate")):
                return "refused"
            if not p.is_file():
                if entered:
                    return "refused"
                gap = True
                continue
            lines = _read(p, 192)
            match = START.fullmatch(lines[0]) if len(lines) == 2 and lines[1] == "end" else None
            if gap or not entered or not match:
                return "refused"
            ordinal, frame, scene, camera, receiver, kind, prior_draws = map(int, match[1].split())
            if (ordinal != i or not 0 <= frame < (1 << 31) or not 0 <= prior_draws <= len(renders) or
                    kind not in (1, 2) or not all(x and -(1 << 31) <= x < (1 << 31)
                                                 for x in (scene, camera, receiver)) or
                    (starts and (starts[-1][0] > frame or starts[-1][5] > prior_draws))):
                return "refused"
            starts.append((frame, scene, camera, receiver, kind, prior_draws))
        if not starts:
            return "not_observed"
        if len(starts) == 1:
            return "one_start_observed"
        a, b = starts[:2]
        if len(starts) != 2 or a[1:3] != b[1:3] or a[3] == b[3] or a[4] == b[4]:
            return "ambiguous_start"
        for frame, scene, camera, receiver, kind, prior_draws in starts:
            if any(r[1:3] != (scene, camera) for r in renders):
                return "wrong_camera"
            matching = [i for i, r in enumerate(renders) if r[4] == kind]
            if not matching:
                return "render_link_missing"
            if any(renders[i][3] != receiver for i in matching):
                return "wrong_receiver"
            if (matching[0] < prior_draws or
                    any(r[0] > frame for r in renders[:prior_draws]) or
                    any(r[0] < frame for r in renders[prior_draws:])):
                return "inconsistent_start_time"
        if a[0] != b[0]:
            return "grain_earlier_frame" if a[4] == 1 else "blur_earlier_frame"
        return "same_frame_grain_before_blur" if a[4] == 1 else "same_frame_blur_before_grain"
    except FileNotFoundError:
        return "not_observed"
    except (OSError, ValueError):
        return "refused"


if __name__ == "__main__":
    root = Path(sys.argv[1])
    print(f"Original Windows scene-0 effect Start: phase={classify_start(root)} entered_only=true azahar=false")
    phase, frames = classify(root)
    print(f"Original Windows scene-0 effect order: phase={phase} consecutive_frames={frames} callbacks_entered_only=true azahar=false")
    print(f"Original Windows scene-0 BlurGamma source: phase={classify_source(root)} at_entry=true azahar=false")
    phase, window = sampling_window(root)
    print(f"Original Windows scene-0 entry sampling: phase={phase} paired_frames={window.frame_count if window else 0} native_state=false azahar=false")
