"""Classify bounded, private Windows observations of the stock opening clock."""

import re
import sys
from pathlib import Path

RECEIPT = "opening-time.private.txt"
GAME_SHA = "d0eafb33fedb0eedcd5eda6d2423cc7b9fcb2e60c40e92814a0ff785e2d9cbed"


def _read(path, limit):
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError("oversized")
    return data.decode("ascii").splitlines()


def read_observation(root):
    identity_lines = _read(root / "identity.private.txt", 512)
    identity = dict(line.split("=", 1) for line in identity_lines)
    if (len(identity_lines) != 3 or set(identity) !=
            {"prepatch_managed_sha256", "loaded_engine_sha256", "manager_complete"} or
            identity["prepatch_managed_sha256"].lower() != GAME_SHA or
            not re.fullmatch(r"[A-Fa-f0-9]{64}", identity["loaded_engine_sha256"]) or
            identity["manager_complete"] not in ("true", "false")):
        raise ValueError("identity")
    if any((root / (RECEIPT + suffix)).exists() for suffix in (".duplicate", ".refused")):
        raise ValueError("ambiguous")
    lines = _read(root / RECEIPT, 1024)
    if (len(lines) != 10 or lines[0] != "cuphead-opening-coroutine-time-v1" or
            lines[-1] != "end" or not (root / (RECEIPT + ".entered")).is_file()):
        raise ValueError("shape")
    result = []
    for line in lines[1:-1]:
        match = re.fullmatch(r"T((?: -?(?:0|[1-9][0-9]{0,9})){6})", line)
        if not match:
            raise ValueError("row")
        frame, *values = map(int, match[1].split())
        if (not 0 <= frame <= 0x7FFFFFFF or (result and frame <= result[-1][0]) or
                any(not -(1 << 31) <= word < (1 << 31) for word in values)):
            raise ValueError("bounds")
        words = [word & 0xFFFFFFFF for word in values]
        if any(word > 0x7F7FFFFF and word != 0x80000000 for word in words):
            raise ValueError("values")
        result.append((frame, *words))
    return result


def classify(root):
    try:
        return "observed", len(read_observation(root))
    except FileNotFoundError:
        return "not_observed", 0
    except (OSError, ValueError):
        return "refused", 0


if __name__ == "__main__":
    phase, count = classify(Path(sys.argv[1]))
    print(f"Original Windows opening coroutine clock: phase={phase} frames={count} native_clock=false azahar=false")
