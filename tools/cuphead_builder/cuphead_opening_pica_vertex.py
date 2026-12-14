"""Emit private Picasso assembly from verified opening vertex programs.

This compiles shader arithmetic and converts the position depth at the PICA
output boundary. Viewport, depth-test state and texture integration are separate.
"""
from collections import Counter
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

from .cuphead_opening_vertex_ir import from_bits

LANES = "xyzw"


def need(ok, phase):
    if not ok:
        raise ValueError("opening_pica_" + phase)


def outputs(program, links, plan):
    sig = program["signatures"]
    need(sig is not None and links["vertex_sha256"] == program["shader_sha256"], "signature")
    source = {(row["name"], row["index"]): row for row in sig["outputs"]}
    position = source.get(("SV_POSITION", 0))
    need(position is not None and position["system"] == 1 and position["used"] == 15 and
         position["kind"] == 3, "position")
    out = [("position", position["register"], 15)]
    for link in links["links"]:
        name, index = link["semantic"]
        if link["rasterized"]:
            need((name, index) == ("SV_POSITION", 0), "varying")
            continue
        need(name == "TEXCOORD" and 0 <= index <= 2 and link["component_type"] == 3 and
             link["mask"] in (1, 2, 3), "varying")
        out.append((f"texcoord{index}", link["vertex_register"], link["mask"]))
    need(len({name for name, _, _ in out}) == len(out), "varying")
    need(all(slot in plan["outputs"] and all(lane in plan["outputs"][slot]["lanes"]
             for lane in range(4) if mask & (1 << lane)) for _, slot, mask in out), "varying")
    return out


def emit_vertex(plan, program, links):
    asm, rows, _ = emit_vertex_with_lanes(plan, program, links)
    return asm, rows


def emit_vertex_with_lanes(plan, program, links):
    maps = outputs(program, links, plan)
    nodes = plan["nodes"]
    targets = [(idx, lane, plan["outputs"][slot]["lanes"][lane])
               for idx, (_, slot, mask) in enumerate(maps)
               for lane in range(4) if mask & (1 << lane)]
    leaf = {"input", "constant", "literal"}
    needed = {idx for _, _, idx in targets}
    use = Counter(idx for _, _, idx in targets)
    def args(i):
        op, *operands = nodes[i]
        return [] if op in leaf else operands
    for i in range(len(nodes) - 1, -1, -1):
        if i in needed:
            operands = args(i)
            need(all(type(n) is int and 0 <= n < i for n in operands), "graph")
            needed.update(operands)
            use.update(operands)
    live = {tuple(nodes[i][1:]) for i in needed if nodes[i][0] == "constant"}
    constants = sorted({(slot, vector) for slot, vector, _ in live})
    literals = sorted({nodes[i][1] for i in needed if nodes[i][0] == "literal"} | {0, 0x3f800000})
    nlit = (len(literals) + 3) // 4
    need(len(constants) + nlit <= 96, "uniforms")
    c_slots = {key: f"c{i}" for i, key in enumerate(constants)}
    l_slots = {raw: f"c{95 - i // 4}.{LANES[i % 4] * 4}" for i, raw in enumerate(literals)}
    source = []
    for i in range(nlit):
        values = [str(from_bits(x)) for x in literals[4*i:4*i+4]]
        source.append(f".setf c{95-i}({', '.join(values + ['0.0'] * (4-len(values)))})")
    for i, (name, _, mask) in enumerate(maps):
        suffix = "".join(c for k, c in enumerate(LANES) if mask & (1 << k))
        source.append(f".out - {name} o{i}.{suffix}")
    source.append(".proc main")
    r = {}
    pred = {}
    temp = {}
    available = set(range(14))
    def line(op, *operands):
        source.append("    " + op + (" " + ", ".join(operands) if operands else ""))
    def release(i):
        use[i] -= 1
        if use[i] == 0 and i in temp:
            available.add(temp.pop(i))
    def f32_input(i):
        need(not pred[i], "predicate")
        return r[i]
    def pair(op, dst, a, b):
        line("mov", "r15.x", b)
        line(op, dst, a, "r15.xxxx")
    for i, (op, *a) in enumerate(nodes):
        if i not in needed:
            continue
        pred[i] = False
        if op == "input":
            slot, lane = a
            need(slot < 16, "inputs")
            r[i] = f"v{slot}.{LANES[lane] * 4}"
        elif op == "constant":
            slot, index, lane = a
            r[i] = f"{c_slots[slot,index]}.{LANES[lane] * 4}"
        elif op == "literal":
            r[i] = l_slots[a[0]]
        else:
            need(bool(available), "register_pressure")
            reg = min(available)
            available.remove(reg)
            temp[i] = reg
            dst = f"r{reg}.x"
            r[i] = f"r{reg}.xxxx"
            if op == "mov":
                pred[i] = pred[a[0]]
                line("mov", dst, r[a[0]])
            elif op in ("lt", "add", "mul"):
                pair("slt" if op == "lt" else op, dst, *map(f32_input, a))
                pred[i] = op == "lt"
            elif op == "movc":
                if nodes[a[0]][0] == "literal":
                    line("mov", dst, f32_input(a[1] if nodes[a[0]][1] else a[2]))
                else:
                    need(pred[a[0]], "predicate")
                    line("mov", "r15.x", l_slots[0])
                    line("cmp", r[a[0]], "ne", "ne", "r15.xxxx")
                    line("ifc", "cmp.x")
                    line("mov", dst, f32_input(a[1]))
                    source.append(".else")
                    line("mov", dst, f32_input(a[2]))
                    source.append(".end")
            elif op == "mad":
                pair("mul", "r14.x", f32_input(a[0]), f32_input(a[1]))
                pair("add", dst, f32_input(a[2]), "r14.xxxx")
            elif op in ("dp2", "dp3", "dp4"):
                n = int(op[2])
                pair("mul", dst, f32_input(a[0]), f32_input(a[n]))
                for k in range(1,n):
                    pair("mul", "r14.x", f32_input(a[k]), f32_input(a[n+k]))
                    pair("add", dst, r[i], "r14.xxxx")
            elif op == "neg":
                line("mov", dst, "-" + f32_input(a[0]))
            elif op == "abs":
                arg = f32_input(a[0])
                pair("max", dst, arg, "-" + arg)
            elif op == "sat":
                pair("max", dst, f32_input(a[0]), l_slots[0])
                pair("min", dst, r[i], l_slots[0x3f800000])
            else:
                need(False, "operation")
            for arg in a:
                release(arg)
    # D3D11 DepthClipEnable: 0 <= z <= w. PICA clips at z=-w and
    # z=0 (Citro3D mtx_ortho.c; Azahar software rasterizer AddTriangle).
    # Map near -> -w and far -> 0, retaining homogeneous w. Do this at
    # the output boundary only: VS consumers of the original z and PS
    # varyings retain their original shader arithmetic.
    w_node = plan["outputs"][maps[0][1]]["lanes"][3]
    for idx, lane, node in targets:
        dst = f"o{idx}.{LANES[lane]}"
        if idx == 0 and lane == 2:
            pair("add", dst, f32_input(node), "-" + f32_input(w_node))
        else:
            line("mov", dst, f32_input(node))
    line("end")
    source.append(".end")
    need(len(source) <= 384, "budget")
    return "\n".join(source) + "\n", constants, live


