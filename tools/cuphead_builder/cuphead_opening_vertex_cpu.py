"""Compile original vertex arithmetic to the CPU rasterizer's exact PS lane ABI."""
from .cuphead_opening_fragment_c import emit_kernel_pack,live_indices,output_indices,varying_words


def vertex_roots(vs,ps,stage,links):
    def need(ok,phase):
        if not ok:
            raise ValueError("opening_vertex_cpu_"+phase)
    need(links["vertex_sha256"]==stage["shader_sha256"],"identity")
    positions=[x for x in stage["signatures"]["outputs"] if
               (x["name"],x["index"],x["system"],x["kind"],x["used"])==("SV_POSITION",0,1,3,15)]
    need(len(positions)==1,"position")
    position=vs["outputs"][positions[0]["register"]]["lanes"]
    roots=[position[i] for i in range(4)]
    owners={}
    for row in links["links"]:
        for lane in range(4):
            if row["mask"] & (1<<lane):
                key=row["pixel_register"],lane
                need(key not in owners,"varying")
                owners[key]=row
    for slot,_,lane in varying_words(ps,live_indices(ps,output_indices(ps))):
        row=owners.get((slot,lane))
        need(row is not None and not row["rasterized"] and row["component_type"]==3,"varying")
        need(ps["input_modes"].get(slot) in (2,4),"interpolation")
        roots.append(vs["outputs"][row["vertex_register"]]["lanes"][lane])
    return roots


def emit_cpu_vertices(plans,fragments,stages,links,*,bind_identity=False):
    if any(len(a)!=3 for a in (plans,fragments,stages,links)) or not all(plans) or not all(fragments):
        raise ValueError("opening_vertex_cpu_prerequisite")
    roots=[vertex_roots(v,p,s,l) for v,p,s,l in zip(plans,fragments,stages,links,strict=True)]
    return emit_kernel_pack(plans,roots,"cup_original_opening_cpu_vertices",
                            shader_digests=[stage["shader_sha256"] for stage in stages] if bind_identity else None)
