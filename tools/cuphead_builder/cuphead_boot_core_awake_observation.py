"""Read the five exact original Awake entries witnessed inside CupheadCore cloning.

This is deliberately an order *slice*. It does not authorize other Awake,
OnEnable or Start calls and is never a native activation plan by itself.
"""
import re
import sys
from pathlib import Path

from .cuphead_opening_time_observation import GAME_SHA, _read

LEAF="boot-core-awake-slice.private.txt"


def observed(root):
    root=Path(root)
    lines=_read(root/"identity.private.txt",512)
    identity=dict(line.split("=",1) for line in lines)
    if (len(lines)!=3 or set(identity)!={"prepatch_managed_sha256","loaded_engine_sha256","manager_complete"} or
            identity["prepatch_managed_sha256"].lower()!=GAME_SHA or
            not re.fullmatch(r"[A-Fa-f0-9]{64}",identity["loaded_engine_sha256"]) or
            identity["manager_complete"] not in ("true","false")):
        raise ValueError("identity")
    if any((root/(LEAF+suffix)).exists() for suffix in (".duplicate",".refused")):
        raise ValueError("ambiguous")
    entered=(root/(LEAF+".entered")).is_file()
    path=root/LEAF
    if not entered and not path.exists():
        return ()
    lines=_read(path,128) if path.is_file() else ()
    row=re.fullmatch(r"cuphead-boot-core-awake-slice-v1 ([1-5]{5})",lines[0]) if len(lines)==2 else None
    if not entered or not row or lines[1]!="end" or set(row[1])!=set("12345"):
        raise ValueError("shape")
    return tuple(map(int,row[1]))


def classify(root):
    try:
        return "observed_slice" if observed(root) else "not_observed"
    except FileNotFoundError:
        return "not_observed"
    except (ValueError,OSError):
        return "refused"


if __name__=="__main__":
    if len(sys.argv)!=2:
        raise SystemExit(2)
    print(f"Original Windows CupheadCore Awake: phase={classify(sys.argv[1])} complete_plan=false azahar=false")
