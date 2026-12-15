"""Bind every original live opening PS texture slot to its private typed view."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re

from .cuphead_opening_fragment_c import live_indices, output_indices
from .cuphead_opening_trace import (CALL, MARKER_CREATES, OUT_ARGS, PTR, REPORT_MAX, SRV_ARGS,
                                    SUCCESS, THIS, VIEWS, live_opening_views, need, srv_argument)
from .cuphead_opening_trace_ia_words import load
from .cuphead_opening_trace_replay import restore_plan
from .cuphead_opening_trace_target import TEX_OUT, VIEW, resource_desc, typed_view


def live_routes(index,p,source_slot):
    need(index["schema"]=="cuphead-opening-dxbc-v3" and type(p) is int and 0<=p<3)
    stage,=index["passes"][p]["progFragment"]
    routing,=index["texture_routes"][p]["progFragment"]
    pixel,=index["pixel_plans"][p]
    need(routing["sha256"]==stage["shader_sha256"] and pixel["phase"] is None)
    plan=restore_plan(pixel["plan"])
    live=live_indices(plan,output_indices(plan))
    routes={}
    for i,op in enumerate(plan["nodes"]):
        if i not in live or op[0]!="sample_channel":
            continue
        site=plan["sample_sites"][op[1]]
        slot,sampler,name,offset=(site[k] for k in ("texture","sampler","resource","offset"))
        need(type(slot) is int and 0<=slot<128 and type(sampler) is int and 0<=sampler<16 and
             isinstance(name,str) and 0<len(name)<=128)
        row,=[r for r in routing["sites"] if r["offset"]==offset and r["texture"]==slot and r["sampler"]==sampler]
        need(row["route"]["slot"]==slot and row["route"]["name"]==name and
             row["route"]["multisampled"] is False and (name=="_MainTex")== (slot==source_slot))
        record=routes.setdefault(slot,dict(name=name,samplers=set()))
        need(record["name"]==name)
        record["samplers"].add(sampler)
    need(len(routes)==2 and source_slot in routes)
    return routes


def sampled_at_draw(data,receipt,marker,routes):
    draw,context,sview,dview,num,source_slot=(receipt[k] for k in
        ("draw_call","context","input_view","output_view","shader_pass","source_slot"))
    lo,hi=marker["range"]
    src,dst=marker["source"],marker["destination"]
    need(marker["shader_candidates"]==[draw] and marker["shader_pass"]==num and
         live_opening_views(data,(lo,hi,src,dst,context),draw,source_slot)==(True,sview,dview))
    resources,views,bindings={},{},{}
    output_matches=False
    for line in data.splitlines():
        if not line.strip():
            continue
        number,owner,method,args,ret=CALL.fullmatch(line).groups()
        call=int(number)
        if call>draw:
            break
        name=method.decode("ascii")
        if owner.startswith(b"ID3D11Device") and ret in SUCCESS:
            if name in MARKER_CREATES:
                m=TEX_OUT.search(args)
                if m:
                    resources[int(m[1],16)]=(call,resource_desc(args))
            elif name in VIEWS and VIEWS[name][1]==0:
                param,_=VIEWS[name]
                out=re.search(rb", "+param.encode()+rb" = &("+PTR+rb")$",args)
                if out:
                    vp=int(out[1],16)
                    views.pop(vp,None)
                    m=VIEW.search(args)
                    if m and (rp:=int(m[1],16)) in resources:
                        born,tex=resources[rp]
                        desc=typed_view(m[2],tex,0) if tex else None
                        views[vp]=(call,rp,born,desc)
            continue
        ref=THIS.search(args)
        if not ref:
            continue
        ptr=int(ref[1],16)
        if name=="Release" and ret in (b"0",b"0x0"):
            resources.pop(ptr,None)
            views.pop(ptr,None)
            if ptr==context:
                bindings.clear()
                output_matches=False
        elif ptr==context and owner.startswith(b"ID3D11DeviceContext"):
            if name in ("ClearState","ExecuteCommandList","SwapDeviceContextState","FinishCommandList",
                        "OMSetRenderTargetsAndUnorderedAccessViews","CSSetUnorderedAccessViews"):
                bindings.clear()
                output_matches=False
            elif name=="OMSetRenderTargets":
                m=OUT_ARGS.search(args)
                output_matches=bool(m and int(m[1],16)==dview)
                if not output_matches:
                    bindings.clear() # unknown alias eviction
            elif name=="PSSetShaderResources":
                m=SRV_ARGS.search(args)
                if not m:
                    bindings.clear()
                    continue
                start,count=int(m[1]),int(m[2])
                need(0<=start<128 and 0<=count<=128-start)
                for slot in routes:
                    if not start<=slot<start+count:
                        continue
                    bindings.pop(slot,None)
                    vp=srv_argument(m[3],count,slot-start)
                    if output_matches and vp in views:
                        state=views[vp]
                        if state[1]!=dst:
                            bindings[slot]=(vp,state)
            elif call==draw and name in ("Draw","DrawIndexed"):
                need(output_matches)
                result={}
                for slot,(vp,state) in bindings.items():
                    _,rp,born,desc=state
                    if views.get(vp)!=state or rp not in resources or resources[rp][0]!=born or not desc:
                        continue
                    if (slot==source_slot and (vp!=sview or rp!=src)) or (slot!=source_slot and rp==src):
                        continue
                    if desc["samples"]!=1:
                        continue
                    result[slot]=dict(view=desc,name=routes[slot]["name"],samplers=sorted(routes[slot]["samplers"]),
                                      resource_creation=born,view_creation=state[0])
                return result
    return None


def texture_kind(item):
    if item is None:
        return "unresolved"
    view=item["view"]
    fmt=view["format"]
    return ("bc" if fmt.startswith("DXGI_FORMAT_BC") else "uncompressed")+"_"+(
        "srgb" if fmt.endswith("_SRGB") else "other_transfer")+"_"+("mipped" if view["levels"]>1 else "single_level")


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("index",type=Path)
    a=p.parse_args()
    phase="inputs"
    try:
        root=a.root.resolve(strict=True)
        binding=load(root/"opening-draw-binding.private.json",4096)
        marker=load(root/"opening-marker-window.private.json",4096)
        samplers=load(root/"opening-sampler-state.private.json",65536)
        need(all(samplers[k]==binding[k] for k in ("draw_call","shader_pass")))
        phase="routes"
        routes=live_routes(load(a.index,REPORT_MAX),binding["shader_pass"],binding["source_slot"])
        phase="views"
        with (root/"opening-surface-views.private.txt").open("rb") as f:
            found=sampled_at_draw(f.read(REPORT_MAX+1),binding,marker,routes)
        need(found is not None)
        complete=set(found)==set(routes) and samplers["complete"] and all(
            str(i) in samplers["samplers"] for row in found.values() for i in row["samplers"])
        phase="output"
        with (root/"opening-sampled-views.private.json").open("x",encoding="utf-8") as f:
            json.dump(dict(draw_call=binding["draw_call"],shader_pass=binding["shader_pass"],
                           complete=complete,views=found),f)
    except (OSError,ValueError,TypeError,KeyError,IndexError):
        print(f"Original Windows DXGI opening sampled views: phase={phase}_unverified azahar=false")
        return 1
    source=texture_kind(found.get(binding["source_slot"]))
    material=texture_kind(next((v for k,v in found.items() if k!=binding["source_slot"]),None))
    print(f"Original Windows DXGI opening sampled views: phase={'verified' if complete else 'incomplete'} "
          f"slots={len(found)}/{len(routes)} source={source} material={material} azahar=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
