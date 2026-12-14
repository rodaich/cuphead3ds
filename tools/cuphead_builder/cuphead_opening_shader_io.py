"""SM4/5 signature rows and explicit vertex-to-fragment lane links.

The six-DWORD legacy row format is implemented independently from the
shader instructions. See Wine vkd3d-shader/dxbc.c shader_parse_signature
and Microsoft's DxilProgramSignatureElement for lane-mask terminology.
"""
import struct


def require(valid, phase):
    if not valid:
        raise ValueError("opening_shader_io_" + phase)


def signature(data, tag):
    require(8 <= len(data) <= 65536, "extent")
    count, start = struct.unpack_from("<II", data)
    require(start == 8 and count <= 64 and start + count * 24 <= len(data), "extent")
    end = start + count * 24
    seen, occupied, result = set(), {}, []
    for i in range(count):
        off, index, system, kind, reg, packed = struct.unpack_from("<6I", data, start + i * 24)
        require(end <= off < len(data), "name")
        nz = data.find(b"\0", off, off + 65)
        require(nz > off and all(
            a == 95 or 48 <= a <= 57 or 65 <= a <= 90 or 97 <= a <= 122 for a in data[off:nz]), "name")
        name = data[off:nz].decode("ascii").upper()
        mask, use = packed & 15, (packed >> 8) & 15
        require(mask and not (packed & ~0x0f0f) and kind in (1, 2, 3), "mask")
        require(reg < 32 and index < 64 and (name, index) not in seen and
                not occupied.get(reg, 0) & mask, "slot")
        seen.add((name, index))
        occupied[reg] = occupied.get(reg, 0) | mask
        result.append(dict(name=name, index=index, system=system, kind=kind, register=reg,
                           mask=mask, used=(use & mask) if tag == b"ISGN" else (mask & ~use)))
    return result


def shader_signatures(parts):
    require(b"ISGN" in parts and b"OSGN" in parts and not
            {b"ISG1", b"OSG1", b"OSG5"}.intersection(parts), "format")
    return dict(inputs=signature(parts[b"ISGN"], b"ISGN"), outputs=signature(parts[b"OSGN"], b"OSGN"))


def link_pass(vs, ps):
    require(vs["signatures"] is not None and ps["signatures"] is not None, "format")
    source = {(row["name"], row["index"]): row for row in vs["signatures"]["outputs"]}
    link = []
    for dest in ps["signatures"]["inputs"]:
        if not dest["used"]:
            continue
        key = dest["name"], dest["index"]
        producer = source.get(key)
        require(producer is not None and producer["kind"] == dest["kind"] and
                producer["system"] == dest["system"] and not dest["used"] & ~producer["used"], "link")
        # Ordinary varyings and rasterized SV_POSITION are different routes.
        require(dest["system"] in (0, 1) and (dest["system"] != 1 or key == ("SV_POSITION", 0)), "system")
        link.append(dict(semantic=key, system=dest["system"], component_type=dest["kind"],
                         vertex_register=producer["register"], pixel_register=dest["register"],
                         mask=dest["used"], rasterized=dest["system"] == 1))
    return dict(vertex_sha256=vs["shader_sha256"], pixel_sha256=ps["shader_sha256"], links=link)


def opening_links(passes):
    out = []
    for stage in passes:
        vs, ps = stage["progVertex"], stage["progFragment"]
        require(len(vs) == len(ps) == 1, "variant")
        out.append(link_pass(vs[0], ps[0]))
    return out
