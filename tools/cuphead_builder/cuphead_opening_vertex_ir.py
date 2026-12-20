"""Executable scalar lowering for straight-line SM4/5 opening vertex shaders.

Uses the DirectX-Headers token format. The serial FP32 host executor is a
reference for supported ordinary inputs, not PICA200 code or bit-exact GPU
parity (the GPU may fuse MAD/dot products).
"""
import math
import struct

from .cuphead_opening_dxbc import need
from .cuphead_opening_shader_registers import operand, slots

OPS = {0: ("add", 2), 15: ("dp2", 2), 16: ("dp3", 2), 17: ("dp4", 2),
       49: ("lt", 2), 50: ("mad", 3), 54: ("mov", 1), 55: ("movc", 3), 56: ("mul", 2)}
PIXEL_ARITH = {14: ("div", 2), 25: ("exp2", 1), 47: ("log2", 1), 52: ("min", 2)}
IO = {95: (1, 0), 96: (1, 1), 97: (1, 1), 101: (2, 0), 102: (2, 1), 103: (2, 1)}

VERTEX_OPCODES = frozenset(OPS) | frozenset(IO) | {62, 89, 104, 106}


def unknown_opcodes(program):
    """Public SM4/5 opcode identifiers only; never return operands or order."""
    return tuple(sorted({row["opcode"] for row in program["instructions"]} - VERTEX_OPCODES))


def check(condition, reason):
    need(condition, "opening_vertex_" + reason)


def mask(row):
    token = row["token"]
    check(token & 15 == 2 and not row["extensions"] and token & 0xf0, "mask")
    return tuple(i for i in range(4) if token & (16 << i))


def read_operands(arguments, count):
    cursor, result = 0, []
    for _ in range(count):
        row, cursor = operand(arguments, cursor)
        result.append(row)
    return result, cursor


def source(row, lane, values, buffers, emit):
    kind, token = row["kind"], row["token"]
    comps, sel = token & 3, (token >> 2) & 3
    if comps == 1:
        lane = 0
    elif kind == 4 and comps == 2 and sel == 0:
        pass  # Immediate vectors retain their inline lane order.
    elif comps == 2 and sel == 1:
        lane = (token >> (4 + 2 * lane)) & 3
    elif comps == 2 and sel == 2:
        lane = (token >> 4) & 3
    else:
        check(False, "source_selection")
    if kind == 4:
        node = emit("literal", row["literal"][lane])
    else:
        indices = row["indices"]
        check(len(indices) == (2 if kind == 8 else 1) and all(rep == 0 for rep, _, _ in indices),
              "source_index")
        key = tuple(raw[0] for _, raw, _ in indices)
        if kind == 8:
            check(key[0] in buffers and key[1] < buffers[key[0]], "buffer")
            node = emit("constant", *key, lane)
        else:
            check(kind in (0, 1) and (kind, key[0], lane) in values, "source_register")
            node = values[kind, key[0], lane]
    if row["extensions"]:
        ext, *rest = row["extensions"]
        check(not rest and ext in (1, 65, 129, 193), "modifier")
        mode = (ext >> 6) & 3
        if mode & 2:
            node = emit("abs", node)
        if mode & 1:
            node = emit("neg", node)
    return node


def lower_vertex(program):
    return lower_stage(program)


