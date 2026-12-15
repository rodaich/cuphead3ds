"""Recover only the buffer bytes required by the authenticated opening draw."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
import stat
import subprocess

from .cuphead_opening_trace import CALL, PTR, REPORT_MAX, SUCCESS, THIS, dump, need, trace_inputs

METHODS=("CreateBuffer","Map","Unmap","UpdateSubresource","UpdateSubresource1",
         "CopyResource","CopySubresourceRegion","CopySubresourceRegion1","DiscardResource",
         "DiscardView","DiscardView1","ExecuteCommandList","Release")
MEMCPY=re.compile(rb"^\s*([0-9]{1,10}) memcpy\(dest = ("+PTR+rb"), src = blob\(([0-9]+)\), n = ([0-9]+)\) // fake\s*$")
BYTE_WIDTH=re.compile(rb", pDesc = &?\{ByteWidth = ([0-9]+),")
MAPPED=re.compile(rb", pResource = ("+PTR+rb"), Subresource = 0, MapType = (D3D11_MAP_[A-Z_]+), "
                  rb"MapFlags = .*?, pMappedResource = &?\{pData = ("+PTR+rb"),")
WHOLE_UPDATE=re.compile(rb", DstSubresource = 0, pDstBox = NULL, pSrcData = blob\(([0-9]+)\),")
MAX_ONE=16<<20
MAX_WRITES=128


def plan_writes(data,target,births):
    need(0<len(data)<=REPORT_MAX and 1<=len(births)<=33)
    # Held bytes are represented by ordered writes until only these calls are extracted.
    live,mapped={},{}
    view_capable=set()
    last=-1
    for line in data.splitlines():
        if not line.strip():
            continue
        mem=MEMCPY.fullmatch(line)
        row=CALL.fullmatch(line)
        need(mem is not None or row is not None)
        call=int((mem or row)[1])
        need(call>last)
        last=call
        if call>=target:
            break
        if mem:
            ptr=int(mem[2],16)
            n=int(mem[3])
            need(n==int(mem[4]))
            hits=[(obj,base) for obj,(_,base) in mapped.items() if base<=ptr<base+live[obj][0]]
            need(len(hits)<=1)
            if hits:
                obj,base=hits[0]
                need(0<n<=live[obj][0]-(ptr-base))
                live[obj][1].append((call,ptr-base,n))
                need(len(live[obj][1])<=MAX_WRITES)
            continue
        _,owner,method,args,ret=row.groups()
        if method==b"CreateBuffer" and owner.startswith(b"ID3D11Device") and ret in SUCCESS:
            out=re.search(rb", ppBuffer = &("+PTR+rb")$",args)
            if out:
                obj=int(out[1],16)
                if obj in births:
                    live.pop(obj,None)
                    mapped.pop(obj,None)
                    view_capable.discard(obj)
                    if call==births[obj]:
                        size=BYTE_WIDTH.search(args)
                        need(size is not None and 0<int(size[1])<=MAX_ONE)
                        n=int(size[1])
                        initial=re.search(rb", pInitialData = &?\{pSysMem = blob\(([0-9]+)\),",args)
                        live[obj]=(n,[(call,0,n)] if initial and int(initial[1])==n else [])
                        flags=re.search(rb", BindFlags = ([A-Z0-9_| ]+),",args)
                        if not flags or set(flags[1].split(b" | ")) & {
                            b"D3D11_BIND_SHADER_RESOURCE",b"D3D11_BIND_UNORDERED_ACCESS",
                            b"D3D11_BIND_RENDER_TARGET",b"D3D11_BIND_DEPTH_STENCIL"
                        }:
                            view_capable.add(obj)
            continue
        if method==b"Release" and ret in (b"0",b"0x0"):
            p=THIS.search(args)
            if p:
                obj=int(p[1],16)
                live.pop(obj,None)
                mapped.pop(obj,None)
                view_capable.discard(obj)
            continue
        if not owner.startswith(b"ID3D11DeviceContext"):
            continue
        if method in (b"ExecuteCommandList",b"DiscardView",b"DiscardView1"):
            # An indirect operation may change bytes not present in this trace slice.
            need(not mapped)
            for obj,(_,writes) in live.items():
                if method==b"ExecuteCommandList" or obj in view_capable:
                    writes.clear()
            continue
        res=re.search(rb", p(?:DstResource|Resource) = ("+PTR+rb")(?:,|$)",args)
        if not res or (obj:=int(res[1],16)) not in live:
            continue
        length,writes=live[obj]
        context=THIS.search(args)
        need(context is not None)
        ctx=int(context[1],16)
        if method==b"Map" and ret in SUCCESS:
            need(obj not in mapped)
            match=MAPPED.search(args)
            if not match or match[2] not in (b"D3D11_MAP_WRITE_DISCARD",b"D3D11_MAP_WRITE_NO_OVERWRITE",
                                            b"D3D11_MAP_WRITE",b"D3D11_MAP_READ_WRITE"):
                writes.clear()
                continue
            base=int(match[3],16)
            need(base>0 and all(base+length<=other or other+live[key][0]<=base
                                for key,(_,other) in mapped.items()))
            if match[2]==b"D3D11_MAP_WRITE_DISCARD":
                writes.clear()
            mapped[obj]=(ctx,base)
        elif method==b"Unmap":
            if obj in mapped:
                need(mapped[obj][0]==ctx)
                mapped.pop(obj)
        elif method in (b"UpdateSubresource",b"UpdateSubresource1"):
            need(obj not in mapped)
            update=WHOLE_UPDATE.search(args)
            # An unsupported partial update is a barrier, not zero-filled bytes.
            writes.clear()
            if update and int(update[1])==length:
                writes.append((call,0,length))
        elif method in (b"CopyResource",b"CopySubresourceRegion",b"CopySubresourceRegion1",b"DiscardResource"):
            need(obj not in mapped)
            writes.clear()
        need(len(writes)<=MAX_WRITES)
    need(not mapped and set(live)==set(births))
    return live


def byte_reader(plan,read_blob):
    cached={}
    def segment(obj,start,n):
        length,writes=plan[obj]
        need(0<=start<length and 0<n<=length-start and n<=2048)
        data=bytearray(n)
        covered=bytearray(n)
        for call,offset,size in reversed(writes):
            lo,hi=max(start,offset),min(start+n,offset+size)
            if lo>=hi or all(covered[lo-start:hi-start]):
                continue
            if call not in cached:
                cached[call]=read_blob(call,size)
            raw=cached[call]
            need(len(raw)==size)
            for pos in range(lo,hi):
                if not covered[pos-start]:
                    covered[pos-start]=1
                    data[pos-start]=raw[pos-offset]
        need(all(covered))
        return bytes(data)
    return segment


def recover_draw(ia,plan,read_blob):
    segment=byte_reader(plan,read_blob)
    start,count,base=ia["start"],ia["count"],ia["base_vertex"]
    need(type(start) is int and 0<=start<=0xffffffff and type(base) is int and
         count==(6 if ia["topology"]=="triangle_list" else 4) and
         ia["topology"] in ("triangle_list","triangle_strip"))
    index=ia["index"]
    if index:
        ptr,_,width,offset=index
        need(width in (2,4) and offset%width==0)
        raw=segment(ptr,offset+start*width,count*width)
        indices=[int.from_bytes(raw[i:i+width],"little")+base for i in range(0,len(raw),width)]
    else:
        need(base==0)
        indices=list(range(start,start+count))
    need(all(0<=i<=0xffffffff for i in indices))
    unique=sorted(set(indices))
    need(3<=len(unique)<=6)
    streams=[]
    for slot,ptr,_,stride,offset,length in ia["vertex_streams"]:
        need(0<=slot<32 and 0<stride<=2048 and plan[ptr][0]==length)
        streams.append({"slot":slot,"rows":[segment(ptr,offset+i*stride,stride).hex() for i in unique]})
    need(bool(streams))
    return {"source_vertex_indices":unique,"draw_indices":[unique.index(i) for i in indices],
            "streams":streams}


def load_blobs(trace,exe,work,plan):
    writes={num:n for _,rows in plan.values() for num,_,n in rows}
    if not writes or any(not rows for _,rows in plan.values()):
        return None
    need(len(writes)<=MAX_WRITES and sum(writes.values())<=64<<20)
    dump(trace,exe,work/"payloads.private.txt",METHODS,blobs=True,memcpy=True,calls=sorted(writes))
    def blob(num,n):
        need(writes.get(num)==n)
        path=work/f"blob_call{num}.bin"
        info=path.stat(follow_symlinks=False)
        need(stat.S_ISREG(info.st_mode) and info.st_size==n and not (work/f"blob_call{num}_1.bin").exists())
        return path.read_bytes()
    return blob


def run(root):
    root=root.resolve(strict=True)
    trace,exe=trace_inputs(root)
    with (root/"opening-ia-binding.private.json").open("rb") as f:
        raw=f.read(32769)
    need(0<len(raw)<=32768)
    receipt=json.loads(raw)
    call,ia=receipt["draw_call"],receipt["input_assembly"]
    need(type(call) is int and call>0)
    births={stream[1]:stream[2] for stream in ia["vertex_streams"]}
    if ia["index"]:
        ptr,born,*_=ia["index"]
        need(ptr not in births or births[ptr]==born)
        births[ptr]=born
    work=root/"opening-input-buffers-private"
    work.mkdir()
    report=work/"writes.private.txt"
    dump(trace,exe,report,METHODS,memcpy=True)
    with report.open("rb") as f:
        plan=plan_writes(f.read(REPORT_MAX+1),call,births)
    blob=load_blobs(trace,exe,work,plan)
    if blob is None:
        print("Original Windows DXGI opening buffers: phase=write_history buffers_recovered=false azahar=false")
        return
    geometry=recover_draw(ia,plan,blob)
    (work/"geometry.private.json").write_text(json.dumps(
        {"draw_call":call,"input_assembly":ia,"geometry":geometry}),encoding="utf-8")
    print("Original Windows DXGI opening buffers: phase=verified buffers_recovered=true "
          f"vertex_rows={len(geometry['source_vertex_indices'])} azahar=false")


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    try:
        run(parser.parse_args().root)
    except (OSError,ValueError,TypeError,IndexError,KeyError,subprocess.SubprocessError):
        print("Original Windows DXGI opening buffers: phase=unverified buffers_recovered=false azahar=false")
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
