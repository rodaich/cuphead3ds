"""Bind live CPU fragment words to the exact original pixel-stage buffers."""
from .cuphead_opening_fragment_c import live_indices, output_indices
from .cuphead_opening_rdef import bind_vertex_buffers
from .cuphead_opening_shader_bindings import KINDS, bindings, names_for, rows as serialized_rows
from .cuphead_opening_unity_constants import bind_unity_stage_buffers


def need(ok):
    if not ok:
        raise ValueError("opening_fragment_constants_unverified")


def fragment_routes(shader_tree, passes, registers, plans, keys):
    authored = shader_tree["m_ParsedForm"]["m_SubShaders"][0]["m_Passes"]
    need(registers is not None and len(authored)==len(passes)==len(registers)==len(plans)==3 and
         len(keys)==len(KINDS) and len(set(keys))==len(KINDS))
    materials = {name:(i, 1 if kind=="scalar" else 4) for i,(name,kind) in
                 enumerate(zip(keys,KINDS,strict=True)) if kind!="texture"}
    result=[]
    for n, stage in enumerate(passes):
        variants=stage["progFragment"]
        regs=registers[n]["progFragment"]
        need(len(variants)==len(regs)==len(plans[n])==1 and plans[n][0]["plan"] is not None)
        shader,reg,plan=variants[0],regs[0],plans[n][0]["plan"]
        # The compiled C consumes only this same live dependency set.
        live=live_indices(plan,output_indices(plan))
        words=sorted({tuple(node[1:]) for i,node in enumerate(plan["nodes"])
                      if i in live and node[0]=="constant"})
        query={"nodes":[("constant",*w) for w in words]}
        need(reg["sha256"]==shader["shader_sha256"] and len(words)<=64)
        if not words:
            rows=[]
        elif shader["reflection_phase"] is None:
            rows=bind_vertex_buffers(shader,reg,query)
        else:
            rows=bind_unity_stage_buffers(authored[n],shader,reg,query,"progFragment")["routes"]
        need([(r["buffer_slot"],r["vector"],r["lane"]) for r in rows]==words)
        stage_metadata=serialized_rows(authored[n]["progFragment"],"m_SubPrograms")
        ordinal=shader["entry_index"]
        need(type(ordinal) is int and 0<=ordinal<len(stage_metadata))
        entry=stage_metadata[ordinal]
        need((entry["m_BlobIndex"],entry["m_GpuProgramType"],entry["m_ShaderHardwareTier"])==
             (shader["index"],shader["unity_type"],shader["tier"]))
        authored_bindings=bindings(entry,names_for(authored[n]),dict(zip(keys,KINDS,strict=True)))
        for row in rows:
            material=materials.get(row["variable"])
            if material is not None:
                typed=authored_bindings.get(row["variable"])
                cb=typed.get("buffer") if typed else None
                need(cb is not None and cb["name"]==row["buffer_name"] and
                     cb["slot"]==row["buffer_slot"] and cb["size"]==row["buffer_size"] and
                     row["variable_offset"]<4*typed["dimension"])

            offset=row["variable_offset"]
            need(offset>=0 and offset%4==0 and
                 (material is None or (offset < material[1]*4 and offset//4 < 4)))
            row["material_key"]=material[0] if material else None
        result.append(rows)
    return result


def emit_routes(passes):
    def quote(name):
        need(isinstance(name,str) and 0<len(name)<=256 and "\0" not in name)
        return '"'+''.join(f"\\{v:03o}" for v in name.encode("utf-8"))+'"'
    need(len(passes)==3)
    out=['#include "cuphead_opening_fragment_constants.h"']
    fields=[]
    for p,rows in enumerate(passes):
        need(len(rows)<=64)
        name=f"ps_words_{p}"
        if rows:
            out.append(f"static const CupOpeningFragmentConstant {name}[]={{")
            for row in rows:
                slot,vec,lane,off=(row[x] for x in ("buffer_slot","vector","lane","variable_offset"))
                need(0<=slot<14 and 0<=vec<4096 and 0<=lane<4 and 0<=off<=65532 and off%4==0)
                key=row["material_key"] if row["material_key"] is not None else 255
                need(key==255 or 0<=key<len(KINDS))
                out.append(f"    {{{{{slot}u,{vec}u,{lane}u}},"
                           f"{{{quote(row['buffer_name'])},{quote(row['variable'])},{off}u}},{key}u}},")
            out.append("};")
        fields.append(f"    {{{name if rows else '0'},{len(rows)}u}},")
    out.extend(["const CupOpeningFragmentConstants cup_original_opening_fragment_constants[3]={",
                *fields,"};"])
    return ("\n".join(out)+"\n").encode("ascii")
