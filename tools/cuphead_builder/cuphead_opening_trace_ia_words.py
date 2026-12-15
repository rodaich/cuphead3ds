"""Route recovered exact Windows opening IA bytes to original vertex register words."""
from argparse import ArgumentParser
import json
from pathlib import Path
import struct

from .cuphead_opening_trace import REPORT_MAX, need

FLOAT_FORMATS={
    "DXGI_FORMAT_R32_FLOAT":1,"DXGI_FORMAT_R32G32_FLOAT":2,
    "DXGI_FORMAT_R32G32B32_FLOAT":3,"DXGI_FORMAT_R32G32B32A32_FLOAT":4,
}


def load(path,limit):
    with path.open("rb") as f:
        raw=f.read(limit+1)
    need(0<len(raw)<=limit)
    return json.loads(raw)


def decode_ia(ia,geometry,signature):
    """Keep original DWORDs; fail closed for packed/converted or system inputs."""
    source=geometry["source_vertex_indices"]
    indices=geometry["draw_indices"]
    need(3<=len(source)<=6 and all(type(i) is int and i>=0 for i in source) and
         source==sorted(set(source)) and len(indices)==ia["count"] and
         all(type(i) is int and 0<=i<len(source) for i in indices) and set(indices)==set(range(len(source))))
    if ia["topology"]=="triangle_strip":
        need(len(indices)==4)
        a,b,c,d=indices
        indices=[a,b,c,c,b,d] # Substitute strip winding; no winding reversal.
    else:
        need(ia["topology"]=="triangle_list" and len(indices)==6)
    need(all(len(set(indices[i:i+3]))==3 for i in (0,3)))
    sizes={row[0]:row[3] for row in ia["vertex_streams"]}
    stream={}
    for item in geometry["streams"]:
        slot=item["slot"]
        need(slot in sizes and slot not in stream and len(item["rows"])==len(source))
        raw=[bytes.fromhex(row) for row in item["rows"]]
        need(0<sizes[slot]<=2048 and all(len(x)==sizes[slot] for x in raw))
        stream[slot]=raw
    need(set(stream)==set(sizes))
    fields,end={},{}
    for name,index,fmt,slot,offset in ia["layout_elements"]:
        n=FLOAT_FORMATS.get(fmt)
        need(n is not None and slot in sizes)
        at=end.get(slot,0) if offset==0xffffffff else offset
        need(type(at) is int and 0<=at and at%4==0 and at+4*n<=sizes[slot])
        end[slot]=at+4*n
        key=(name.upper(),index)
        need(key not in fields)
        fields[key]=(slot,at,n)
    routes={}
    for entry in signature:
        used=entry["used"]
        if not used:
            continue
        key=entry["name"],entry["index"]
        mask=entry["mask"]
        need(key in fields and entry["system"]==0 and entry["kind"]==3 and
             mask in (1,3,7,15) and used&~mask==0 and 0<=entry["register"]<32)
        slot,at,n=fields[key]
        for lane in range(4):
            if used&(1<<lane):
                identity=entry["register"],lane
                need(identity not in routes)
                routes[identity]=(slot,at+lane*4) if lane<n else (None,0x3f800000 if lane==3 else 0)
    need(bool(routes))
    ordered=sorted(routes)
    rows=[]
    for i in range(len(source)):
        rows.append([value if slot is None else struct.unpack_from("<I",stream[slot][i],value)[0]
                     for slot,value in (routes[key] for key in ordered)])
    return {"lanes":ordered,"vertex_words":rows,"triangle_indices":indices}


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("private_dxbc_index",type=Path)
    a=p.parse_args()
    phase="receipts"
    try:
        root=a.root.resolve(strict=True)
        binding=load(root/"opening-draw-binding.private.json",4096)
        buffers=load(root/"opening-input-buffers-private"/"geometry.private.json",REPORT_MAX)
        index=load(a.private_dxbc_index,REPORT_MAX)
        phase="identity"
        shader_pass=binding["shader_pass"]
        need(buffers["draw_call"]==binding["draw_call"] and type(shader_pass) is int and 0<=shader_pass<3 and
             index["schema"]=="cuphead-opening-dxbc-v3")
        stage=index["passes"][shader_pass]["progVertex"]
        reg=index["registers"][shader_pass]["progVertex"]
        need(len(stage)==len(reg)==1 and stage[0]["shader_sha256"]==reg[0]["sha256"])
        phase="vertex_layout"
        packet=decode_ia(buffers["input_assembly"],buffers["geometry"],stage[0]["signatures"]["inputs"])
        phase="private_packet"
        with (root/"opening-ia-words.private.json").open("x",encoding="utf-8") as f:
            json.dump({"draw_call":binding["draw_call"],"shader_pass":shader_pass,"input":packet},f)
    except (OSError,ValueError,TypeError,IndexError,KeyError):
        print(f"Original Windows DXGI opening vertex words: phase={phase}_unverified vertex_words=false azahar=false")
        return 1
    print("Original Windows DXGI opening vertex words: phase=verified vertex_words=true "
          f"vertex_rows={len(packet['vertex_words'])} lanes={len(packet['lanes'])} azahar=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
