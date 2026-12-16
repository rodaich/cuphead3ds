"""Join the original same-draw material block digest to staged native mips."""
from argparse import ArgumentParser
import json
from pathlib import Path

from .cuphead_opening_trace import need
from .cuphead_opening_trace_ia_words import load
from .cuphead_opening_trace_view_receipt import SHA
from .cuphead_start_fx_order import MAX_ROWS
from .cuphead_start_fx_sd import MIP_INDEX_NAME

INDEX_LIMIT=8<<20


def match_material(receipt,index):
    need(receipt["schema"]=="cuphead-opening-stock-views-v1" and
         index["schema"]=="cuphead-opening-bc3-mips-v1" and
         SHA.fullmatch(index["bundle_sha256"]) is not None)
    p,draw=receipt["shader_pass"],receipt["draw_call"]
    need(type(p) is int and 0<=p<3 and type(draw) is int and draw>0 and
         SHA.fullmatch(receipt["shader_sha256"]) is not None and
         1<=len(receipt["rows"])<=32 and 1<=len(index["rows"])<=MAX_ROWS)
    selected=[r for r in receipt["rows"] if r["role"]=="material"]
    need(bool(selected))
    first=selected[0]
    keys=("texture_slot","resource","view","selected_mip_sha256")
    need(all(all(r[k]==first[k] for k in keys) for r in selected))
    view=first["view"]
    mip,w,h=(view[k] for k in ("mip","width","height"))
    digest=first["selected_mip_sha256"]
    need(view["format"]=="DXGI_FORMAT_BC3_UNORM" and view["levels"]==view["samples"]==1 and
         view["quality"]==0 and type(mip) is int and 0<=mip<15 and
         type(w) is int and type(h) is int and 1<=w<=4096 and 1<=h<=4096 and SHA.fullmatch(digest) is not None)
    matches=[]
    end=0
    for i,row in enumerate(index["rows"]):
        a,b=row["width"],row["height"]
        need(row["row"]==i and type(a) is int and type(b) is int and
             1<=a<=4096 and 1<=b<=4096 and row["offset"]==end and
             1<=len(row["mips"])<=max(a,b).bit_length() and SHA.fullmatch(row["sha256"]) is not None)
        size=0
        for level,entry in enumerate(row["mips"]):
            mw,mh=max(1,a>>level),max(1,b>>level)
            size+=16*((mw+3)//4)*((mh+3)//4)
            need(SHA.fullmatch(entry) is not None)
            if (level,mw,mh,entry)==(mip,w,h,digest):
                matches.append((i,row["sha256"]))
        need(row["bytes"]==size)
        end+=size
    need(end==index["bytes"])
    if len(matches)!=1:
        return ("missing" if not matches else "ambiguous"),None
    row,row_hash=matches[0]
    return "unique",dict(schema="cuphead-opening-stock-to-bc3-v1",shader_pass=p,draw_call=draw,
        shader_sha256=receipt["shader_sha256"],resource=first["resource"],texture_slot=first["texture_slot"],
        bundle_sha256=index["bundle_sha256"],row=row,row_sha256=row_hash,
        mip=mip,width=w,height=h,mip_sha256=digest,live_material_wrapper_verified=False)


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("package",type=Path)
    a=parser.parse_args()
    try:
        root=a.root.resolve(strict=True)
        name=root/"opening-view-receipt.private.json"
        result,matched=match_material(load(name,65536),load(a.package/MIP_INDEX_NAME,INDEX_LIMIT))
        if matched:
            with (root/"opening-material-archive-match.private.json").open("x",encoding="utf-8") as f:
                json.dump(matched,f)
    except (OSError,ValueError,TypeError,KeyError,IndexError):
        result="unverified"
    print(f"Original Windows opening archived material: phase={result} live_wrapper=false azahar=false")
    return 0 if result=="unique" else 1


if __name__=="__main__":
    raise SystemExit(main())