def assemble(source, picasso):
    with TemporaryDirectory(prefix="cup-pica-private-") as path:
        src, bin = Path(path)/"shader.vsh", Path(path)/"shader.shbin"
        src.write_text(source, encoding="ascii")
        try:
            process = subprocess.run([picasso, "-o", str(bin), str(src)], capture_output=True,
                                     timeout=10, check=False)
        except (OSError, subprocess.TimeoutExpired):
            raise ValueError("opening_pica_assembler") from None
        need(process.returncode == 0 and bin.is_file() and 16 <= bin.stat().st_size <= 65536, "assembler")
        raw = bin.read_bytes()
        magic, count, offset = struct.unpack_from("<4sII", raw)
        need(magic == b"DVLB" and count == 1 and raw[12:16] == b"DVLP" and
             16 <= offset <= len(raw)-4 and raw[offset:offset+4] == b"DVLE", "binary")
        return raw


def emit_private_pack(programs):
    """Generate the static native ABI from all three ordered private binaries."""
    need(len(programs) == 3, "pack")
    output = ['#include "cuphead_opening_vertex_pack.h"']
    records = []
    for i, (binary, uniforms) in enumerate(programs):
        need(type(binary) is bytes and 120 <= len(binary) <= 65536 and len(binary) % 4 == 0 and
             binary[:4] == b"DVLB" and len(uniforms) <= 96 and
             sorted(set(uniforms)) == uniforms and
             all(0 <= slot < 14 and 0 <= row < 4096 for slot, row in uniforms), "pack")
        words = struct.unpack("<" + "I" * (len(binary) // 4), binary)
        output.append(f"static const uint32_t program_{i}[] = {{")
        for j in range(0, len(words), 8):
            output.append("    " + ",".join(f"0x{w:08x}u" for w in words[j:j + 8]) + ",")
        output.append("};")
        name = "0"
        if uniforms:
            name = f"uniforms_{i}"
            values = ",".join(f"{{{slot}u,{row}u}}" for slot, row in uniforms)
            output.append(f"static const CupOpeningVertexUniform {name}[] = {{{values}}};")
        records.append(f"{{program_{i},{name},{len(words)}u,{len(uniforms)}u}}")
    output.append("const CupOpeningVertexSpec cup_original_opening_vertex_specs"
                  "[CUP_OPENING_VERTEX_PASSES] = {")
    output.extend("    " + row + "," for row in records)
    output.append("};")
    return ("\n".join(output) + "\n").encode("ascii")
