"""Decode original Unity 2017 Sprite topology, not final dynamic-atlas UVs."""
import math
import struct

try:
    from .cuphead_stage_index import StageIndexError
except ImportError:
    from cuphead_stage_index import StageIndexError

MAX_MESH_BYTES = 16 * 1024 * 1024


def require(condition, reason):
    if not condition:
        raise StageIndexError(reason)


def sprite_mesh_2017(rd, version, endian):
    from UnityPy.helpers.MeshHelper import MeshHandler

    require(version[0] == 2017 and endian == "<", "unsupported Sprite mesh ABI")
    vd = rd.m_VertexData
    require(vd is not None and type(vd.m_VertexCount) is int and 0 < vd.m_VertexCount <= 65535,
            "invalid Sprite vertex count")
    n = vd.m_VertexCount
    channels, raw = vd.m_Channels, vd.m_DataSize
    require(channels and len(channels) <= 8 and isinstance(raw, bytes) and len(raw) <= MAX_MESH_BYTES,
            "unsupported Sprite vertex data")
    require(channels[0].dimension == 3 and channels[0].format == 0, "missing binary32 Sprite positions")
    mesh = MeshHandler(rd, version, endianess=endian)
    for ci, c in enumerate(channels):
        require(type(c.dimension) is int and 0 <= c.dimension <= 4
                and type(c.stream) is int and 0 <= c.stream < 8
                and type(c.offset) is int and 0 <= c.offset <= 255,
                "unsupported Sprite channel descriptor")
        require(not c.dimension or ci != 2 or c.format != 2 or c.dimension == 4,
                "unsupported packed color shape")
        require(not c.dimension or ci != 3 or c.dimension == 2, "unsupported UV0 shape")
    streams = mesh.get_streams(channels, n)
    intervals = {}
    for c in channels:
        if not c.dimension:
            continue
        st = streams[c.stream]
        width = c.dimension * mesh.get_channel_component_size(c)
        end = c.offset + width
        require(end <= st.stride and st.offset + (n - 1) * st.stride + end <= len(raw),
                "Sprite channel exceeds validated vertex bytes")
        seen = intervals.setdefault(c.stream, [])
        require(all(not (c.offset < b and a < end) for a, b in seen), "overlapping Sprite channels")
        seen.append((c.offset, end))
    index_buffer = rd.m_IndexBuffer or ()
    require(0 < len(index_buffer) <= MAX_MESH_BYTES and len(index_buffer) % 2 == 0
            and rd.m_SubMeshes and len(rd.m_SubMeshes) <= 1024, "unsupported Sprite index buffer")
    ib = bytes(index_buffer)
    triangles, spans = [], []
    for sub in rd.m_SubMeshes:
        start, count, first, size = sub.firstByte, sub.indexCount, sub.firstVertex, sub.vertexCount
        require(all(type(v) is int for v in (start, count, first, size))
                and sub.topology == 0 and sub.baseVertex in (None, 0) and start >= 0 and start % 2 == 0
                and count >= 3 and count % 3 == 0 and start + 2 * count <= len(ib)
                and first >= 0 and size >= 3 and first + size <= n, "unsupported Sprite submesh layout")
        end = start + 2 * count
        require(all(not (start < b and a < end) for a, b in spans), "overlapping Sprite index spans")
        spans.append((start, end))
        indices = struct.unpack_from(f"<{count}H", ib, start)
        require(all(first <= idx < first + size for idx in indices), "Sprite index outside submesh vertex range")
        triangles.append([indices[i:i+3] for i in range(0, count, 3)])
    mesh.process()

    def field(values, dims):
        require(values is not None and len(values) == n
                and all(len(v) == dims and all(math.isfinite(x) for x in v) for v in values),
                "invalid decoded Sprite vertex channel")
        return values

    positions = field(mesh.m_Vertices, 3)
    uv0 = field(mesh.m_UV0, 2) if len(channels) > 3 and channels[3].dimension else None
    return {"positions": positions, "submesh_triangles": triangles, "sprite_raw_uv0": uv0,
            "atlas_uv_verified": False}


def read_sprite_mesh(reader):
    require(reader.type.name == "Sprite", "mesh owner is not the verified original Sprite")
    sprite = reader.parse_as_object(check_read=True)
    return sprite_mesh_2017(sprite.m_RD, reader.version, reader.assets_file.header.endian)
