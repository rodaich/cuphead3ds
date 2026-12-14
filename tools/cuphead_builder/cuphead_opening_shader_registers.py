"""Private opening shader IR: recover D3D11 declarations and sample operands.

Microsoft DirectX-Headers, D3D12TokenizedProgramFormat.hpp, defines the wire
format. Slots here are DXBC slots; this does not assign PICA texture units
or claim to translate shader instructions.
"""
from .cuphead_opening_dxbc import need

DECLARATIONS = {88: ("textures", 7, 1, 1), 89: ("buffers", 8, 2, 0),
                90: ("samplers", 6, 1, 0)}
SAMPLE_ARITY = {69: 4, 70: 5, 71: 5, 72: 5, 73: 6, 74: 5}


def operand(words, cursor, depth=0):
    def read(count):
        nonlocal cursor
        end = cursor + count
        need(end <= len(words), "opening_register_extent")
        data = words[cursor:end]
        cursor = end
        return data

    need(depth < 8, "opening_register_operand")
    token, = read(1)
    components, kind, dimensions = token & 3, (token >> 12) & 255, (token >> 20) & 3
    need(components < 3 and not (components == 2 and ((token >> 2) & 3) == 3),
         "opening_register_operand")
    extensions = []
    more = bool(token >> 31)
    while more:
        need(len(extensions) < 8, "opening_register_operand")
        extension, = read(1)
        extensions.append(extension)
        more = bool(extension >> 31)
    indices = []
    for i in range(dimensions):
        rep = (token >> (22 + i * 3)) & 7
        need(rep <= 4, "opening_register_operand")
        raw = read((1, 2, 0, 1, 2)[rep])
        relative = None
        if rep >= 2:
            relative, cursor = operand(words, cursor, depth + 1)
        indices.append((rep, raw, relative))
    literal = ()
    if kind in (4, 5):
        need(not indices and components in (1, 2), "opening_register_operand")
        literal = read((1 if components == 1 else 4) * (kind - 3))
    return dict(token=token, extensions=extensions, kind=kind, indices=indices,
                literal=literal), cursor


def slots(row, kind, count):
    indices = row["indices"]
    need(row["kind"] == kind and not row["extensions"] and len(indices) == count and
         all(rep == 0 for rep, _, _ in indices), "opening_register_slot")
    return tuple(raw[0] for _, raw, _ in indices)


def shader_registers(program):
    need(tuple(program["model"]) in {(4, 0), (4, 1), (5, 0)}, "opening_register_model")
    result = {key: {} for key in ("textures", "buffers", "samplers")}
    samples = []
    for inst in program["instructions"]:
        op, args = inst["opcode"], inst["arguments"]
        if op in DECLARATIONS:
            group, kind, count, trailing = DECLARATIONS[op]
            row, end = operand(args, 0)
            idx, *extent = slots(row, kind, count)
            need(not inst["extensions"] and end + trailing == len(args), "opening_register_declaration")
            need(idx not in result[group], "opening_register_duplicate")
            result[group][idx] = dict(offset=inst["offset"], control=inst["control"],
                                      extent=extent, payload=args[end:])
        elif op in SAMPLE_ARITY:
            parsed, end = [], 0
            for _ in range(SAMPLE_ARITY[op]):
                row, end = operand(args, end)
                parsed.append(row)
            need(end == len(args), "opening_register_extent")
            tex, = slots(parsed[2], 7, 1)
            sampler, = slots(parsed[3], 6, 1)
            samples.append(dict(offset=inst["offset"], opcode=op, texture=tex,
                                sampler=sampler, control=inst["control"],
                                extensions=inst["extensions"], operands=parsed))
    need(all(row["texture"] in result["textures"] and row["sampler"] in result["samplers"]
             for row in samples), "opening_register_undeclared")
    result["samples"] = samples
    return result


def opening_registers(passes):
    return [{stage: [dict(entry=program["entry_index"], sha256=program["shader_sha256"],
                          **shader_registers(program)) for program in variants]
             for stage, variants in shader_pass.items()} for shader_pass in passes]
