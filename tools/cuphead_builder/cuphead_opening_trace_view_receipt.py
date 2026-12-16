"""Join original same-draw PS views and samplers without asserting native equivalence."""
from argparse import ArgumentParser
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path
import re

from .cuphead_opening_trace import REPORT_MAX, need
from .cuphead_opening_trace_blocks import footprint
from .cuphead_opening_trace_ia_words import load
from .cuphead_opening_trace_pixels import LINEAR8
from .cuphead_opening_trace_prior import bounded
from .cuphead_opening_trace_textures import live_routes

WRAPS=dict(WRAP=1,MIRROR=2,CLAMP=3,MIRROR_ONCE=5)
FILTERS=dict(POINT=1,LINEAR=2)
SHA=re.compile(r"[0-9a-f]{64}")


def profile(state):
    """The CPU path cannot model comparison, anisotropy or differing min/mag."""
    m=re.fullmatch(r"D3D11_FILTER_MIN_MAG_MIP_(POINT|LINEAR)|"
                   r"D3D11_FILTER_MIN_MAG_(POINT|LINEAR)_MIP_(POINT|LINEAR)",state["filter"])
    prefix="D3D11_TEXTURE_ADDRESS_"
    u,v=[WRAPS.get(state[k][len(prefix):]) if state[k].startswith(prefix) else None for k in ("u","v")]
    lo,hi=[Decimal(state[k]) for k in ("min_lod","max_lod")]
    if not (m and u and v and lo.is_finite() and hi.is_finite() and lo<=0<=hi):
        return None
    min_mag=FILTERS[m[1] or m[2]]
    return dict(wrap_u=u,wrap_v=v,min_filter=min_mag,mag_filter=min_mag,mip_filter=FILTERS[m[1] or m[3]])


def build_receipt(binding,marker,states,sampled,target,orientation,material,raw,index):
    draw,p,source=(binding[k] for k in ("draw_call","shader_pass","source_slot"))
    need(type(draw) is int and type(p) is int and draw>0 and 0<=p<3 and
         type(source) is int and 0<=source<128 and marker["shader_candidates"]==[draw] and
         marker["shader_pass"]==p and marker["range"][0]<draw<marker["range"][1])
    need(all((d["draw_call"],d["shader_pass"])==(draw,p)
             for d in (states,sampled,target,orientation,material)) and
         states["complete"] is True and sampled["complete"] is True and
         type(orientation["target_top"]) is bool and target["viewport_matches_target"] is True)
    routes=live_routes(index,p,source)
    other,=[s for s in routes if s!=source]
    need(source in routes and set(sampled["views"])==set(map(str,routes)))
    slots=set().union(*(r["samplers"] for r in routes.values()))
    need(bool(slots) and set(states["samplers"])==set(map(str,slots)))
    src=sampled["views"][str(source)]["view"]
    mat=sampled["views"][str(other)]["view"]
    need(src==target["source"] and mat==material["view"] and
         SHA.fullmatch(material["sha256"]) is not None)
    row,rows=footprint(mat)
    need(len(raw)==row*rows and sha256(raw).hexdigest()==material["sha256"])
    shader,=index["passes"][p]["progFragment"]
    digest=shader["shader_sha256"]
    need(SHA.fullmatch(digest) is not None)
    result=[]
    born=set()
    for slot,r in sorted(routes.items()):
        found=sampled["views"][str(slot)]
        v=found["view"]
        role="source" if slot==source else "material"
        sr,vr=(found[k] for k in ("resource_creation","view_creation"))
        need(type(sr) is int and type(vr) is int and 0<=sr<vr<draw and sr not in born and
             found["name"]==r["name"] and found["samplers"]==sorted(r["samplers"]))
        born.add(sr)
        need(all(type(v[k]) is int for k in ("width","height","levels","mip","samples","quality")) and
             1<=v["width"]<=16384 and 1<=v["height"]<=16384 and 0<=v["mip"]<15 and
             v["levels"]==v["samples"]==1 and v["quality"]==0)
        for sampler in sorted(r["samplers"]):
            state=profile(states["samplers"][str(sampler)])
            compatible=(v["format"] in LINEAR8 and v["mip"]==0 if role=="source" else
                        v["format"]=="DXGI_FORMAT_BC3_UNORM")
            result.append(dict(role=role,resource=r["name"],texture_slot=slot,sampler_slot=sampler,
                               view=v,filter=state,restricted_candidate=bool(compatible and state),
                               selected_mip_sha256=material["sha256"] if role=="material" else None))
    return dict(schema="cuphead-opening-stock-views-v1",draw_call=draw,shader_pass=p,
                shader_sha256=digest,rows=result,stock_destination_top=orientation["target_top"],
                native_source_rows_verified=False,native_material_identity_verified=False)


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("index",type=Path)
    a=parser.parse_args()
    try:
        root=a.root.resolve(strict=True)
        fields=[load(root/f"opening-{name}.private.json",65536) for name in
                ("draw-binding","marker-window","sampler-state","sampled-views","target-state","row-orientation")]
        work=root/"opening-blocks-private"
        material=load(work/"material.private.json",4096)
        row,rows=footprint(material["view"])
        raw=bounded(work/"material.private.blocks",row*rows)
        result=build_receipt(*fields,material,raw,load(a.index,REPORT_MAX))
        with (root/"opening-view-receipt.private.json").open("x",encoding="utf-8") as f:
            json.dump(result,f)
    except (OSError, ValueError, TypeError, KeyError, IndexError, InvalidOperation):
        print("Original Windows opening view receipt: phase=unverified azahar=false")
        return 1
    print("Original Windows opening view receipt: phase=stock_verified "
          f"pairs={len(result['rows'])} restricted={sum(r['restricted_candidate'] for r in result['rows'])} "
          "native_source_rows=false native_material_identity=false azahar=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
