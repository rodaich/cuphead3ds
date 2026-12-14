"""Bound the legacy SM4/5 reflection and associate live cbuffer reads.

Reference for RDEF table shapes: Wine 10.0
dlls/d3dcompiler_43/reflection.c (d3dcompiler_parse_rdef/variables).
Data remains private; the renderer must still supply the actual values.
"""
import struct


def need(ok, phase):
    if not ok:
        raise ValueError("opening_rdef_" + phase)


def parse(data, model):
    need(28 <= len(data) <= 1 << 20, "extent")
    nc, cb_off, nr, res_off, target, _, _ = struct.unpack_from("<7I", data)
    need(tuple(model) in {(4, 0), (4, 1), (5, 0)} and
         (target & 0xffff) == ((model[0] << 8) | model[1]), "version")
    v5 = model[0] == 5
    header_end = 60 if v5 else 28
    need(len(data) >= header_end, "extent")

    # Retain exact variable/resource names; strings may live between tables.
    def name(off):
        need(header_end <= off < len(data), "name")
        end = data.find(b"\0", off, off + 257)
        need(end > off and all(32 <= n < 127 for n in data[off:end]), "name")
        return data[off:end].decode("ascii")

    def rows(off, n, width, cap):
        need(0 <= n <= cap and (n == 0 or
             (off % 4 == 0 and header_end <= off <= len(data) and n * width * 4 <= len(data) - off)),
             "extent")
        return (struct.unpack_from("<" + "I" * width, data, off + i * width * 4) for i in range(n))

    lookup, values = {}, {}
    for row in rows(res_off, nr, 8, 256):
        noff, kind, _, _, _, slot, count, _ = row
        if kind != 0:
            continue
        label = name(noff)
        need(slot < 14 and count == 1 and label not in lookup and slot not in lookup.values(), "binding")
        lookup[label] = slot

    for noff, n, voff, size, flags, kind in rows(cb_off, nc, 6, 64):
        if kind != 0:
            continue
        label = name(noff)
        need(label in lookup and lookup[label] not in values and 0 < size <= 65536 and size % 16 == 0,
             "buffer")
        variables = []
        named = set()
        for row in rows(voff, n, 10 if v5 else 6, 2048):
            no, offset, width, varflags, type_offset, default_offset, *_ = row
            member = name(no)
            need(member not in named and offset % 4 == 0 and 0 < width <= size and offset <= size-width and
                 header_end <= type_offset <= len(data)-16 and type_offset % 4 == 0 and
                 (not default_offset or header_end <= default_offset <= len(data)-width), "variable")
            variables.append(dict(name=member, offset=offset, size=width, flags=varflags, type_offset=type_offset))
            named.add(member)
        variables.sort(key=lambda v: v["offset"])
        need(all(l["offset"] + l["size"] <= r["offset"] for l, r in zip(variables, variables[1:])),
             "variable")
        values[lookup[label]] = dict(name=label,size=size,flags=flags,variables=variables)
    need(set(values) == set(lookup.values()), "binding")
    return values


def bind_vertex_buffers(shader, registers, plan):
    reflection = shader["reflection"]
    need(reflection is not None and registers["sha256"] == shader["shader_sha256"], "missing")
    reads = sorted({tuple(node[1:]) for node in plan["nodes"] if node[0] == "constant"})
    routes = []
    for slot, vector, lane in reads:
        register = registers["buffers"].get(slot)
        cb = reflection.get(slot)
        need(register is not None and cb is not None and len(register["extent"]) == 1 and
             vector < register["extent"][0] and (vector+1)*16 <= cb["size"], "buffer_read")
        offset = 16*vector + 4*lane
        var = next((v for v in cb["variables"] if v["offset"] <= offset <= v["offset"] + v["size"] - 4), None)
        need(var is not None, "padding_read")
        routes.append(dict(buffer_slot=slot, buffer_name=cb["name"], buffer_size=cb["size"],
                           vector=vector, lane=lane, byte_offset=offset, variable=var["name"],
                           variable_offset=offset-var["offset"]))
    return routes
