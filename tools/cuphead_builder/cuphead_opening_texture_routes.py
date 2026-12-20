"""Correlate Unity 2017 stage-local texture bindings to real DXBC samples.

A route is evidence for the sampler and resource identity in one shader stage,
not a PICA texture-unit assignment or implementation of the sample opcode.
"""
from .cuphead_opening_shader_bindings import integer, names_for, rows


def require(ok):
    if not ok:
        raise ValueError("opening_texture_route_identity")


def stage_routes(entry, names, registers):
    textures = {}
    for row in rows(entry, "m_TextureParams"):
        name = names.get(integer(row, "m_NameIndex", high=(1 << 31) - 1))
        slot = integer(row, "m_Index")
        sampler = integer(row, "m_SamplerIndex", low=-1)
        multi = row["m_MultiSampled"]
        require(name is not None and type(multi) in (bool, int) and multi in (0, 1))
        record = dict(name=name, slot=slot, sampler=sampler, multisampled=bool(multi),
                      dimension=integer(row, "m_Dim", high=127))
        textures.setdefault(slot, []).append(record)

    sites = []
    for sample in registers["samples"]:
        slot, sampler = sample["texture"], sample["sampler"]
        declared = registers["textures"][slot]
        sampler_decl = registers["samplers"][sampler]
        same_slot = textures.get(slot, ())
        exact = [x for x in same_slot if x["sampler"] == sampler and not x["multisampled"]]
        if len(exact) == 1 and len(same_slot) == 1:
            route, reason = exact[0], None
        elif not same_slot:
            route, reason = None, "texture_not_named"
        elif len(same_slot) != 1:
            route, reason = None, "texture_slot_ambiguous"
        else:
            route, reason = None, "sampler_or_sample_kind_unproven"
        sites.append(dict(offset=sample["offset"], opcode=sample["opcode"], texture=slot,
                          sampler=sampler, control=sample["control"], extensions=sample["extensions"],
                          texture_declaration=declared, sampler_declaration=sampler_decl,
                          route=route, unresolved=reason))
    return sites


def opening_texture_routes(tree, compiled, registers, *, pass_count=3):
    authored = tree["m_ParsedForm"]["m_SubShaders"][0]["m_Passes"]
    require(type(pass_count) is int and pass_count in (3,4) and
            len(authored) == len(compiled) == len(registers) == pass_count)
    result = []
    for original, shader, by_stage in zip(authored, compiled, registers, strict=True):
        require(shader.keys() == by_stage.keys())
        names = names_for(original)
        stages = {}
        for stage, variants in shader.items():
            entries = rows(original[stage], "m_SubPrograms")
            require(len(variants) == len(by_stage[stage]))
            out = []
            for program, stage_regs in zip(variants, by_stage[stage], strict=True):
                ordinal = integer(program, "entry_index", high=len(entries) - 1)
                entry = entries[ordinal]
                require((stage_regs["entry"], stage_regs["sha256"]) ==
                        (ordinal, program["shader_sha256"]))
                require((entry["m_BlobIndex"], entry["m_GpuProgramType"], entry["m_ShaderHardwareTier"]) ==
                        (program["index"], program["unity_type"], program["tier"]))
                out.append(dict(entry=ordinal, sha256=program["shader_sha256"],
                                sites=stage_routes(entry, names, stage_regs)))
            stages[stage] = out
        result.append(stages)
    return result
