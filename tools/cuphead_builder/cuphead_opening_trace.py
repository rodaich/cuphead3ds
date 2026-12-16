"""Stage the pinned upstream graphics tracer and check a private D3D11 capture."""
import argparse
import json
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import time
import urllib.request

RELEASE="14.0"
ARCHES={
    0x14c:("win32",33210564,"3f2548621ea25a714198ac367f429f6c6f095f04fbeb2a610e534131ed8febbe"),
    0x8664:("win64",34802182,"32c702683770ba00b06a12a95fe1afdd7d7353cf519adf2073e6433f78147dc3"),
}
TRACE_MAX=2<<30
REPORT_MAX=16<<20
METHODS=("CreateVertexShader","CreatePixelShader","VSSetShader","PSSetShader",
         "IASetVertexBuffers","IASetIndexBuffer","IASetInputLayout","IASetPrimitiveTopology",
         "VSSetConstantBuffers","PSSetConstantBuffers","DrawIndexed","Draw")


def need(ok):
    if not ok:
        raise ValueError("opening_trace_unverified")


def machine(path):
    need(path.is_file() and not path.is_symlink())
    with path.open("rb") as f:
        h=f.read(64)
        need(len(h)==64 and h[:2]==b"MZ")
        off=struct.unpack_from("<I",h,60)[0]
        need(64<=off<=1<<20)
        f.seek(off)
        pe=f.read(6)
        need(len(pe)==6 and pe[:4]==b"PE\0\0")
        found=struct.unpack_from("<H",pe,4)[0]
        need(found in ARCHES)
        return found


def install(root):
    root=root.resolve(strict=True)
    exe=root/"player"/"Cuphead.exe"
    target=machine(exe)
    arch,expected,digest=ARCHES[target]
    tool=root/"trace-tool"
    tool.mkdir()
    archive=tool/"upstream.7z"
    url=f"https://github.com/apitrace/apitrace/releases/download/{RELEASE}/apitrace-{RELEASE}-{arch}.7z"
    checksum=sha256()
    count=0
    request=urllib.request.Request(url,headers={"User-Agent":"Cuphead3DS-graphics-observer/1.0"})
    deadline=time.monotonic()+90
    with urllib.request.urlopen(request,timeout=30) as response,archive.open("xb") as f:
        while block:=response.read(1<<20):
            count+=len(block)
            need(count<=expected and time.monotonic()<=deadline)
            checksum.update(block)
            f.write(block)
    need(count==expected and checksum.hexdigest()==digest)
    seven=shutil.which("7z") or shutil.which("7z.exe")
    if seven is None and os.name=="nt":
        candidate=Path(os.environ.get("ProgramFiles","C:/Program Files"))/"7-Zip"/"7z.exe"
        if candidate.is_file():
            seven=str(candidate)
    need(seven is not None)
    subprocess.run([seven,"x","-y",f"-o{tool}",str(archive)],stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL,check=True,timeout=90)
    archive.unlink()
    candidates=[p for p in tool.rglob("apitrace.exe") if p.is_file() and not p.is_symlink()]
    need(len(candidates)==1 and machine(candidates[0])==target and
         candidates[0].resolve(strict=True).is_relative_to(tool))
    (tool/"path.txt").write_text(str(candidates[0]),encoding="utf-8")


def evidence_lines(data):
    need(0<len(data)<=REPORT_MAX)
    names=rb"|".join(word.encode("ascii") for word in METHODS)
    target=re.compile(rb"^\s*[0-9]+\s+ID3D11[A-Za-z0-9]*::("+names+rb")\(")
    out=set()
    for line in data.splitlines():
        match=target.match(line)
        if match:
            out.add(match.group(1).decode("ascii"))
    return title_flags(out)


def title_flags(names):
    return (
        {"CreateVertexShader","CreatePixelShader","VSSetShader","PSSetShader"}<=names,
        {"IASetVertexBuffers","IASetInputLayout","IASetPrimitiveTopology"}<=names,
        bool({"Draw","DrawIndexed"}&names),
    )


def trace_inputs(root):
    root=root.resolve(strict=True)
    path=root/"opening.private.trace"
    status=path.stat(follow_symlinks=False)
    need(stat.S_ISREG(status.st_mode) and 0<status.st_size<=TRACE_MAX)
    path_ref=root/"trace-tool"/"path.txt"
    exe=Path(path_ref.read_text(encoding="utf-8")).resolve(strict=True)
    need(exe.is_relative_to(root/"trace-tool") and exe.name=="apitrace.exe")
    return path,exe


