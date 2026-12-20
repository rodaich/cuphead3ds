"""Bind live BlurGamma shader inputs to the original serialized D3D11 layout."""
from .cuphead_opening_fragment_c import live_indices, output_indices
from .cuphead_opening_rdef import bind_vertex_buffers
from .cuphead_opening_shader_bindings import bindings, names_for, rows
from .cuphead_opening_shader_registers import opening_registers
from .cuphead_opening_unity_constants import bind_unity_stage_buffers
from .cuphead_opening_vertex_cpu import vertex_roots
from .cuphead_opening_fx_shader_identity import digest


def need(ok):
    if not ok:
        raise ValueError("opening_blur_draw_binding_unverified")


def stage_rows(authored,stage,shader,reg,plan,roots,parameter):
    live=live_indices(plan,roots)
    words=sorted({tuple(node[1:]) for i,node in enumerate(plan["nodes"])
                  if i in live and node[0]=="constant"})
    variants=rows(authored[stage],"m_SubPrograms")
    ordinal=shader["entry_index"]
    need(type(ordinal) is int and 0<=ordinal<len(variants) and len(words)<=64 and
         reg["sha256"]==shader["shader_sha256"])
    entry=variants[ordinal]
    need((entry["m_BlobIndex"],entry["m_GpuProgramType"],entry["m_ShaderHardwareTier"])==
         (shader["index"],shader["unity_type"],shader["tier"]))
    query={"nodes":[("constant",*w) for w in words]}
    if not words:
        bound=[]
    elif shader["reflection_phase"] is None:
        bound=bind_vertex_buffers(shader,reg,query)
    else:
        bound=bind_unity_stage_buffers(authored,shader,reg,query,stage)["routes"]
    need([(r["buffer_slot"],r["vector"],r["lane"]) for r in bound]==words)
    typed=bindings(entry,names_for(authored),{parameter:"vector"}).get(parameter)
    result=[]
    for loc,row in zip(words,bound,strict=True):
        offset=row["variable_offset"]
        need(0<=offset<=65532 and offset%4==0)
        lane=255
        if row["variable"]==parameter:
            cb=typed["buffer"] if typed else None
            need(cb and typed["dimension"]==4 and
                 (cb["name"],cb["slot"],cb["size"])==(row["buffer_name"],row["buffer_slot"],row["buffer_size"]) and
                 offset<16)
            lane=offset//4
        result.append((loc,row["buffer_name"],row["variable"],offset,lane))
    return result


def build(tree,passes,vs,ps,links,parameter):
    authored=tree["m_ParsedForm"]["m_SubShaders"][0]["m_Passes"]
    need(len(authored)==len(passes)==len(vs)==len(ps)==len(links)==4 and
         type(parameter) is str and parameter.isascii() and parameter.isidentifier())
    result=[]
    for source,stages,regs,v,p,link in zip(authored,passes,opening_registers(passes),vs,ps,links,strict=True):
        need(all(len(stages[s])==1 for s in ("progVertex","progFragment")))
        vert,pixel=stages["progVertex"][0],stages["progFragment"][0]
        need(link["pixel_sha256"]==pixel["shader_sha256"])
        args=[]
        for stage,k,plan,roots in (("progVertex",vert,v,vertex_roots(v,p,vert,link)),
                                   ("progFragment",pixel,p,output_indices(p))):
            args.append(stage_rows(source,stage,k,regs[stage][0],plan,roots,parameter))
        sites=p["sample_sites"]
        need(len(sites)==7 and len({s["offset"] for s in sites})==7)
        expected={tuple(s[k] for k in ("resource","texture","sampler")) for s in sites}
        need(len(expected)==1)
        resource,texture,sampler=next(iter(expected))
        need(resource=="_MainTex" and 0<=texture<=127 and 0<=sampler<=15 and
             any(r[-1]!=255 for seq in args for r in seq))
        result.append((vert["shader_sha256"],pixel["shader_sha256"],*args,(resource,texture,sampler)))
    return result


def emit(programs):
    def quote(value):
        need(type(value) is str and 0<len(value)<=256 and "\0" not in value)
        return '"'+''.join(f"\\{x:03o}" for x in value.encode("utf-8"))+'"'
    need(len(programs)==4)
    out=['#include "cuphead_opening_blur_submit.h"']
    output=[]
    for i,(v,p,vs,ps,(res,tex,smp)) in enumerate(programs):
        for stage,h in (("v",v),("p",p)):
            out.append(f"static const uint8_t {stage}key{i}[]={digest(h)};")
        tables=[]
        for stage,words in (("v",vs),("p",ps)):
            name=f"{stage}lanes{i}"
            need(len(words)<=64)
            if words:
                out.append(f"static const CupOpeningBlurLane {name}[]={{")
                for (slot,vec,lane),buf,var,off,parameter in words:
                    out.append(f"  {{{{{slot}u,{vec}u,{lane}u}},{quote(buf)},{quote(var)},{off}u,{parameter}u}},")
                out.append("};")
            tables.append(name if words else "0")
        routes=f"{{{quote(res)},{tex}u,{smp}u,CUP_OPENING_SOURCE}}"
        output.append(f"  {{vkey{i},pkey{i},{tables[0]},{tables[1]},{len(vs)}u,{len(ps)}u,{routes}}},")
    return ("\n".join([*out,"const CupOpeningBlurDrawBinding cup_original_opening_blur_draw_bindings[4]={",
                       *output,"};"])+"\n").encode("ascii")
