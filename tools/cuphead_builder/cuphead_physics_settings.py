"""Read the original Unity 2017 Physics2D query settings without inventing defaults."""
import argparse
import json
import struct
import sys
from pathlib import Path

try:
    from .cuphead_stage_index import SETTINGS_CONTAINERS, StageIndexError, children_by_name, data_directory
except ImportError:
    from cuphead_stage_index import SETTINGS_CONTAINERS, StageIndexError, children_by_name, data_directory


def settings(physics, tags):
    if not isinstance(physics, dict) or not isinstance(tags, dict):
        raise StageIndexError("Physics2DSettings and TagManager typetrees are required")
    flags = ("m_QueriesHitTriggers", "m_QueriesStartInColliders", "m_AutoSyncTransforms", "m_AutoSimulation")
    if any(type(physics.get(name)) is not bool for name in flags):
        raise StageIndexError("Unity 2017 physics flags have not been verified")
    gravity = physics.get("m_Gravity")
    if not isinstance(gravity, dict) or any(type(gravity.get(k)) is not float for k in ("x", "y")):
        raise StageIndexError("Unity 2017 gravity binary32 values are missing")
    bits = [struct.unpack("<I", struct.pack("<f", gravity[key]))[0] for key in ("x", "y")]
    if any((value & 0x7f800000) == 0x7f800000 for value in bits):
        raise StageIndexError("nonfinite Unity Physics2D gravity")
    layers = tags.get("layers")
    if (not isinstance(layers, list) or len(layers) != 32
            or any(not isinstance(x, str) for x in layers) or not layers[20]):
        raise StageIndexError("original Unity collision layer names have not been verified")
    # 0x00100000 is the actual original LevelPlayerMotor ground mask,
    # independently validated by original assembly constructor execution.
    return {"scene_physics_query_flags": {name: physics[name] for name in flags},
            "project_gravity_xy_binary32": [f"0x{value:08x}" for value in bits],
            "audited_motor_ground_mask": "0x00100000", "ground_layer_index": 20,
            "ground_layer_name": layers[20]}


def read_settings_roots(install, loader=None):
    data = data_directory(install)
    by_name = children_by_name(data)
    if loader is None:
        import UnityPy
        loader = UnityPy.load
    roots = {"Physics2DSettings": [], "TagManager": []}
    for name in sorted(SETTINGS_CONTAINERS):
        paths = by_name.get(name.casefold(), [])
        if not paths:
            continue
        if len(paths) != 1 or paths[0].is_symlink() or not paths[0].is_file():
            raise StageIndexError("ambiguous or unsafe original settings container")
        for obj in loader(str(paths[0])).objects:
            item = roots.get(obj.type.name)
            if item is not None:
                parser = getattr(obj, "parse_as_dict", None) or obj.read_typetree
                item.append(parser())
    if any(len(v) != 1 for v in roots.values()):
        raise StageIndexError("original Physics2DSettings/TagManager not unique in settings containers")
    return roots["Physics2DSettings"][0], roots["TagManager"][0]


def read_settings(install, loader=None):
    return settings(*read_settings_roots(install, loader=loader))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installation", type=Path)
    args = parser.parse_args(argv)
    try:
        print(json.dumps(read_settings(args.installation), indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, OverflowError, ImportError) as exc:
        reason = str(exc) if isinstance(exc, StageIndexError) else type(exc).__name__
        print(f"physics settings: {reason}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