def dump(path,exe,report,methods,*,blobs=False,memcpy=False,calls=None):
    expression="::("+"|".join(methods)+")$"
    if memcpy:
        expression+="|^memcpy$"
    command=[str(exe),"dump","--color=never","--grep="+expression]
    if calls is not None:
        need(0<len(calls)<=128 and all(type(x) is int and 0<=x<=0xffffffff for x in calls))
        command.append("--calls="+",".join(map(str,calls)))
    if blobs:
        command.append("--blobs")
    command.append(str(path))
    with report.open("xb") as out, subprocess.Popen(
        command,
        cwd=report.parent,stdout=out,stderr=subprocess.DEVNULL,
    ) as proc:
        limit=time.monotonic()+55
        while proc.poll() is None:
            if time.monotonic()>limit or report.stat().st_size>REPORT_MAX or (blobs and not pair_budget(report.parent)):
                proc.kill()
                proc.wait()
                raise ValueError("opening_trace_unverified")
            time.sleep(0.15)
        need(proc.returncode==0)
    need(not blobs or pair_budget(report.parent))


def pair_budget(root):
    total=count=0
    for path in root.glob('blob_call*.bin'):
        count+=1
        total+=path.stat(follow_symlinks=False).st_size
        if count>30000 or total>PAIR_BYTES_MAX:
            return False
    return True


def verify(root):
    root=root.resolve(strict=True)
    path,exe=trace_inputs(root)
    report=root/"opening-trace-dump.private.txt"
    dump(path,exe,report,METHODS)
    with report.open("rb") as f:
        shaders,ia,draw=evidence_lines(f.read(REPORT_MAX+1))
    need(shaders and ia and draw)
    # These are global trace capabilities, not proof of the opening shader pair.
    print("Original Windows DXGI capture: shaders=true input_assembly=true draws=true opening_bound=false azahar=false")


CREATE_METHODS={"CreateVertexShader":"Vertex","CreatePixelShader":"Pixel"}
STATE_METHODS=("VSSetShader","PSSetShader","ClearState","ExecuteCommandList",
               "SwapDeviceContextState","FinishCommandList","CreateDeferredContext",
               "CreateDeferredContext1","CreateDeferredContext2","CreateDeferredContext3",
               "Release","Draw","DrawIndexed")
PAIR_BYTES_MAX=128<<20
PAIR_BLOB_MAX=1<<20
PTR=rb"0x[0-9a-fA-F]{1,16}"
CALL=re.compile(rb"^\s*([0-9]{1,10}) ([A-Za-z0-9_]+)::([A-Za-z0-9_]+)\((.*)\)[ \t]*(?: = (.*))?$")
THIS=re.compile(rb"(?:^|, )this = ("+PTR+rb")(?:, |$)")
SUCCESS=(b"S_OK",b"0",b"0x00000000",b"0x0")


def pair_index(path):
    with path.open("rb") as f:
        raw=f.read(REPORT_MAX+1)
    need(0<len(raw)<=REPORT_MAX)
    data=json.loads(raw)
    need(isinstance(data,dict) and data.get("schema")=="cuphead-opening-dxbc-v3")
    passes=data.get("passes")
    need(isinstance(passes,list) and len(passes)==3)
    result={}
    for i,entry in enumerate(passes):
        need(isinstance(entry,dict))
        pair=[]
        for stage in ("progVertex","progFragment"):
            variants=entry[stage]
            need(isinstance(variants,list) and len(variants)==1)
            # Create*Shader receives the entire DXBC container, not the SHDR/SHEX chunk.
            digest=variants[0]["sha256"]
            need(isinstance(digest,str) and re.fullmatch(r"[0-9a-f]{64}",digest))
            pair.append(digest)
        key=tuple(pair)
        need(key not in result)
        result[key]=i
    return result