def lower_stage(program, pixel_routes=None):
    pixel = pixel_routes is not None
    pixel_io = {98:(1,0), 99:(1,1), 100:(1,1)}
    sample_sites = []
    input_modes = {}
    used_sites = set()
    check(program["kind"] == (0 if pixel else 1) and tuple(program["model"]) in {(4, 0), (4, 1), (5, 0)}, "model")
    nodes, values, inputs, outputs, buffers = [], {}, {}, {}, {}
    temps = None
    active = returned = False

    def emit(op, *args):
        check(len(nodes) < 8192, "budget")
        nodes.append((op, *args))
        return len(nodes) - 1

    for ins in program["instructions"]:
        op, args, control = ins["opcode"], ins["arguments"], ins["control"]
        check(not returned and not ins["extensions"], "instruction")
        if op in IO or (pixel and op in pixel_io):
            check(not active and (control in range(1,8) if op in pixel_io else control == 0),
                  "declaration")
            kind, trailing = (pixel_io if op in pixel_io else IO)[op]
            (row,), end = read_operands(args, 1)
            slot, = slots(row, kind, 1)
            table = inputs if kind == 1 else outputs
            check(end + trailing == len(args) and slot < 32 and slot not in table, "declaration")
            lanes = mask(row)
            table[slot] = (lanes, tuple(args[end:]))
            if kind == 1:
                if pixel:
                    input_modes[slot]=control
                for lane in lanes:
                    values[kind, slot, lane] = emit("input", slot, lane)
        elif op == 89:
            (row,), end = read_operands(args, 1)
            slot, size = slots(row, 8, 2)
            check(not active and control == 0 and end == len(args) and
                  slot < 14 and slot not in buffers and 0 < size <= 4096, "buffer")
            buffers[slot] = size
        elif pixel and op in (88,90):
            check(not active, "declaration")  # Exact typed declarations checked by texture routes.
        elif op == 104:
            check(not active and control == 0 and len(args) == 1 and
                  temps is None and 0 <= args[0] <= 4096, "declaration")
            temps = args[0]
        elif op == 106:
            # No global floating-point/refactoring/precision flags are changed.
            check(not active and not args and control in (0, 1), "global_flags")
        elif op == 62:
            check(control == 0 and not args, "return")
            returned = True
        else:
            active = True
            check(op in OPS or (pixel and op in (69,*PIXEL_ARITH)), "opcode")
            check(control in (0, 4), "controls")  # D3D10 saturate is token bit 13.
            name, arity = ("sample",3) if op == 69 else (PIXEL_ARITH if op in PIXEL_ARITH else OPS)[op]
            (dst, *src), end = read_operands(args, arity + 1)
            kind = dst["kind"]
            check(end == len(args) and kind in (0, 2), "destination")
            slot, = slots(dst, kind, 1)
            lanes = mask(dst)
            check((kind == 0 and temps is not None and slot < temps) or
                  (kind == 2 and slot in outputs and set(lanes) <= set(outputs[slot][0])),
                  "destination")
            writes = {}
            dot = None
            if name.startswith("dp"):
                n = int(name[2])
                dot = emit(name, *(source(row, lane, values, buffers, emit)
                                   for row in src for lane in range(n)))
            if name == "sample":
                coord,tex,sampler = src
                site = pixel_routes.get(ins["offset"])
                t, = slots(tex,7,1)
                a, = slots(sampler,6,1)
                check(site is not None and site["route"] is not None and site["opcode"]==69 and
                      (site["texture"],site["sampler"],site["control"])==(t,a,control) and
                      not site["extensions"] and site["texture_declaration"]["control"]==3 and
                      site["sampler_declaration"]["control"]==0, "sample_route")
                token=tex["token"]
                check(token & 15 == 6 and all((x in (1,2,5)) for x in
                      ((site["texture_declaration"]["payload"][0] >> (4*m)) & 15
                       for m in range(4))), "sample_type")
                coords=tuple(source(coord,i,values,buffers,emit) for i in range(2))
                sample_index=len(sample_sites)
                sample_sites.append(dict(texture=t,sampler=a,coordinates=coords,offset=ins["offset"],resource=site["route"].get("name")))
                used_sites.add(ins["offset"])
            for lane in lanes:
                if name == "sample":
                    channel=(token>>(4+2*lane))&3
                    value=emit("sample_channel",sample_index,channel)
                else:
                    value = dot if dot is not None else emit(name, *(source(
                        row, lane, values, buffers, emit) for row in src))
                writes[kind, slot, lane] = emit("sat", value) if control == 4 else value
            values.update(writes)  # Every lane reads the pre-instruction register state.
    check(returned and bool(outputs), "return")
    check(all((2, slot, lane) in values for slot, (lanes, _) in outputs.items()
              for lane in lanes), "output")
    check(not pixel or used_sites == set(pixel_routes), "sample_route")
    return dict(nodes=nodes, inputs=inputs, buffers=buffers, sample_sites=sample_sites, input_modes=input_modes, outputs={
        slot: dict(semantic=semantic, lanes={lane: values[2, slot, lane] for lane in lanes})
        for slot, (lanes, semantic) in outputs.items()})


