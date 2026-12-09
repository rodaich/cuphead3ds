#!/usr/bin/env python3
"""Walk exact same-module CIL edges and report the native runtime boundary.

A coverage/planning tool only; virtual or cross-module targets are boundaries,
never silently treated as direct executable edges.
"""
import argparse
from collections import Counter, deque
import json
from pathlib import Path

try:
    from .cuphead_arm11_aot import method_id, nonvirtual_instance, read_methods
except ImportError:
    from cuphead_arm11_aot import method_id, nonvirtual_instance, read_methods


def trace(methods, roots):
    queue = deque(dict.fromkeys(roots))
    visited = set()
    edges = Counter()
    opcodes = Counter()
    boundaries = Counter()
    while queue:
        token = queue.popleft()
        if token in visited:
            continue
        visited.add(token)
        record = methods.get(token)
        if not record or record.get("body_status") != "decoded":
            boundaries[("no decoded body", f"0x{token:08x}")] += 1
            continue
        for ins in record.get("instructions", []):
            opcode = ins["opcode"]
            opcodes[opcode] += 1
            if opcode not in {"call", "callvirt", "newobj", "ldftn", "ldvirtftn", "calli", "jmp"}:
                continue
            target = ins.get("operand")
            if not isinstance(target, dict):
                target = {}
            symbol = target.get("symbol") or "<unresolved>"
            rid = target.get("rid")
            if opcode in {"calli", "jmp", "ldvirtftn"}:
                boundaries[(opcode + " requires runtime resolution", symbol)] += 1
                continue
            if target.get("kind") != "metadata_token" or target.get("table") != "MethodDef":
                boundaries[("external or symbolic " + opcode, symbol)] += 1
                continue
            if type(rid) is not int or not 0 < rid <= 0xffffff:
                boundaries[("invalid MethodDef", symbol)] += 1
                continue
            callee = 0x06000000 | rid
            if opcode == "callvirt" and not nonvirtual_instance(methods.get(callee, {})):
                boundaries[("virtual dispatch", symbol)] += 1
                continue
            edges[(token, callee, opcode)] += 1
            queue.append(callee)
    return {
        "roots": [f"0x{x:08x}" for x in roots],
        "visited_methods": len(visited),
        "direct_edges": [
            {"from": f"0x{a:08x}", "to": f"0x{b:08x}", "opcode": op, "sites": n}
            for (a, b, op), n in sorted(edges.items())
        ],
        "opcodes": dict(opcodes.most_common()),
        "boundaries": [
            {"kind": kind, "symbol": symbol, "sites": n}
            for (kind, symbol), n in sorted(boundaries.items(), key=lambda item: (-item[1], item[0]))
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("methods_jsonl")
    parser.add_argument("--assembly", default="Assembly-CSharp.dll")
    parser.add_argument("--method", type=method_id, action="append", required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    methods = read_methods(args.methods_jsonl, args.assembly)
    for token in args.method:
        if token not in methods:
            parser.error(f"root 0x{token:08x} not found in {args.assembly}")
    result = json.dumps(trace(methods, args.method), indent=2, ensure_ascii=False) + "\n"
    if args.output:
        args.output.write_text(result, encoding="utf-8")
    else:
        print(result, end="")


if __name__ == "__main__":
    main()