def match_pairs(data,pairs,blob,*,coverage=None,selected=None):
    """Find known pairs, or recover exact live creation references for one draw.

    Selected observation does not assume a known material shader and defers
    loading bytecode until the marked draw's live bindings are known.
    """
    if selected is not None:
        need(pairs=={} and coverage is None)
        target,context=selected
        need(type(target) is int and target>0 and type(context) is int and context>0)
    need(0<len(data)<=REPORT_MAX)
    known={stage:{pair[i] for pair in pairs} for i,stage in enumerate(("Vertex","Pixel"))}
    objects={}
    bound={}
    deferred=set()
    pending=[]
    last=-1
    for line in data.splitlines():
        if not line.strip():
            continue
        m=CALL.fullmatch(line)
        need(m is not None)
        call,owner,method,args,ret=m.groups()
        call=int(call)
        need(call>last and not (ret and b" // " in ret))
        last=call
        if selected is not None and call>target:
            break
        method=method.decode("ascii")
        ptr=THIS.search(args)
        need(ptr is not None)
        obj=int(ptr.group(1),16)
        need(obj>0)
        if method in CREATE_METHODS and owner.startswith(b"ID3D11Device"):
            stage=CREATE_METHODS[method]
            output=re.search(rb", pp"+stage.encode()+rb"Shader = &("+PTR+rb")$",args)
            if output is None:
                need(ret not in SUCCESS or args.endswith(b"Shader = NULL") or args.endswith(b"Shader = &NULL"))
                continue
            if ret not in SUCCESS:
                continue
            addr=int(output.group(1),16)
            need(addr>0)
            # A new creation cannot inherit the evidence of a recycled address.
            objects.pop(addr,None)
            payload=re.search(rb', pShaderBytecode = blob\("(blob_call[0-9]+\.bin)"\), BytecodeLength = ([0-9]+), pClassLinkage = (NULL|0x[0-9a-fA-F]{1,16}),',args)
            if payload:
                name,size,linkage=payload.groups()
                need(name==f"blob_call{call}.bin".encode())
                size=int(size)
                if 0<size<=PAIR_BLOB_MAX:
                    if selected is not None:
                        if linkage==b"NULL":
                            objects[addr]=(stage,(name.decode("ascii"),size),call)
                        continue
                    raw=blob(name.decode("ascii"),size)
                    need(len(raw)==size)
                    digest=sha256(raw).hexdigest()
                    if coverage is not None and digest in known[stage]:
                        coverage.add((stage,"creation" if linkage==b"NULL" else "class_linkage",digest))
                    if linkage==b"NULL" and digest in known[stage]:
                        objects[addr]=(stage,digest,call)
        elif method=="Release":
            if ret in (b"0",b"0x0"):
                objects.pop(obj,None)
                bound.pop(obj,None)
                deferred.discard(obj)
        elif method.startswith("CreateDeferredContext") and owner.startswith(b"ID3D11Device"):
            if ret in SUCCESS:
                out=re.search(rb", pp[A-Za-z0-9_]+ = &("+PTR+rb")$",args)
                need(out is not None)
                deferred.add(int(out.group(1),16))
        elif owner.startswith(b"ID3D11DeviceContext"):
            if method in ("ClearState","ExecuteCommandList","SwapDeviceContextState","FinishCommandList"):
                bound.pop(obj,None)
                if method=="FinishCommandList":
                    deferred.add(obj)
            elif method in ("VSSetShader","PSSetShader"):
                stage="Vertex" if method=="VSSetShader" else "Pixel"
                idx=0 if stage=="Vertex" else 1
                state=bound.setdefault(obj,[None,None])
                state[idx]=None
                set_match=re.search(rb", p"+stage.encode()+rb"Shader = ("+PTR+rb"), ppClassInstances = (?:NULL|\{\}), NumClassInstances = 0$",args)
                if set_match:
                    addr=int(set_match.group(1),16)
                    identity=objects.get(addr)
                    if identity and identity[0]==stage:
                        state[idx]=(addr,identity)
                        if coverage is not None:
                            coverage.add((stage,"bind",identity[1]))
            elif method in ("Draw","DrawIndexed") and obj not in deferred:
                if selected is not None and (call,obj)!=selected:
                    continue
                vs,ps=bound.get(obj,(None,None))
                if vs and ps and all(objects.get(addr)==identity for addr,identity in (vs,ps)):
                    if selected is not None:
                        return vs[1],ps[1]
                    pair=(vs[1][1],ps[1][1])
                    if pair in pairs:
                        pending.append((call,pairs[pair]))
                        need(len(pending)<=100_000)
    return pending if selected is None else None


SURFACE_IDS=re.compile(rb"cuphead-opening-surface-ids-v1 ([0-9]{1,10}) ([012]) ([0-9a-f]{16}) ([0-9a-f]{16})\nend\n")
VIEWS={"CreateShaderResourceView":("ppSRView",0),
       "CreateShaderResourceView1":("ppSRView1",0),
       "CreateRenderTargetView":("ppRTView",1),
       "CreateRenderTargetView1":("ppRTView1",1)}


def read_surface_identity(before,after):
    a,b=(SURFACE_IDS.fullmatch(x.replace(b"\r\n",b"\n")) for x in (before,after))
    need(a is not None and b is not None and a.groups()==b.groups())
    frame,shader_pass,source,destination=a.groups()
    src,dst=int(source,16),int(destination,16)
    need(int(frame)<(1<<31) and src>0 and dst>0 and src!=dst)
    return int(shader_pass),src,dst


def surface_view_evidence(data,surfaces):
    """Check namespace overlap only; this is not same-draw view state."""
    need(0<len(data)<=REPORT_MAX)
    views=[set(),set()]
    seen=set()
    for line in data.splitlines():
        if not line.strip():
            continue
        match=CALL.fullmatch(line)
        need(match is not None)
        call,owner,method,args,ret=match.groups()
        call=int(call)
        need(call not in seen)
        seen.add(call)
        name=method.decode("ascii")
        if not owner.startswith(b"ID3D11Device") or ret not in SUCCESS or name not in VIEWS:
            continue
        output,role=VIEWS[name]
        resource=re.search(rb"(?:^|, )pResource = ("+PTR+rb"),",args)
        view=re.search(rb", "+output.encode()+rb" = &("+PTR+rb")$",args)
        if resource and view and int(resource[1],16)==surfaces[role]:
            addr=int(view[1],16)
            need(addr>0)
            views[role].add(addr)
    return tuple(bool(v) for v in views)


