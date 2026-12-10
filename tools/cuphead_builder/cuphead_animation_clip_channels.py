"""Bounded, binary32-exact import of selected Unity 2017 AnimationClip channels.

The imported channel records are private. No binding, interpolation, skinning,
event dispatch or playback is implied. The CLI reports counts only.
"""
import argparse
from collections import Counter
from dataclasses import dataclass
import json
import math
from pathlib import Path
import struct

try:
    from .cuphead_prefab_animator_links import Source, inspect_plan
    from .cuphead_stage_index import data_directory
except ImportError:
    from cuphead_prefab_animator_links import Source, inspect_plan
    from cuphead_stage_index import data_directory

MAX_WORDS = 1 << 20
MAX_CURVES = 1 << 14
MAX_CLIPS = 1024
SPRITE_RENDERER = 212
NEG_INF, POS_INF = 0xff800000, 0x7f800000


class ChannelError(ValueError):
    """A fixed label, without private path, value or identity details."""


def require(ok, label="animation_channel_shape_unverified"):
    if not ok:
        raise ChannelError(label)


def array(value, limit=MAX_WORDS):
    require(isinstance(value, list) and len(value) <= limit)
    return value


def bits(number, infinity=False):
    require(type(number) in (float, int))
    try:
        raw = struct.unpack("<I", struct.pack("<f", number))[0]
    except (OverflowError, TypeError, ValueError, struct.error):
        raise ChannelError("animation_channel_binary32_unverified") from None
    value = float_word(raw)
    require(not math.isnan(value) and (infinity or math.isfinite(value)),
            "animation_channel_binary32_unverified")
    return raw


def float_word(word):
    return struct.unpack("<f", struct.pack("<I", word))[0]


def uint(value, limit=0xffffffff):
    require(type(value) is int and 0 <= value <= limit)
    return value


def text_field(value):
    require(isinstance(value, str) and len(value) <= 16384 and "\x00" not in value)
    return value


def pointer(value):
    require(isinstance(value, dict))
    namespace = uint(value.get("m_FileID"), 0x7fffffff)
    path = value.get("m_PathID")
    require(type(path) is int and -(1 << 63) <= path < (1 << 63) and (path != 0 or namespace == 0))
    return (namespace, path)


def increasing(previous, time):
    require(previous is None or float_word(previous) < float_word(time),
            "animation_channel_time_order_unverified")


@dataclass(frozen=True, repr=False)
class FloatCurve:
    path: str
    attribute: str
    class_id: int
    script: tuple
    pre_infinity: int
    post_infinity: int
    rotation_order: int | None
    flags: int | None
    keys: tuple


@dataclass(frozen=True, repr=False)
class SpriteCurve:
    path: str
    flags: int | None
    keys: tuple


@dataclass(frozen=True, repr=False)
class StreamFrame:
    time_bits: int
    coefficients: tuple


def explicit_float(curve):
    require(isinstance(curve, dict))
    entry = curve.get("curve")
    require(isinstance(entry, dict))
    keys, previous = [], None
    for key in array(entry.get("m_Curve")):
        require(isinstance(key, dict))
        # Only unweighted Unity 2017 keys. Do not discard optional semantics.
        require(not any(k in key for k in ("weightedMode", "inWeight", "outWeight")))
        time = bits(key.get("time"))
        increasing(previous, time)
        previous = time
        keys.append((time, bits(key.get("value")), bits(key.get("inSlope"), True),
                     bits(key.get("outSlope"), True)))
    return FloatCurve(text_field(curve.get("path")), text_field(curve.get("attribute")),
                      uint(curve.get("classID"), 0x7fffffff), pointer(curve.get("script")),
                      uint(entry.get("m_PreInfinity")), uint(entry.get("m_PostInfinity")),
                      uint(entry["m_RotationOrder"]) if "m_RotationOrder" in entry else None,
                      uint(curve["flags"]) if "flags" in curve else None, tuple(keys))


