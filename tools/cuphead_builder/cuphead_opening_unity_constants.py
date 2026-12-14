"""Resolve stripped Unity 2017 D3D11 vertex constants without guessing offsets.

AssetStudio's Shader.cs documents the serialized MatrixParameter,
VectorParameter, ConstantBuffer and BufferBinding wire fields. Microsoft's
HLSL packing rules constrain the layouts; all admissible index units must
produce the same live byte routes. No engine values are synthesized here.
"""
from .cuphead_opening_shader_bindings import integer, names_for, rows
from .cuphead_opening_rdef import bind_vertex_buffers


def need(ok, phase):
    if not ok:
        raise ValueError("opening_unity_constant_" + phase)


def data_model(entry, name, active):
    names, slots, result = set(), set(), {}
    for row in rows(entry, "m_ConstantBufferBindings"):
        label, slot = name(row), integer(row, "m_Index", high=13)
        need(label not in names and slot not in slots, "bindings")
        names.add(label)
        slots.add(slot)
        if slot in active:
            result[label] = slot
    need(set(result.values()) == active, "bindings")
    model = {}
    for buffer in rows(entry, "m_ConstantBuffers"):
        label = name(buffer)
        if label not in result:
            continue
        need(label not in model and not buffer.get("m_StructParams"), "buffers")
        size = integer(buffer, "m_Size", low=16, high=65536)
        need(size % 16 == 0, "buffers")
        variables, identifiers = [], set()
        for key, matrix in (("m_VectorParams",False),("m_MatrixParams",True)):
            for row in rows(buffer,key):
                var = name(row)
                need(var not in identifiers and integer(row,"m_ArraySize") == 0, "shape")
                # Only the 4×4 matrix ABI can be unambiguously recovered from
                # this version's row count, with no separate column count.
                if matrix:
                    integer(row,"m_RowCount",low=4,high=4)
                    width=64
                else:
                    width=4*integer(row,"m_Dim",low=1,high=4)
                variables.append(dict(name=var,raw_index=integer(row,"m_Index"),
                                      size=width,matrix=matrix,unity_type=integer(row,"m_Type",high=127)))
                identifiers.add(var)
        model[label] = dict(name=label,slot=result[label],size=size,variables=variables)
    need(set(model) == set(result), "buffers")
    return model


def candidate(model, scale):
    reflection = {}
    for b in model.values():
        size = b["size"]
        variables = []
        for var in b["variables"]:
            offset, width = var["raw_index"] * scale, var["size"]
            need(offset % 4 == 0 and offset + width <= size and
                 (offset % 16 == 0 if var["matrix"] else offset % 16 + width <= 16), "layout")
            variables.append(dict(var,offset=offset))
        variables.sort(key=lambda x:x["offset"])
        need(all(l["offset"]+l["size"] <= r["offset"] for l,r in zip(variables,variables[1:])), "layout")
        reflection[b["slot"]] = dict(name=b["name"],size=size,variables=variables)
    return reflection


def bind_unity_stage_buffers(authored_pass, shader, registers, plan, stage):
    need(stage in ("progVertex","progFragment"), "identity")
    need(shader["reflection_phase"] == "opening_rdef_missing" and
         registers["sha256"] == shader["shader_sha256"], "identity")
    entries = rows(authored_pass[stage],"m_SubPrograms")
    entry_index = integer(shader,"entry_index",high=len(entries)-1)
    entry = entries[entry_index]
    need((entry["m_BlobIndex"],entry["m_GpuProgramType"],entry["m_ShaderHardwareTier"]) ==
         (shader["index"],shader["unity_type"],shader["tier"]), "identity")
    names = names_for(authored_pass)

    def name(row):
        index = integer(row,"m_NameIndex",high=(1<<31)-1)
        need(index in names, "names")
        return names[index]

    active = {node[1] for node in plan["nodes"] if node[0] == "constant"}
    model = data_model(entry,name,active)
    acceptable = []
    for scale in (1,4,16):
        try:
            reflection = candidate(model,scale)
            routes = bind_vertex_buffers(dict(shader,reflection=reflection),registers,plan)
        except ValueError:
            continue
        acceptable.append((scale,routes))
    need(bool(acceptable), "no_layout")
    canonical = acceptable[0][1]
    need(all(row[1] == canonical for row in acceptable), "ambiguous")
    return dict(routes=canonical,index_scales=[row[0] for row in acceptable])


def bind_unity_vertex_buffers(authored_pass, shader, registers, plan):
    return bind_unity_stage_buffers(authored_pass, shader, registers, plan, "progVertex")