MARKER_WIDTHS=(61,67,71,73)
PLAIN_MARKER_WIDTHS=(83,89,97,101)
MARKER_CREATES=("CreateTexture2D","CreateTexture2D1")
MARKER_COPIES=("CopySubresourceRegion","CopySubresourceRegion1")
MARKER_DESC=re.compile(rb"pDesc = &?\{Width = ([0-9]+), Height = 17, MipLevels = 1, ArraySize = 1,")
MARKER_COPY=re.compile(rb"pDstResource = ("+PTR+rb"), DstSubresource = 0, DstX = ([1-4]), "
                       rb"DstY = (?:2|14), DstZ = 0, pSrcResource = ("+PTR+rb"), SrcSubresource = 0, "
                       rb"pSrcBox = &?\{left = ([0-9]+), top = ([0-9]+), front = 0, "
                       rb"right = ([0-9]+), bottom = ([0-9]+), back = 1\}(?:, CopyFlags = 0)?$")


def marker_window(data,*,coverage=None,plain=False):
    """Use official engine-copy operations to identify source/dest in trace space."""
    need(len(data)<=REPORT_MAX)
    widths=PLAIN_MARKER_WIDTHS if plain else MARKER_WIDTHS
    temps={}
    creates={}
    copies={}
    for line in data.splitlines():
        match=CALL.fullmatch(line)
        if not match:
            continue
        call,owner,method,args,ret=match.groups()
        number=int(call)
        name=method.decode("ascii")
        if owner.startswith(b"ID3D11Device") and name in MARKER_CREATES and ret in SUCCESS:
            desc=MARKER_DESC.search(args)
            out=re.search(rb", ppTexture2D1? = &("+PTR+rb")$",args)
            if out is None:
                continue
            address=int(out[1],16)
            need(address>0)
            temps.pop(address,None) # Every successful creation can recycle a pointer.
            if desc and int(desc[1]) in widths:
                role=widths.index(int(desc[1]))
                need(role not in creates)
                creates[role]=address
                temps[address]=(role,number)
        elif name=="Release" and ret in (b"0",b"0x0"):
            ptr=THIS.search(args)
            if ptr:
                temps.pop(int(ptr[1],16),None)
        elif owner.startswith(b"ID3D11DeviceContext") and name in MARKER_COPIES:
            row=MARKER_COPY.search(args)
            if not row:
                continue
            dest,x,source,left,top,right,bottom=row.groups()
            dst,src=int(dest,16),int(source,16)
            if dst not in temps:
                continue
            role,born=temps[dst]
            need(role not in copies and number>born and int(x)==role+1 and
                 int(right)==int(left)+1 and int(bottom)==int(top)+1 and src>0 and src!=dst)
            context=THIS.search(args)
            need(context is not None and int(context[1],16)>0)
            copies[role]=number,src,int(context[1],16)
    if coverage is not None:
        coverage.extend((len(creates),len(copies)))
    if set(copies)!=set(range(4)):
        return None
    (a,source,ctx),(b,destination,ctx_b),(c,source_end,ctx_c),(d,destination_end,ctx_d)=(
        copies[i] for i in range(4))
    need(a<b<c<d and source==source_end and destination==destination_end and
         source!=destination and ctx==ctx_b==ctx_c==ctx_d and
         len(set(creates.values()))==4 and not {source,destination}&set(creates.values()))
    return b,c,source,destination,ctx


def window_candidates(path,window,shader_pass):
    if not path.is_file():
        return ()
    with path.open("rb") as f:
        data=f.read(REPORT_MAX+1)
    need(0<len(data)<=REPORT_MAX)
    rows=json.loads(data)
    need(isinstance(rows,list) and len(rows)<=100_000)
    lo,hi=window[:2]
    result=[]
    for row in rows:
        need(isinstance(row,dict) and type(row.get("draw_call")) is int and
             type(row.get("shader_pass")) is int)
        call=row["draw_call"]
        if lo<call<hi and row["shader_pass"]==shader_pass:
            result.append(call)
    need(len(result)==len(set(result)))
    return result


VIEW_STATE=("PSSetShaderResources","OMSetRenderTargets","OMSetRenderTargetsAndUnorderedAccessViews",
            "CSSetUnorderedAccessViews","ClearState","SwapDeviceContextState","ExecuteCommandList",
            "FinishCommandList","Draw","DrawIndexed")
SRV_ARGS=re.compile(rb", StartSlot = ([0-9]+), NumViews = ([0-9]+), ppShaderResourceViews = (.+)$")
OUT_ARGS=re.compile(rb", NumViews = 1, ppRenderTargetViews = &("+PTR+rb"), pDepthStencilView = NULL$")


