"""Generate private resource identities for each original fragment sample."""
from .cuphead_opening_shader_bindings import KINDS


def emit_sample_routes(plans, keys):
    # Unity 2017 Graphics.Blit binds source to _MainTex on the selected material.
    # Other resources must be the exact texture property written by original IL.
    # https://docs.unity3d.com/2017.4/Documentation/ScriptReference/Graphics.Blit.html
    def need(ok):
        if not ok:
            raise ValueError("opening_fragment_resource_route")

    need(len(plans)==3 and all(p is not None for p in plans) and len(keys)==len(KINDS))
    material={k for k,t in zip(keys,KINDS,strict=True) if t=="texture"}
    need(len(material)==1 and "_MainTex" not in material)
    lines=['#include "cuphead_opening_sample_routes.h"']
    entries=[]
    total=0
    for n,plan in enumerate(plans):
        sites=plan["sample_sites"]
        need(0<len(sites)<=32 and len({s["offset"] for s in sites})==len(sites))
        lines.append(f"static const CupOpeningSampleRoute routes_{n}[]={{")
        for site in sites:
            name=site["resource"]
            need(isinstance(name,str) and 0<len(name)<=256 and "\0" not in name and
                 (name=="_MainTex" or name in material) and
                 0<=site["texture"]<=127 and 0<=site["sampler"]<=15)
            role="CUP_OPENING_SOURCE" if name=="_MainTex" else "CUP_OPENING_MATERIAL"
            escaped='"'+''.join(f"\\{b:03o}" for b in name.encode("utf-8"))+'"'
            lines.append(f"    {{{escaped},{site['texture']}u,{site['sampler']}u,{role}}},")
        lines.append("};")
        entries.append(f"    {{routes_{n},{len(sites)}u}},")
        total+=len(sites)
    lines.extend(["const CupOpeningSampleProgram cup_original_opening_sample_programs[3]={",
                  *entries,"};"])
    return ("\n".join(lines)+"\n").encode("ascii"),total
