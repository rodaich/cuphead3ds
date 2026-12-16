"""Join the original same-draw material block digest to staged native mips."""
from argparse import ArgumentParser
import json
import re
from pathlib import Path

from .cuphead_opening_trace import need
from .cuphead_opening_trace_ia_words import load
from .cuphead_opening_trace_view_receipt import SHA
from .cuphead_start_fx_order import MAX_ROWS
from .cuphead_start_fx_sd import MIP_INDEX_NAME

INDEX_LIMIT=8<<20
MAX_RULES=512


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


def rule_rows(receipt,match):
    """Build one proof per exact stock shader, view and sampled archive row."""
    need(match["schema"]=="cuphead-opening-stock-to-bc3-v1" and
         match["live_material_wrapper_verified"] is False and
         all(receipt[k]==match[k] for k in ("shader_pass","draw_call","shader_sha256")))
    p,slot=match["shader_pass"],match["texture_slot"]
    resource=match["resource"]
    need(type(p) is int and 0<=p<3 and type(slot) is int and 0<=slot<128 and
         re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]{0,127}",resource) is not None)
    need(all(type(match[k]) is int and lo<=match[k]<=hi for k,lo,hi in
             (("row",0,MAX_ROWS-1),("mip",0,14),("width",1,4096),("height",1,4096))))
    need(SHA.fullmatch(match["bundle_sha256"]) is not None)

    def digest(k):
        val=match[k]
        need(SHA.fullmatch(val) is not None)
        return "{"+",".join(f"0x{b:02x}" for b in bytes.fromhex(val))+"}"

    shader,row,mip=map(digest,("shader_sha256","row_sha256","mip_sha256"))
    rows=[]
    samplers=set()
    for r in receipt["rows"]:
        if r["role"]!="material":
            continue
        sid=r["sampler_slot"]
        view=r["view"]
        need(r["texture_slot"]==slot and r["resource"]==resource and
             type(sid) is int and 0<=sid<16 and sid not in samplers and
             r["restricted_candidate"] is True and view["format"]=="DXGI_FORMAT_BC3_UNORM" and
             view["levels"]==view["samples"]==1 and view["quality"]==0 and
             all(view[k]==match[k] for k in ("mip","width","height")) and
             r["selected_mip_sha256"]==match["mip_sha256"])
        samplers.add(sid)
        key=(p,slot,sid,resource,match["shader_sha256"],match["row"],match["mip"])
        rows.append((key,f'    {{.pass={p}u,.texture_slot={slot}u,.sampler_slot={sid}u,.resource="{resource}",'
                    f'.shader_sha256={shader},.mip={{.bundle_sha256="{match["bundle_sha256"]}",'
                    f'.row={match["row"]}u,.mip={match["mip"]}u,.width={match["width"]}u,.height={match["height"]}u,'
                    f'.row_digest={row},.mip_digest={mip}}}}},'))
    need(bool(rows))
    return rows


def emit_private_rule_set(observations):
    """Merge only independently matched private draws for one archive."""
    need(1<=len(observations)<=MAX_RULES)
    archive=observations[0][1]["bundle_sha256"]
    rules={}
    for receipt,match in observations:
        need(match["bundle_sha256"]==archive)
        for key,rule in rule_rows(receipt,match):
            need(rules.setdefault(key,rule)==rule)
            need(len(rules)<=MAX_RULES)
    rows=[rules[key] for key in sorted(rules)]
    return ('#include "cuphead_opening_fx_views.h"\n'
            'static const CupOpeningFxMipRule rows[] = {\n'+'\n'.join(rows)+'\n};\n'
            'const CupOpeningFxMipRules cup_original_opening_material_mips='
            '{rows,sizeof rows/sizeof rows[0]};\n'
            'int cup_original_opening_attach_material_mips(CupOpeningFxViews *views,CupOpeningSubmitCpu *cpu) {\n'
            '    if (!views || views->rules || views->require_catalog) return 0;\n'
            '    views->rules=&cup_original_opening_material_mips;\n'
            '    views->require_catalog=1;\n'
            '    if (cup_opening_fx_views_attach(views,cpu)) return 1;\n'
            '    views->rules=0; views->require_catalog=0;\n'
            '    return 0;\n}\n')


def emit_private_rules(receipt,match):
    return emit_private_rule_set([(receipt,match)])


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("package",type=Path)
    parser.add_argument("--additional-root",type=Path,action="append",default=[],
                        help="Additional independent private stock trace trial using the same package")
    a=parser.parse_args()
    emitted=False
    result="unverified"
    observations=[]
    try:
        root=a.root.resolve(strict=True)
        need(len(a.additional_root)<MAX_RULES)
        roots=[root,*[x.resolve(strict=True) for x in a.additional_root]]
        need(len(set(roots))==len(roots))
        index=load(a.package/MIP_INDEX_NAME,INDEX_LIMIT)
        for trial in roots:
            receipt=load(trial/"opening-view-receipt.private.json",65536)
            result,matched=match_material(receipt,index)
            if matched is None:
                break
            observations.append((receipt,matched))
        if len(observations)==len(roots):
            source=emit_private_rule_set(observations)
            with (root/"opening-material-archive-match.private.json").open("x",encoding="utf-8") as f:
                json.dump(observations[0][1],f)
            with (root/"opening-material-mips.private.c").open("x",encoding="ascii") as f:
                f.write(source)
            emitted=True
    except (OSError,ValueError,TypeError,KeyError,IndexError):
        result="unverified"
    print(f"Original Windows opening archived material: phase={result} native_rules={str(emitted).lower()} live_wrapper=false azahar=false")
    return 0 if emitted else 1


if __name__=="__main__":
    raise SystemExit(main())