def source_slot(index,shader_pass):
    with index.open("rb") as f:
        data=f.read(REPORT_MAX+1)
    need(0<len(data)<=REPORT_MAX)
    manifest=json.loads(data)
    need(manifest["schema"]=="cuphead-opening-dxbc-v3" and 0<=shader_pass<3)
    stage=manifest["texture_routes"][shader_pass]["progFragment"]
    variants=manifest["passes"][shader_pass]["progFragment"]
    need(len(stage)==len(variants)==1 and stage[0]["sha256"]==variants[0]["shader_sha256"])
    slots={site["texture"] for site in stage[0]["sites"]
           if site["route"] is not None and site["route"]["name"]=="_MainTex" and
           site["route"]["slot"]==site["texture"] and site["route"]["multisampled"] is False}
    need(len(slots)==1)
    slot=slots.pop()
    need(type(slot) is int and 0<=slot<128)
    return slot


def srv_argument(raw,count,offset):
    if raw==b"NULL":
        return None
    if count==1 and raw.startswith(b"&"):
        values=[raw[1:]]
    elif raw.startswith(b"{") and raw.endswith(b"}"):
        values=raw[1:-1].split(b", ")
    else:
        return None
    if len(values)!=count or not all(re.fullmatch(PTR+b"|NULL",v) for v in values):
        return None
    selected=values[offset]
    return None if selected==b"NULL" else int(selected,16)


def opening_bound_sources(data,window,target,slot=None):
    """Track requested PS slots; bindings alone do not prove shader usage."""
    need(0<len(data)<=REPORT_MAX and window[0]<target<window[1] and (slot is None or 0<=slot<128))
    src,dst,context=window[2:]
    views={}
    sources={}
    output=None
    unknown_outputs=False
    last=-1

    def bound_address(handle):
        if handle and views.get(handle[0])==handle[1]:
            return handle[0],handle[1][1]
        return None,None

    for line in data.splitlines():
        if not line.strip():
            continue
        match=CALL.fullmatch(line)
        need(match is not None)
        call,owner,method,args,ret=match.groups()
        call=int(call)
        need(call>last)
        last=call
        if call>target:
            break
        name=method.decode("ascii")
        if name in VIEWS and owner.startswith(b"ID3D11Device") and ret in SUCCESS:
            parameter,role=VIEWS[name]
            resource=re.search(rb", pResource = ("+PTR+rb"),",args)
            view=re.search(rb", "+parameter.encode()+rb" = &("+PTR+rb")$",args)
            if view:
                view_id=int(view[1],16)
                views.pop(view_id,None)
                if resource:
                    views[view_id]=(role,int(resource[1],16),call)
        elif name=="Release" and ret in (b"0",b"0x0"):
            ptr=THIS.search(args)
            if ptr:
                released=int(ptr[1],16)
                views.pop(released,None)
                if released in (src,dst):
                    views={k:v for k,v in views.items() if v[1]!=released}
                if released==context:
                    sources.clear()
                    output=None
                    unknown_outputs=True
        elif owner.startswith(b"ID3D11DeviceContext"):
            ptr=THIS.search(args)
            if not ptr or int(ptr[1],16)!=context:
                continue
            if name in ("ClearState","SwapDeviceContextState","ExecuteCommandList","FinishCommandList"):
                sources.clear()
                output=None
                unknown_outputs=(name!="ClearState")
            elif name in ("OMSetRenderTargetsAndUnorderedAccessViews","CSSetUnorderedAccessViews"):
                # Do not infer KEEP, UAV aliasing or automatic SRV unbinding.
                sources.clear()
                output=None
                unknown_outputs=True
            elif name=="OMSetRenderTargets":
                row=OUT_ARGS.search(args)
                addr=int(row[1],16) if row else None
                view=views.get(addr)
                output=(addr,view) if view and view[0]==1 else None
                if bound_address(output)[1]!=dst:
                    sources.clear()
            elif name=="PSSetShaderResources":
                row=SRV_ARGS.search(args)
                if not row:
                    sources.clear()
                    continue
                start,count=map(int,row.groups()[:2])
                if not (0<=start<128 and 0<=count<=128-start):
                    sources.clear()
                    continue
                if bound_address(output)[1]!=dst:
                    sources.clear()
                    continue
                for index in (range(start,start+count) if slot is None else (slot,)):
                    if not start<=index<start+count:
                        continue
                    addr=srv_argument(row[3],count,index-start)
                    view=views.get(addr)
                    sources.pop(index,None)
                    if view and view[0]==0 and view[1]==src:
                        sources[index]=(addr,view)
            elif call==target and name in ("Draw","DrawIndexed"):
                selected={index:handle[0] for index,handle in sources.items()
                          if bound_address(handle)[1]==src}
                dview,dresource=bound_address(output)
                return not unknown_outputs,selected,dview if dresource==dst else None
    return False,{},None


def live_opening_views(data,window,target,slot):
    """Check exact source slot and destination view at one bracketed D3D11 draw."""
    valid,sources,dview=opening_bound_sources(data,window,target,slot)
    sview=sources.get(slot)
    return valid and sview is not None and dview is not None,sview,dview


