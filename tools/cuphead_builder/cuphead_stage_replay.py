"""Compare captured Windows and ARM11 phase traces; never generates trace data.

UTF-8 JSONL, one object per line and no blank lines. The header is:
  {"kind":"header","version":1,"platform":"windows","stage":"...",
   "game_revision":"...","input_sha256":"<64 lowercase hex digits>",
   "tick_hz":60,"start_tick":0,"tick_count":120}
Version 2 also requires "fixed_seconds_binary32":"0x3c88888a", read from
the actual Unity TimeManager, rather than inferring it from tick_hz.
The other trace has platform "arm11"; all other header fields must agree.
Next come exactly tick_count rows, enumerated from start_tick:
  {"kind":"tick","tick":0,"state":{"position":[0.0,1.0]},
   "events":[{"type":"jump","source":"player"}]}
Close with {"kind":"end","ticks":120}; unplanned data after it is invalid.
State is comparison data, not a substitute for capture/provenance validation.
"""

import argparse
from decimal import Decimal, InvalidOperation
from fractions import Fraction
import json
import re
import sys


class TraceError(ValueError):
    pass


def pairs(items):
    row = {}
    for key, value in items:
        if key in row:
            raise TraceError(f"duplicate JSON key {key!r}")
        row[key] = value
    return row


def nonfinite(text):
    raise TraceError(f"nonfinite number {text!r}")


def decimal_number(text):
    value = Decimal(text)
    digits = value.as_tuple()
    if len(digits.digits) > 1024 or abs(digits.exponent) > 10000:
        raise TraceError("numeric literal exceeds trace precision/range")
    return value


def pointer_item(key):
    return str(key).replace("~", "~0").replace("/", "~1")


def is_number(value):
    return type(value) in (int, Decimal)


def fail(path, message):
    raise TraceError(f"{path or '/'}: {message}")


def delta(path, left, right):
    def short(value):
        text = repr(value)
        return text if len(text) <= 120 else text[:117] + "..."
    fail(path, f"Windows {short(left)} != ARM11 {short(right)}")


def compare_values(left, right, path, tolerances, seen, active=None):
    if path in tolerances:
        seen.add(path)
        active = tolerances[path]
    if type(left) is not type(right) and not (active is not None and is_number(left) and is_number(right)):
        delta(path, left, right)
    if isinstance(left, dict):
        missing = sorted(left.keys() - right.keys())
        extra = sorted(right.keys() - left.keys())
        if missing:
            fail(f"{path}/{pointer_item(missing[0])}", "missing from ARM11")
        if extra:
            fail(f"{path}/{pointer_item(extra[0])}", "missing from Windows")
        if active is not None and not left:
            fail(path, "tolerance requires a nonempty numerical field")
        for key in sorted(left):
            compare_values(left[key], right[key], f"{path}/{pointer_item(key)}", tolerances, seen, active)
    elif isinstance(left, list):
        if len(left) != len(right):
            fail(path, f"Windows length {len(left)} != ARM11 length {len(right)}")
        if active is not None and not left:
            fail(path, "tolerance requires a nonempty numerical field")
        for index, (a, b) in enumerate(zip(left, right)):
            compare_values(a, b, f"{path}/{index}", tolerances, seen, active)
    elif active is not None:
        if not (is_number(left) and is_number(right)):
            fail(path, "tolerance requires a wholly numerical field")
        if abs(Fraction(left) - Fraction(right)) > active:
            delta(path, left, right)
    elif left != right or (type(left) is Decimal and left.is_zero() and left.is_signed() != right.is_signed()):
        delta(path, left, right)


HEADER = {"kind", "version", "platform", "stage", "game_revision", "input_sha256",
          "tick_hz", "start_tick", "tick_count"}
HEADER_V2 = HEADER | {"fixed_seconds_binary32"}
TICK = {"kind", "tick", "state", "events"}
END = {"kind", "ticks"}


class Reader:
    def __init__(self, handle, label):
        self.lines = iter(handle)
        self.label = label
        self.line = 0

    def read(self, kind, keys):
        self.line += 1
        try:
            raw = next(self.lines, None)
            if raw is None:
                raise TraceError(f"missing {kind} row (unexpected end of file)")
            row = json.loads(raw, parse_float=decimal_number, parse_constant=nonfinite, object_pairs_hook=pairs)
            allowed = HEADER_V2 if kind == "header" and isinstance(row, dict) and row.get("version") == 2 else keys
            if not isinstance(row, dict) or row.get("kind") != kind or row.keys() != allowed:
                raise TraceError(f"expected {kind} row with keys {', '.join(sorted(allowed))}")
            return row
        except (ValueError, InvalidOperation, RecursionError) as exc:
            raise TraceError(f"{self.label}, line {self.line}: {exc}") from exc

    def end(self):
        if next(self.lines, None) is not None:
            raise TraceError(f"{self.label}, line {self.line + 1}: unexpected row after end")