def explicit_sprite(curve):
    require(isinstance(curve, dict) and curve.get("attribute") == "m_Sprite"
            and type(curve.get("classID")) is int and curve["classID"] == SPRITE_RENDERER
            and pointer(curve.get("script")) == (0, 0))
    keys, previous = [], None
    for key in array(curve.get("curve")):
        require(isinstance(key, dict))
        time = bits(key.get("time"))
        increasing(previous, time)
        previous = time
        keys.append((time, pointer(key.get("value"))))
    return SpriteCurve(text_field(curve.get("path")),
                       uint(curve["flags"]) if "flags" in curve else None, tuple(keys))


def streamed(entry):
    require(isinstance(entry, dict))
    count = uint(entry.get("curveCount"), MAX_CURVES)
    discrete = uint(entry["discreteCurveCount"], count) if "discreteCurveCount" in entry else None
    words = array(entry.get("data"))
    frames, pos, previous = [], 0, None
    while pos < len(words):
        require(len(words) - pos >= 2)
        time = uint(words[pos])
        key_count = uint(words[pos + 1], count)
        require(not math.isnan(float_word(time)) and (time != NEG_INF or pos == 0))
        pos += 2
        require(key_count <= (len(words) - pos) // 5)
        require(time != POS_INF or (key_count == 0 and pos == len(words)))
        increasing(previous, time)
        used, keys = set(), []
        for _ in range(key_count):
            require(count > 0)
            index = uint(words[pos], count - 1)
            require(index not in used, "animation_stream_duplicate_channel")
            used.add(index)
            # Never round or canonicalize packed coefficients; no semantic
            # interpretation (including of non-finite words) at this layer.
            coeffs = tuple(uint(x) for x in words[pos+1:pos+5])
            keys.append((index, coeffs))
            pos += 5
        frames.append(StreamFrame(time, tuple(keys)))
        previous = time
    return (count, discrete, tuple(frames))


def dense(entry):
    require(isinstance(entry, dict))
    frames = uint(entry.get("m_FrameCount"), MAX_WORDS)
    channels = uint(entry.get("m_CurveCount"), MAX_CURVES)
    payload = array(entry.get("m_SampleArray"))
    begin, rate = bits(entry.get("m_BeginTime")), bits(entry.get("m_SampleRate"))
    require(len(payload) == frames * channels, "animation_dense_sample_shape")
    require(not payload or float_word(rate) > 0, "animation_dense_sample_rate")
    return (frames, channels, begin, rate, tuple(bits(v) for v in payload))


def constant(entry):
    require(isinstance(entry, dict))
    return tuple(bits(v) for v in array(entry.get("data")))


def packed_sections(tree):
    muscle = tree.get("m_MuscleClip")
    require(isinstance(muscle, dict) and isinstance(muscle.get("m_Clip"), dict))
    clip = muscle["m_Clip"].get("data")
    require(isinstance(clip, dict))
    return clip


def packed_bindings(tree):
    """Preserve 2017 GenericBinding records and object remap PPtrs separately."""
    root = tree.get("m_ClipBindingConstant")
    require(isinstance(root, dict))
    bindings = []
    for entry in array(root.get("genericBindings"), MAX_CURVES):
        require(isinstance(entry, dict) and not any(k in entry for k in (
            "isIntCurve", "isSerializeReferenceCurve", "metaData", "classID")))
        bindings.append((uint(entry.get("path")), uint(entry.get("attribute")),
                         pointer(entry.get("script")), uint(entry.get("typeID"), 0x7fffffff),
                         uint(entry.get("customType"), 255), uint(entry.get("isPPtrCurve"), 1)))
    return tuple(bindings), tuple(pointer(p) for p in array(root.get("pptrCurveMapping")))


def inspect_clip(tree, identity, source):
    require(isinstance(tree, dict))
    totals = Counter()
    try:
        bindings, remap = packed_bindings(tree)
    except ChannelError:
        totals["binding_tables_unverified"] += 1
    else:
        totals["binding_tables_decoded"] += 1
        totals["generic_binding_rows"] += len(bindings)
        totals["generic_pptr_binding_rows"] += sum(row[-1] for row in bindings)
        totals["pptr_remap_slots"] += len(remap)
        for namespace, path in remap:
            if (namespace, path) == (0, 0):
                totals["pptr_remap_null"] += 1
                continue
            state, _ = source.resolve(identity, {"m_FileID":namespace,"m_PathID":path}, {"Sprite"})
            # A non-sprite mapping is legal. Do not guess its type, channel,
            # or correspondence to any packed polynomial coefficient here.
            totals["pptr_remap_sprite_" + state] += 1
    for property_, decode, category in (("m_FloatCurves", explicit_float, "float"),
                                          ("m_PPtrCurves", explicit_sprite, "sprite")):
        try:
            rows = array(tree.get(property_), MAX_CURVES)
        except ChannelError:
            totals[f"{category}_tables_unverified"] += 1
            continue
        for row in rows:
            if category == "sprite" and isinstance(row, dict) and (
                    row.get("attribute") != "m_Sprite" or row.get("classID") != SPRITE_RENDERER):
                totals["other_pointer_tracks"] += 1
                continue
            try:
                track = decode(row)
            except ChannelError:
                totals[f"{category}_tracks_unverified"] += 1
                continue
            totals[f"{category}_tracks_decoded"] += 1
            totals[f"{category}_keys_decoded"] += len(track.keys)
            if category == "float":
                totals["float_step_tangent_keys"] += sum(
                    bool({a, b} & {NEG_INF, POS_INF}) for _, _, a, b in track.keys)
                continue
            for _, (namespace, path) in track.keys:
                state, _ = source.resolve(identity, {"m_FileID": namespace, "m_PathID": path}, {"Sprite"})
                totals["sprite_key_" + state] += 1
    try:
        packed = packed_sections(tree)
    except ChannelError:
        totals["packed_tables_unverified"] += 1
        return totals
    for name, op in (("streamed", lambda: streamed(packed.get("m_StreamedClip"))),
                     ("dense", lambda: dense(packed.get("m_DenseClip"))),
                     ("constant", lambda: constant(packed.get("m_ConstantClip")))):
        try:
            value = op()
        except ChannelError:
            totals[f"{name}_sections_unverified"] += 1
            continue
        totals[f"{name}_sections_decoded"] += 1
        if name == "streamed":
            totals["streamed_curve_slots"] += value[0]
            totals["streamed_frames"] += len(value[2])
            totals["streamed_key_records"] += sum(len(frame.coefficients) for frame in value[2])
        elif name == "dense":
            totals["dense_curve_slots"] += value[1]
            totals["dense_samples"] += len(value[4])
        else:
            totals["constant_samples"] += len(value)
    return totals


def inspect(plan, source):
    totals = Counter()

    def visit(identity):
        if totals["clip_rows_considered"] >= MAX_CLIPS:
            totals["clip_budget_refusals"] += 1
            return
        totals["clip_rows_considered"] += 1
        try:
            totals.update(inspect_clip(source.read(identity), identity, source))
            totals["clip_typetrees_decoded"] += 1
        except Exception:
            totals["clip_typetrees_unverified"] += 1

    inspect_plan(plan, source, on_clip=visit)
    return {"status": "original_animation_clip_channel_inventory", **dict(totals),
            "covers_animation_binding": False, "covers_playback": False}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("game",type=Path)
    parser.add_argument("private_plan",type=Path)
    args=parser.parse_args(argv)
    try:
        import UnityPy
        record=json.loads(args.private_plan.read_text(encoding="utf-8"))
        require(type(record.get("schema")) is int and record["schema"] == 1)
        result=inspect(record["plan"], Source(data_directory(args.game),UnityPy.load))
    except Exception:
        print('{"status":"original_animation_clip_channel_inventory_unverified"}')
        return 1
    print(json.dumps(result,sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