def locate_surfaces(root,index):
    root=root.resolve(strict=True)
    trace,exe=trace_inputs(root)
    receipts=root/"receipts"
    need((receipts/"identity.private.txt").is_file())
    data=[]
    for point in ("before","after"):
        path=receipts/f"opening-surfaces-{point}.private.txt"
        need(not any(path.with_name(path.name+suffix).exists() for suffix in (".refused",".duplicate")))
        with path.open("rb") as f:
            data.append(f.read(257))
    shader_pass,src,dst=read_surface_identity(*data)
    report=root/"opening-surface-views.private.txt"
    dump(trace,exe,report,tuple(VIEWS)+MARKER_CREATES+MARKER_COPIES+VIEW_STATE+("Release",))
    with report.open("rb") as f:
        dump_data=f.read(REPORT_MAX+1)
    source,destination=surface_view_evidence(dump_data,(src,dst))
    marker_counts=[]
    window=marker_window(dump_data,coverage=marker_counts)
    print("Original Windows DXGI opening surfaces: stable=true "
          f"source_view_seen={str(source).lower()} destination_view_seen={str(destination).lower()} "
          "draw_bound=false azahar=false")
    if window is None:
        print(f"Original Windows DXGI opening marker window: markers=false created={marker_counts[0]} "
              f"copied={marker_counts[1]} draw_bound=false azahar=false")
        return
    marked_src,marked_dst=surface_view_evidence(dump_data,window[2:4])
    selected=window_candidates(root/"opening-private-pair"/"draw-candidates.private.json",window,shader_pass)
    print("Original Windows DXGI opening marker window: markers=true "
          f"source_view_seen={str(marked_src).lower()} destination_view_seen={str(marked_dst).lower()} "
          f"draw_candidates={len(selected)} draw_bound=false azahar=false")
    if len(selected)==1:
        slot=source_slot(index,shader_pass)
        bound,sview,dview=live_opening_views(dump_data,window,selected[0],slot)
        print("Original Windows DXGI opening draw binding: "
              f"source_slot={str(sview is not None).lower()} destination={str(dview is not None).lower()} "
              f"draw_bound={str(bound).lower()} azahar=false")
        if bound:
            (root/"opening-draw-binding.private.json").write_text(
                json.dumps({"draw_call":selected[0],"shader_pass":shader_pass,"context":window[4],
                            "input_view":sview,"output_view":dview,"source_slot":slot}),encoding="utf-8")
    (root/"opening-marker-window.private.json").write_text(
        json.dumps({"range":window[:2],"source":window[2],"destination":window[3],
                    "shader_pass":shader_pass,"shader_candidates":selected}),encoding="utf-8")


def locate_pairs(root,index):
    root=root.resolve(strict=True)
    trace,exe=trace_inputs(root)
    pairs=pair_index(index)
    work=root/"opening-private-pair"
    work.mkdir()
    report=work/"calls.private.txt"
    methods=tuple(CREATE_METHODS)+STATE_METHODS
    dump(trace,exe,report,methods,blobs=True)
    def blob(name,size):
        path=work/name
        info=path.stat(follow_symlinks=False)
        need(stat.S_ISREG(info.st_mode) and info.st_size==size)
        with path.open("rb") as f:
            return f.read(size+1)
    coverage=set()
    with report.open("rb") as f:
        found=match_pairs(f.read(REPORT_MAX+1),pairs,blob,coverage=coverage)
    for stage in ("Vertex","Pixel"):
        counts=[sum(row[:2]==(stage,phase) for row in coverage)
                for phase in ("creation","class_linkage","bind")]
        print(f"Original Windows DXGI opening shader coverage: stage={stage.lower()} "
              f"created={counts[0]} class_linkage={counts[1]} bound={counts[2]} azahar=false")
    if found:
        (work/"draw-candidates.private.json").write_text(
            json.dumps([{"draw_call":call,"shader_pass":ps} for call,ps in found]),encoding="utf-8")
    print(f"Original Windows DXGI opening shader pairs: passes={len({ps for _,ps in found})} "
          f"draw_candidates={len(found)} managed_call_bound=false azahar=false")


IA_METHODS=("CreateInputLayout","CreateBuffer","Release","IASetInputLayout","IASetVertexBuffers",
            "IASetIndexBuffer","IASetPrimitiveTopology","ClearState","SwapDeviceContextState",
            "ExecuteCommandList","FinishCommandList","Draw","DrawIndexed")
LAYOUT_ELEMENT=re.compile(rb'\{SemanticName = "([A-Za-z_][A-Za-z_0-9]{0,63})", SemanticIndex = ([0-9]+), '
                          rb'Format = (DXGI_FORMAT_[A-Z0-9_]+), InputSlot = ([0-9]+), '
                          rb'AlignedByteOffset = ([0-9]+|D3D11_APPEND_ALIGNED_ELEMENT), '
                          rb'InputSlotClass = D3D11_INPUT_PER_VERTEX_DATA, InstanceDataStepRate = 0\}')
VB_ARGS=re.compile(rb", StartSlot = ([0-9]+), NumBuffers = ([0-9]+), ppVertexBuffers = (.+?), pStrides = (.+?), pOffsets = (.+)$")
IB_ARGS=re.compile(rb", pIndexBuffer = ("+PTR+rb"), Format = (DXGI_FORMAT_R16_UINT|DXGI_FORMAT_R32_UINT), Offset = ([0-9]+)$")


