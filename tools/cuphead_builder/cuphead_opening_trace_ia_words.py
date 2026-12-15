"""Route recovered exact Windows opening IA bytes to original vertex register words."""
from argparse import ArgumentParser
import json
from pathlib import Path
import struct

from .cuphead_opening_trace import REPORT_MAX, need

FLOAT_FORMATS={
    "DXGI_FORMAT_R32_FLOAT":(1,4,"float"),"DXGI_FORMAT_R32G32_FLOAT":(2,4,"float"),
    "DXGI_FORMAT_R32G32B32_FLOAT":(3,4,"float"),"DXGI_FORMAT_R32G32B32A32_FLOAT":(4,4,"float"),
    "DXGI_FORMAT_R16_FLOAT":(1,2,"half"),"DXGI_FORMAT_R16G16_FLOAT":(2,2,"half"),
    "DXGI_FORMAT_R16G16B16A16_FLOAT":(4,2,"half"),
    "DXGI_FORMAT_R8G8B8A8_UNORM":(4,1,"unorm"),"DXGI_FORMAT_R16G16_UNORM":(2,2,"unorm"),
    "DXGI_FORMAT_R16G16B16A16_UNORM":(4,2,"unorm"),
    "DXGI_FORMAT_R8G8B8A8_SNORM":(4,1,"snorm"),"DXGI_FORMAT_R16G16_SNORM":(2,2,"snorm"),
    "DXGI_FORMAT_R16G16B16A16_SNORM":(4,2,"snorm"),
}


def fetch_word(raw,at,width,kind):
    if kind=="float":
        return struct.unpack_from("<I",raw,at)[0]
    if kind=="half":
        bits=struct.unpack_from("<H",raw,at)[0]
        need(bits&0x7c00!=0x7c00) # avoid silently choosing a NaN/Inf policy
        value=struct.unpack_from("<e",raw,at)[0]
    else:
        signed=kind=="snorm"
        integer=int.from_bytes(raw[at:at+width],"little",signed=signed)
        high=(1<<(width*8-int(signed)))-1
        value=max(-1.0,integer/high) if signed else integer/high
    return struct.unpack("<I",struct.pack("<f",value))[0]


def load(path,limit):
    with path.open("rb") as f:
        raw=f.read(limit+1)
    need(0<len(raw)<=limit)
    return json.loads(raw)


def decode_ia(ia,geometry,signature,*,label=lambda value:None):
    """Preserve original DWORDs or apply audited ordinary float-format conversion."""
    label("indices")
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
    label("streams")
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
        label("element_format")
        desc=FLOAT_FORMATS.get(fmt)
        need(desc is not None and slot in sizes)
        n,width,kind=desc
        label("element_extent")
        at=end.get(slot,0) if offset==0xffffffff else offset
        # Only accept APPEND when the preceding extent already meets alignment.
        need(type(at) is int and 0<=at and at%width==0 and at+width*n<=sizes[slot])
        end[slot]=at+width*n
        key=(name.upper(),index)
        need(key not in fields)
        fields[key]=(slot,at,n,width,kind)
    routes={}
    for entry in signature:
        used=entry["used"]
        if not used:
            continue
        key=entry["name"],entry["index"]
        mask=entry["mask"]
        label("semantic")
        need(key in fields)
        label("signature")
        need(entry["system"]==0 and entry["kind"]==3 and
             mask in (1,3,7,15) and used&~mask==0 and 0<=entry["register"]<32)
        slot,at,n,width,kind=fields[key]
        for lane in range(4):
            if used&(1<<lane):
                identity=entry["register"],lane
                need(identity not in routes)
                routes[identity]=(slot,at+lane*width,width,kind) if lane<n else (None,0x3f800000 if lane==3 else 0,0,None)
    need(bool(routes))
    ordered=sorted(routes)
    label("component_conversion")
    rows=[]
    for i in range(len(source)):
        rows.append([value if slot is None else fetch_word(stream[slot][i],value,width,kind)
                     for slot,value,width,kind in (routes[key] for key in ordered)])
    return {"lanes":ordered,"vertex_words":rows,"triangle_indices":indices}


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("private_dxbc_index",type=Path)
    a=p.parse_args()
    phase="receipts"
    def update(label):
        nonlocal phase
        phase=label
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
        packet=decode_ia(buffers["input_assembly"],buffers["geometry"],stage[0]["signatures"]["inputs"],label=update)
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