def f32(value):
    check(math.isfinite(value) and abs(value) <= 3.4028234663852886e38, "float_domain")
    value, = struct.unpack("<f", struct.pack("<f", value))
    check(value == 0.0 or abs(value) >= 2 ** -126, "float_domain")
    return value


def f32_bits(value):
    return struct.unpack("<I", struct.pack("<f", f32(value)))[0]


def from_bits(raw):
    return f32(struct.unpack("<f", struct.pack("<I", raw))[0])


def evaluate_words(plan, inputs, constants, sample=None, live=None):
    # D3D registers contain raw DWORDs. LT emits an all-bits-set mask and
    # MOVC tests bits, not floating-point truthiness (including negative zero).
    values, sampled = [], {}
    for i,(op,*ix) in enumerate(plan["nodes"]):
        if live is not None and i not in live:
            values.append(None)
            continue
        if op == "input":
            word = f32_bits(inputs[ix[0]][ix[1]])
        elif op == "constant":
            word = f32_bits(constants[ix[0]][ix[1]][ix[2]])
        elif op == "sample_channel":
            site_idx, channel = ix
            check(sample is not None, "sample_provider")
            if site_idx not in sampled:
                site = plan["sample_sites"][site_idx]
                sample_result = sample(site["texture"],site["sampler"],
                                       *(from_bits(values[i]) for i in site["coordinates"]))
                check(isinstance(sample_result,(tuple,list)) and len(sample_result)==4, "sample_value")
                sampled[site_idx]=tuple(f32_bits(v) for v in sample_result)
            word=sampled[site_idx][channel]
        elif op == "literal":
            word = ix[0]
        elif op == "mov":
            word = values[ix[0]]
        elif op == "movc":
            word = values[ix[1] if values[ix[0]] != 0 else ix[2]]
        elif op == "neg":
            word = values[ix[0]] ^ 0x80000000
        elif op == "abs":
            word = values[ix[0]] & 0x7fffffff
        else:
            a, *rest = (from_bits(values[x]) for x in ix)
            if op == "lt":
                values.append(0xffffffff if a < rest[0] else 0)
                continue
            if op == "sat":
                value = (0.0 if a <= 0.0 else min(a, 1.0))
            elif op == "add":
                value = a + rest[0]
            elif op == "div":
                check(rest[0] != 0.0, "float_domain")
                value = a / rest[0]
            elif op == "mul":
                value = a * rest[0]
            elif op == "min":
                value = min(a,rest[0])
            elif op == "gamma":
                g=rest[0]
                check(g>0.0 and a>=0.0,"float_domain")
                if a==0.0:
                    value=0.0
                else:
                    x=f32(f32(math.log2(a))*g)
                    check(-126.0<=x<=127.0,"float_domain")
                    value=math.exp2(x)
            elif op == "log2":
                check(a>0.0, "float_domain")
                value = math.log2(a)
            elif op == "exp2":
                check(-126.0<=a<=127.0, "float_domain")
                value = math.exp2(a)
            elif op == "mad":
                value = f32(a * rest[0]) + rest[1]
            else:
                check(op in ("dp2", "dp3", "dp4"), "node")
                n = int(op[2])
                src = [a, *rest]
                value = f32(a * src[n])
                for i in range(1, n):
                    value = f32(value + f32(src[i] * src[n + i]))
            word = f32_bits(value)
        values.append(word)
    return values


def evaluate(plan, inputs, constants, sample=None, *, live=None):
    values=evaluate_words(plan,inputs,constants,sample,live)
    return {slot: {lane: from_bits(values[index]) for lane, index in row["lanes"].items()}
            for slot, row in plan["outputs"].items()}


def reference_fixture(plan, sample=None, *, live=None):
    """Exercise authenticated instructions with fixture inputs, not scene data."""
    inputs, constants = {}, {}
    for op, *key in plan["nodes"]:
        if op == "input":
            slot, lane = key
            inputs.setdefault(slot, {})[lane] = (slot + 1) * (lane + 1) / 8.0
        elif op == "constant":
            slot, index, lane = key
            constants.setdefault(slot, {}).setdefault(index, {})[lane] = (
                (slot + 1) * (index + 1) + lane) / 32.0
    return evaluate(plan, inputs, constants, sample,live=live)