def ia_array(value,count,element):
    if value.startswith(b"&") and count==1:
        rows=[value[1:]]
    elif value.startswith(b"{") and value.endswith(b"}"):
        rows=value[1:-1].split(b", ") if value!=b"{}" else []
    else:
        return None
    return rows if len(rows)==count and all(re.fullmatch(element,r) for r in rows) else None


def opening_layout(args):
    row=re.search(rb", pInputElementDescs = (.+?), NumElements = ([0-9]+), pShaderBytecodeWithInputSignature = ",args)
    if not row:
        return None
    raw,count=row[1],int(row[2])
    if not 1<=count<=32:
        return None
    if count==1 and raw.startswith(b"&"):
        raw=raw[1:]
    elif raw.startswith(b"{{") and raw.endswith(b"}}"):
        raw=raw[1:-1]
    else:
        return None
    elements=[]
    at=0
    for _ in range(count):
        found=LAYOUT_ELEMENT.match(raw,at)
        if found is None:
            return None
        name,index,fmt,slot,offset=found.groups()
        idx,n=int(index),int(slot)
        off=4294967295 if offset==b"D3D11_APPEND_ALIGNED_ELEMENT" else int(offset)
        if idx>31 or n>31 or off>4294967295:
            return None
        elements.append((name.decode("ascii"),idx,fmt.decode("ascii"),n,off))
        at=found.end()
        if len(elements)<count:
            if raw[at:at+2]!=b", ":
                return None
            at+=2
    if at!=len(raw) or len({(name,idx) for name,idx,_,_,_ in elements})!=count:
        return None
    return elements


def opening_draw_ia(data,target,context,*,phase=None):
    need(0<len(data)<=REPORT_MAX and target>=0 and context>0)
    layouts,buffers,vertices={},{},{}
    layout=index=topology=None
    last=-1
    def label(value):
        if phase is not None:
            phase[:] = [value]
    label("draw_context")
    for line in data.splitlines():
        if not line.strip():
            continue
        row=CALL.fullmatch(line)
        need(row is not None)
        num,owner,method,args,ret=row.groups()
        call=int(num)
        need(call>last)
        last=call
        if call>target:
            break
        name=method.decode("ascii")
        if owner.startswith(b"ID3D11Device") and name in ("CreateInputLayout","CreateBuffer") and ret in SUCCESS:
            out=re.search(rb", pp(?:InputLayout|Buffer) = &("+PTR+rb")$",args)
            if not out:
                continue
            ptr=int(out[1],16)
            need(ptr>0)
            layouts.pop(ptr,None)
            buffers.pop(ptr,None)
            if name=="CreateInputLayout":
                items=opening_layout(args)
                if items:
                    layouts[ptr]=(call,items)
            else:
                desc=re.search(rb", pDesc = &?\{ByteWidth = ([0-9]+), Usage = [A-Z0-9_]+, BindFlags = ([A-Z0-9_| ]+),",args)
                if desc and 0<int(desc[1])<=1<<29:
                    buffers[ptr]=(call,int(desc[1]),desc[2].split(b" | "))
        elif name=="Release" and ret in (b"0",b"0x0"):
            ptr=THIS.search(args)
            if ptr:
                obj=int(ptr[1],16)
                layouts.pop(obj,None)
                buffers.pop(obj,None)
                if obj==context:
                    vertices.clear()
                    layout=index=topology=None
        elif owner.startswith(b"ID3D11DeviceContext"):
            obj=THIS.search(args)
            if not obj or int(obj[1],16)!=context:
                continue
            if name in ("ClearState","SwapDeviceContextState","ExecuteCommandList","FinishCommandList"):
                vertices.clear()
                layout=index=topology=None
            elif name=="IASetInputLayout":
                identity=re.search(rb", pInputLayout = ("+PTR+rb")$",args)
                ptr=int(identity[1],16) if identity else None
                layout=(ptr,layouts[ptr][0]) if ptr in layouts else None
            elif name=="IASetPrimitiveTopology":
                topology=next((value for suffix,value in (
                    (b"TRIANGLELIST","triangle_list"),(b"TRIANGLESTRIP","triangle_strip"))
                    if args.endswith(b", Topology = D3D11_PRIMITIVE_TOPOLOGY_"+suffix)),None)
            elif name=="IASetVertexBuffers":
                vb=VB_ARGS.search(args)
                if not vb or not 0<=int(vb[1])<32 or not 0<=int(vb[2])<=32-int(vb[1]):
                    vertices.clear()
                    continue
                start,count=int(vb[1]),int(vb[2])
                for slot in range(start,start+count):
                    vertices.pop(slot,None)
                ids=ia_array(vb[3],count,PTR+b"|NULL")
                strides=ia_array(vb[4],count,rb"[0-9]+")
                offsets=ia_array(vb[5],count,rb"[0-9]+")
                if ids is None or strides is None or offsets is None:
                    continue
                for slot,ptr,stride,offset in zip(range(start,start+count),ids,strides,offsets,strict=True):
                    entry=int(ptr,16) if ptr!=b"NULL" else None
                    step,off=int(stride),int(offset)
                    if entry in buffers and b"D3D11_BIND_VERTEX_BUFFER" in buffers[entry][2] and 0<step<=2048 and off<buffers[entry][1]:
                        vertices[slot]=(entry,buffers[entry][0],step,off)
            elif name=="IASetIndexBuffer":
                ib=IB_ARGS.search(args)
                index=None
                if ib:
                    ptr=int(ib[1],16)
                    size=2 if ib[2]==b"DXGI_FORMAT_R16_UINT" else 4
                    off=int(ib[3])
                    if ptr in buffers and b"D3D11_BIND_INDEX_BUFFER" in buffers[ptr][2] and off%size==0 and off<buffers[ptr][1]:
                        index=(ptr,buffers[ptr][0],size,off)
            elif call==target and name in ("Draw","DrawIndexed"):
                label("layout_topology")
                if not topology or layout is None or layout[0] not in layouts or layouts[layout[0]][0]!=layout[1]:
                    return None
                elements=layouts[layout[0]][1]
                label("draw_shape")
                count=re.search(rb", IndexCount = ([0-9]+), StartIndexLocation = ([0-9]+), BaseVertexLocation = (-?[0-9]+)$"
                                if name=="DrawIndexed" else rb", VertexCount = ([0-9]+), StartVertexLocation = ([0-9]+)$",args)
                if not count or int(count[1])!=(6 if topology=="triangle_list" else 4):
                    return None
                draw_count=int(count[1])
                start=int(count[2])
                base=int(count[3]) if name=="DrawIndexed" else 0
                if start>0xffffffff or not -(1<<31)<=base<(1<<31):
                    return None
                label("index_binding")
                if name=="DrawIndexed":
                    if not index or index[0] not in buffers or buffers[index[0]][0]!=index[1] or index[3]+(start+draw_count)*index[2]>buffers[index[0]][1]:
                        return None
                label("vertex_binding")
                streams=[]
                for slot in sorted({item[3] for item in elements}):
                    if slot not in vertices:
                        return None
                    ptr,born,stride,offset=vertices[slot]
                    if (ptr not in buffers or buffers[ptr][0]!=born or
                       (name=="Draw" and offset+(start+draw_count-1)*stride>=buffers[ptr][1])):
                        return None
                    streams.append((slot,ptr,born,stride,offset,buffers[ptr][1]))
                label("verified")
                return {"vertex_streams":streams,"index":index if name=="DrawIndexed" else None,
                        "layout_created":layout[1],"layout_elements":elements,"topology":topology,
                        "start":start,"base_vertex":base,"count":draw_count}
    return None


