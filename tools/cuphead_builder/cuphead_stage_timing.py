#!/usr/bin/env python3
"""Read the installed Unity player's exact fixed-step float from TimeManager."""
import argparse
import json
import pathlib
import struct
import sys

try:
    from .cuphead_stage_index import SETTINGS_CONTAINERS, StageIndexError, children_by_name, data_directory
except ImportError:
    from cuphead_stage_index import SETTINGS_CONTAINERS, StageIndexError, children_by_name, data_directory


def fixed_bits(tree):
    if not isinstance(tree, dict) or type(tree.get("Fixed Timestep")) is not float:
        raise StageIndexError("Unity 2017 TimeManager fixed timestep was not decoded as a float")
    try:
        original = struct.pack("<f", tree["Fixed Timestep"])
    except (OverflowError, struct.error) as exc:
        raise StageIndexError("TimeManager fixed timestep out of binary32 range") from exc
    bits, = struct.unpack("<I", original)
    if not 0x00800000 <= bits <= 0x3f800000:
        raise StageIndexError("TimeManager fixed timestep must be positive normal binary32, at most one second")
    return bits


def stage_timing(install, loader=None):
    data = data_directory(install)
    filenames = children_by_name(data)
    if loader is None:
        try:
            import UnityPy
        except ImportError as exc:
            raise StageIndexError("UnityPy is required") from exc
        loader = UnityPy.load
    found = []
    for filename in sorted(SETTINGS_CONTAINERS):
        entries = filenames.get(filename, ())
        if not entries:
            continue
        if len(entries) != 1 or entries[0].is_symlink() or not entries[0].is_file():
            raise StageIndexError(f"ambiguous or unsafe {filename}")
        try:
            for obj in loader(str(entries[0])).objects:
                if getattr(obj.type, "name", None) == "TimeManager":
                    parser = getattr(obj, "parse_as_dict", None) or obj.read_typetree
                    found.append((filename, fixed_bits(parser())))
        except StageIndexError:
            raise
        except Exception as exc:
            raise StageIndexError(f"{filename} TimeManager read failed: {type(exc).__name__}") from exc
    if len(found) != 1:
        raise StageIndexError(f"expected one original TimeManager; found {len(found)}")
    origin, bits = found[0]
    return {"schema": 1, "time_manager_container": origin, "fixed_seconds_binary32": f"0x{bits:08x}"}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installation", type=pathlib.Path)
    args = parser.parse_args(argv)
    try:
        result = stage_timing(args.installation)
    except (OSError, StageIndexError) as exc:
        print(f"stage timing: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
