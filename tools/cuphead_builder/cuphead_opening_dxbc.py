"""Private builder input: bind all three opening Blit passes to exact D3D11 code.

This reads the Unity 2017 single-segment format only. The resulting shader
programs are inputs to translation, not PICA200 binaries or render receipts.
"""
import struct
from hashlib import sha256

D3D11 = 4
# Unity ShaderGpuProgramType -> (DXBC program kind, shader model major).
STAGES = {"progVertex": {15: (1, 4), 16: (1, 5)},
          "progFragment": {17: (0, 4), 18: (0, 5)}}
LIMIT = 32 * 1024 * 1024


def need(valid, step):
    if not valid:
        raise ValueError(step)


def words(raw, offset, count=1):
    return struct.unpack_from("<" + "I" * count, raw, offset)


def instruction_stream(payload):
    """Frame exact ordered SM4/5 instructions without interpreting operands."""
    # https://github.com/microsoft/DirectX-Headers/blob/main/include/directx/D3D12TokenizedProgramFormat.hpp
    need(len(payload)%4==0 and 12<=len(payload)<=1024*1024,"opening_dxbc_instruction_extent")
    tokens=words(payload,0,len(payload)//4)
    need(tokens[1]==len(tokens),"opening_dxbc_instruction_extent")
    out=[]
    cursor=2
    while cursor<len(tokens):
        token=tokens[cursor]
        opcode=token&0x7ff
        start=cursor+1
        control=(token>>11)&0x1fff
        extensions=()
        if opcode==53:  # CUSTOMDATA uses a second complete DWORD for its extent.
            control=token>>11
            need(start<len(tokens),"opening_dxbc_instruction_length")
            count=tokens[start]
            start+=1
        elif opcode in (144,145,146,120) and token>>31:
            # Function-body, function-table, interface and interface call forms
            # can have a distinct full-width length. The opening translator
            # does not bind dynamic linkage dispatch or its declarations.
            raise ValueError("opening_dxbc_dynamic_linkage")
        else:
            count=(token>>24)&0x7f
        end=cursor+count
        need(start<=end<=len(tokens),"opening_dxbc_instruction_length")
        if opcode!=53 and token>>31:
            ext=[]
            more=True
            while more:
                need(start<end and len(ext)<8,"opening_dxbc_instruction_extension")
                ex=tokens[start]
                ext.append(ex)
                start+=1
                more=bool(ex>>31)
            extensions=tuple(ext)
        out.append(dict(offset=cursor,opcode=opcode,control=control,extensions=extensions,
                        arguments=tokens[start:end]))
        cursor=end
    return out


def dxbc(code, kind, model):
    # Unity can prefix the Direct3D container with backend metadata. Never
    # search a different subprogram or accept an ambiguous container signature.
    start = code.find(b"DXBC", 0, 68)
    need(0 <= start <= 64 and len(code) - start >= 32, "opening_dxbc_header")
    raw = code[start:]
    # Microsoft DXC's container and part headers preserve the DXBC envelope:
    # https://github.com/microsoft/DirectXShaderCompiler/blob/main/include/dxc/DxilContainer/DxilContainer.h
    version, size, count = words(raw, 20, 3)
    need(version == 1 and size == len(raw) and 1 <= count <= 64 and
         32 + 4 * count <= size, "opening_dxbc_header")
    table_end = 32 + 4 * count
    parts, extents = {}, []
    for off in words(raw, 32, count):
        need(table_end <= off <= size - 8, "opening_dxbc_chunk")
        tag = raw[off:off + 4]
        length, = words(raw, off + 4)
        end = off + 8 + length
        need(end <= size and tag not in parts and all(32 <= c < 127 for c in tag),
             "opening_dxbc_chunk")
        extents.append((off, end))
        parts[tag] = raw[off + 8:end]
    extents.sort()
    need(all(a[1] <= b[0] for a, b in zip(extents, extents[1:])), "opening_dxbc_chunk")
    shaders = [parts[k] for k in (b"SHDR", b"SHEX") if k in parts]
    need(len(shaders) == 1, "opening_dxbc_shader")
    payload = shaders[0]
    need(len(payload) >= 12 and len(payload) % 4 == 0, "opening_dxbc_shader")
    profile, length = words(payload, 0, 2)
    need(length == len(payload) // 4 and profile >> 16 == kind and
         ((profile >> 4) & 15) == model and (profile & 15) <= 1, "opening_dxbc_shader")
    from .cuphead_opening_shader_io import shader_signatures
    try:
        signatures=shader_signatures(parts)
    except ValueError:
        signatures=None
    from .cuphead_opening_rdef import parse as parse_rdef
    reflection=None
    reflection_phase="opening_rdef_missing"
    if b"RDEF" in parts:
        try:
            reflection=parse_rdef(parts[b"RDEF"],(model,profile & 15))
        except ValueError as error:
            reflection_phase=str(error)
        else:
            reflection_phase=None
    return dict(sha256=sha256(raw).hexdigest(), shader_sha256=sha256(payload).hexdigest(),
                reflection=reflection,reflection_phase=reflection_phase,
                signatures=signatures,
                kind=kind, model=(model, profile & 15), dwords=length,
                parts=tuple(x.decode("ascii") for x in parts),instructions=instruction_stream(payload))


def program(raw, extent, kind, model, unity_type):
    offset, end = extent
    need(end - offset >= 32, "opening_dxbc_subprogram_header")
    version, actual = words(raw, offset, 2)
    need(version == 201708220, "opening_dxbc_subprogram_version")
    need(actual == unity_type, "opening_dxbc_subprogram_type")
    size, = words(raw, offset + 24)
    need(size <= 256, "opening_dxbc_keywords")
    cursor = offset + 28
    keys = []
    for _ in range(size):
        need(cursor + 4 <= end, "opening_dxbc_keywords")
        length, = words(raw, cursor)
        cursor += 4
        padded = (length + 3) & ~3
        need(0 < length <= 256 and cursor + padded <= end, "opening_dxbc_keywords")
        key = raw[cursor:cursor + length].decode("ascii")
        need(key.isidentifier() and key not in keys, "opening_dxbc_keywords")
        keys.append(key)
        cursor += padded
    need(cursor + 4 <= end, "opening_dxbc_subprogram_code")
    length, = words(raw, cursor)
    cursor += 4
    tail = cursor + ((length + 3) & ~3)
    need(offset % 4 == 0 and 0 < length <= end - cursor and tail <= end - 16,
         "opening_dxbc_subprogram_code")
    # Unity 2017 appends source-map/channels and parameter records after the code:
    # https://github.com/AssetRipper/AssetRipper/blob/612d389/Source/AssetRipper.Export.Modules.Shader/ShaderBlob/ShaderSubProgram.cs
    # Keep the parameter span separate: it has not been interpreted or bound.
    source, count = words(raw, tail, 2)
    need(count <= 32 and tail + 8 + 8 * count <= end - 8, "opening_dxbc_channels")
    channels = [words(raw, tail + 8 + 8 * i, 2) for i in range(count)]
    need(all(channel < 32 for channel, _ in channels) and
         len({channel for channel, _ in channels}) == count, "opening_dxbc_channels")
    params = raw[tail + 8 + 8 * count:end]
    groups, = words(params, 0)
    need(1 <= groups <= 1024, "opening_dxbc_parameter_span")
    return dict(keywords=keys, source_map=source, channels=channels,
                parameter_sha256=sha256(params).hexdigest(), parameter_bytes=len(params),
                **dxbc(raw[cursor:cursor + length], kind, model))


def variant_map(tree, decompress, *, pass_count=3):
    need(type(pass_count) is int and pass_count in (3,4), "opening_dxbc_passes")
    platforms, offset, packed, size = (tree[k] for k in
                                       ("platforms", "offsets", "compressedLengths", "decompressedLengths"))
    need(all(type(x) is list and 1 <= len(x) <= 32 for x in (platforms, offset, packed, size)) and
         len(platforms) == len(offset) == len(packed) == len(size) and
         all(type(v) is int for xs in (platforms, offset, packed, size) for v in xs) and
         platforms.count(D3D11) == 1, "opening_dxbc_platform")
    j = platforms.index(D3D11)
    blob = tree["compressedBlob"]
    need(isinstance(blob, (bytes, list, bytearray)) and 0 < len(blob) <= LIMIT,
         "opening_dxbc_storage")
    need(0 <= offset[j] <= len(blob) and 0 < packed[j] <= len(blob) - offset[j] and
         4 <= size[j] <= LIMIT, "opening_dxbc_storage")
    raw = decompress(bytes(blob[offset[j]:offset[j] + packed[j]]), size[j])
    need(type(raw) is bytes and len(raw) == size[j], "opening_dxbc_storage")
    count, = words(raw, 0)
    need(1 <= count <= 4096 and 4 + 8 * count <= len(raw), "opening_dxbc_storage")
    rows = []
    for i in range(count):
        at, size = words(raw, 4 + 8 * i, 2)
        need(4 + 8 * count <= at <= len(raw) and 0 < size <= len(raw) - at,
             "opening_dxbc_storage")
        rows.append((at, at + size))
    extents = sorted(set(rows))
    need(all(a[1] <= b[0] for a, b in zip(extents, extents[1:])), "opening_dxbc_storage")
    subshaders = tree["m_ParsedForm"]["m_SubShaders"]
    need(len(subshaders) == 1 and len(subshaders[0]["m_Passes"]) == pass_count,
         "opening_dxbc_passes")
    passes = []
    cache = {}
    stream_words = 0
    for authored_pass in subshaders[0]["m_Passes"]:
        result = {}
        for stage, kinds in STAGES.items():
            entries = authored_pass[stage]["m_SubPrograms"]
            need(type(entries) is list and 1 <= len(entries) <= 256, "opening_dxbc_passes")
            variants = []
            for entry_index,entry in enumerate(entries):
                gpu, index, tier = (entry[k] for k in ("m_GpuProgramType", "m_BlobIndex",
                                                        "m_ShaderHardwareTier"))
                if gpu not in kinds:
                    continue  # Other compiler platforms use their own blob index namespace.
                need(type(index) is int and 0 <= index < count and
                     type(tier) is int and 0 <= tier <= 3, "opening_dxbc_variant")
                key = (index, gpu)
                if key not in cache:
                    cache[key] = program(raw, rows[index], *kinds[gpu], gpu)
                stream_words+=cache[key]["dwords"]
                need(stream_words<=262144,"opening_dxbc_instruction_budget")
                variants.append(dict(entry_index=entry_index, index=index, unity_type=gpu, tier=tier, **cache[key]))
            need(variants, "opening_dxbc_variant")
            result[stage] = variants
        passes.append(result)
    return passes