def locate_ia(root):
    root=root.resolve(strict=True)
    trace,exe=trace_inputs(root)
    with (root/"opening-draw-binding.private.json").open("rb") as f:
        raw=f.read(4097)
    need(0<len(raw)<=4096)
    bound=json.loads(raw)
    call,context=bound["draw_call"],bound["context"]
    need(type(call) is int and type(context) is int)
    report=root/"opening-ia.private.txt"
    dump(trace,exe,report,IA_METHODS)
    phase=[]
    with report.open("rb") as f:
        result=opening_draw_ia(f.read(REPORT_MAX+1),call,context,phase=phase)
    print(f"Original Windows DXGI opening input assembly: phase={phase[0]} layout_bound={str(result is not None).lower()} "
          f"vertex_streams={len(result['vertex_streams']) if result else 0} "
          f"indexed={str(result is not None and result['index'] is not None).lower()} buffers_recovered=false azahar=false")
    if result:
        (root/"opening-ia-binding.private.json").write_text(
            json.dumps({"draw_call":call,"context":context,"input_assembly":result}),encoding="utf-8")



def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("install","verify","pairs","surfaces","draw-ia"))
    p.add_argument("root",type=Path)
    p.add_argument('--private-dxbc-index',type=Path)
    a=p.parse_args(argv)
    if (a.mode in ("pairs","surfaces")) != (a.private_dxbc_index is not None):
        p.error("pairs and surfaces require --private-dxbc-index")
    try:
        if a.mode=="pairs":
            locate_pairs(a.root,a.private_dxbc_index)
        elif a.mode=="surfaces":
            locate_surfaces(a.root,a.private_dxbc_index)
        else:
            {"install":install,"verify":verify,"draw-ia":locate_ia}[a.mode](a.root)
    except (OSError,ValueError,KeyError,IndexError,TypeError,subprocess.SubprocessError):
        print(f"Original Windows DXGI capture: phase={a.mode}_unverified azahar=false")
        return 1
    if a.mode=="install":
        print("Original Windows DXGI capture tool: upstream_digest=true architecture=true")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