def header(reader):
    row = reader.read("header", HEADER)
    if (type(row["version"]) is not int or row["version"] not in (1, 2) or row["platform"] != reader.label
            or not all(isinstance(row[key], str) and row[key].strip() for key in ("stage", "game_revision"))
            or not isinstance(row["input_sha256"], str) or not re.fullmatch(r"[0-9a-f]{64}", row["input_sha256"])
            or not all(type(row[key]) is int and row[key] > 0 for key in ("tick_hz", "tick_count"))
            or type(row["start_tick"]) is not int or row["start_tick"] < 0):
        raise TraceError(f"{reader.label}, line 1: invalid header metadata")
    if row["version"] == 2 and not valid_clock(row["fixed_seconds_binary32"]):
        raise TraceError(f"{reader.label}, line 1: invalid binary32 fixed clock")
    del row["platform"]
    return row


def valid_clock(value):
    return (isinstance(value, str) and re.fullmatch(r"0x[0-9a-f]{8}", value) is not None
            and 0x00800000 <= int(value, 16) <= 0x3f800000)


def checked_clock(value):
    if not valid_clock(value):
        raise argparse.ArgumentTypeError("expected canonical positive binary32 bits (for example 0x3c88888a)")
    return value


def tick(reader, index):
    row = reader.read("tick", TICK)
    if type(row["tick"]) is not int or row["tick"] != index:
        raise TraceError(f"{reader.label}, line {reader.line}: expected tick {index}, got {row['tick']!r}")
    if (not isinstance(row["state"], dict) or not row["state"] or not isinstance(row["events"], list)
            or not all(isinstance(e, dict) and isinstance(e.get("type"), str) and e["type"].strip()
                       for e in row["events"])):
        raise TraceError(f"{reader.label}, line {reader.line}: invalid state or ordered events")
    return row


def compare(windows, arm11, tolerances=None, original_clock=None):
    tolerances = tolerances or {}
    seen = set()
    a, b = Reader(windows, "windows"), Reader(arm11, "arm11")
    ha, hb = header(a), header(b)
    compare_values(ha, hb, "/header", {}, set())
    if original_clock is not None:
        if not valid_clock(original_clock):
            fail("/header/fixed_seconds_binary32", "invalid requested original fixed clock")
        if ha.get("fixed_seconds_binary32") != original_clock:
            fail("/header/fixed_seconds_binary32", "capture does not use the independently verified original clock")
    first, count = ha["start_tick"], ha["tick_count"]
    for index in range(first, first + count):
        try:
            ra, rb = tick(a, index), tick(b, index)
            matched_here = set()
            compare_values(ra["state"], rb["state"], "/state", tolerances, matched_here)
            compare_values(ra["events"], rb["events"], "/events", {}, set())
            seen.update(matched_here)
        except TraceError as exc:
            raise TraceError(f"tick {index}: {exc}") from exc
    for reader in (a, b):
        trailer = reader.read("end", END)
        if type(trailer["ticks"]) is not int or trailer["ticks"] != count:
            raise TraceError(f"{reader.label}, line {reader.line}: end row must confirm {count} ticks")
        reader.end()
    missing = sorted(tolerances.keys() - seen)
    if missing:
        fail(missing[0], "tolerance path did not match any state field")
    return count


def tolerance(text):
    path, sep, value = text.rpartition("=")
    if (not sep or not re.fullmatch(r"/state(?:/(?:[^/~]|~[01])*)+", path)
            or not re.fullmatch(r"[+]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:[eE][+-]?[0-9]{1,3})?", value)):
        raise argparse.ArgumentTypeError("expected /state/JSON-pointer=nonnegative_decimal")
    return path, Fraction(Decimal(value))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("windows")
    parser.add_argument("arm11")
    parser.add_argument("--abs-tol", type=tolerance, action="append", default=[], metavar="/state/FIELD=DECIMAL",
                        help="absolute tolerance at an explicitly named numerical state field/subtree")
    parser.add_argument("--original-clock-bits", type=checked_clock,
                        help="require both captures to use this independently verified original Unity fixed step")
    args = parser.parse_args(argv)
    selected = dict(args.abs_tol)
    if len(selected) != len(args.abs_tol):
        parser.error("duplicate tolerance path")
    try:
        with open(args.windows, encoding="utf-8") as windows, open(args.arm11, encoding="utf-8") as arm11:
            count = compare(windows, arm11, selected, original_clock=args.original_clock_bits)
    except (TraceError, OSError, UnicodeError, RecursionError) as exc:
        print(f"trace mismatch: {exc}", file=sys.stderr)
        return 1
    print(f"traces match: {count} ticks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
