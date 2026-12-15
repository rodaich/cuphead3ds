"""Recover only the live block-compressed material mip from the private opening trace."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re
import stat
import subprocess

from .cuphead_opening_trace import CALL, MARKER_CREATES, PTR, REPORT_MAX, SUCCESS, THIS, VIEWS, dump, need, trace_inputs
from .cuphead_opening_trace_ia_words import load
from .cuphead_opening_trace_target import TEX_OUT, VIEW, resource_desc, typed_view

METHODS=(*MARKER_CREATES,*VIEWS,"UpdateSubresource","UpdateSubresource1","Map","Release",
         "CopyResource","CopySubresourceRegion","CopySubresourceRegion1","ResolveSubresource",
         "DiscardResource","DiscardView","DiscardView1","GenerateMips","ExecuteCommandList")
CREATE_OK=re.compile(rb", BindFlags = D3D11_BIND_SHADER_RESOURCE, CPUAccessFlags = (?:0|0x0), MiscFlags = (?:0|0x0)(?:,|\})")
INIT=re.compile(rb", pInitialData = (?:&|\{)\{pSysMem = blob\(([0-9]{1,9})\), SysMemPitch = ([0-9]{1,9}), "
                rb"SysMemSlicePitch = [0-9]{1,10}\}\}?, ppTexture2D1? = &"+PTR+rb"$")
UPDATE=re.compile(rb", DstSubresource = ([0-9]{1,3}), pDstBox = NULL, pSrcData = blob\(([0-9]{1,9})\), "
                  rb"SrcRowPitch = ([0-9]{1,9}), SrcDepthPitch = [0-9]{1,10}(?:, CopyFlags = 0)?$")
DEST=re.compile(rb", pDstResource = ("+PTR+rb"),")
MAPPED=re.compile(rb", pResource = ("+PTR+rb"), Subresource = ([0-9]{1,4}),")
VIEW_OP=re.compile(rb", (?:pShaderResourceView|pResourceView) = ("+PTR+rb")(?:,|$)")
RESOURCE_OP=re.compile(rb", pResource = ("+PTR+rb")(?:,|$)")
MAX_BYTES=16<<20


def footprint(view):
    fmt=view["format"]
    m=re.fullmatch(r"DXGI_FORMAT_BC([1-57])_(?:UNORM(?:_SRGB)?|SNORM)",fmt)
    need(m is not None and view["levels"]==view["samples"]==1 and
         0<view["width"]<=4096 and 0<view["height"]<=4096)
    block=8 if m[1] in ("1","4") else 16
    return ((view["width"]+3)//4)*block,(view["height"]+3)//4


def span(size,pitch,row,rows):
    return row<=pitch<=65536 and (rows-1)*pitch+row<=size<=min(MAX_BYTES,rows*pitch)


def live_block_write(data,draw,selected):
    need(0<len(data)<=REPORT_MAX)
    view=selected["view"]
    row,rows=footprint(view)
    born,vborn=selected["resource_creation"],selected["view_creation"]
    need(type(draw) is type(born) is type(vborn) is int and 0<=born<vborn<draw)
    resource=last=-1
    authenticated=False
    candidate=None
    parsed=None
    aliases={}
    for text in data.splitlines():
        if not text.strip():
            continue
        match=CALL.fullmatch(text)
        need(match is not None)
        number,owner,method,args,ret=match.groups()
        call=int(number)
        need(call>last)
        last=call
        if call>=draw:
            break
        if call<born:
            continue
        name=method.decode("ascii")
        if owner.startswith(b"ID3D11Device") and ret in SUCCESS:
            if name in MARKER_CREATES:
                out=TEX_OUT.search(args)
                if call==born:
                    need(out is not None)
                    resource=int(out[1],16)
                    raw=resource_desc(args)
                    need(resource>0 and raw is not None and CREATE_OK.search(args) and raw["arrays"]==1)
                    parsed=raw
                    initial=INIT.search(args) if raw["mips"]==1 and view["mip"]==0 else None
                    if initial:
                        size,pitch=map(int,initial.groups())
                        if span(size,pitch,row,rows):
                            candidate=(call,size,pitch,"create")
                elif out and int(out[1],16)==resource:
                    raise ValueError("opening_texture_reincarnated")
            elif name in VIEWS:
                parameter,role=VIEWS[name]
                out=re.search(rb", "+parameter.encode()+rb" = &("+PTR+rb")$",args)
                desc=VIEW.search(args)
                if out:
                    vp=int(out[1],16)
                    aliases.pop(vp,None)
                    if desc and int(desc[1],16)==resource:
                        aliases[vp]=call
                        if call==vborn:
                            need(role==0 and typed_view(desc[2],parsed,0)==view)
                            authenticated=True
            continue
        if name=="Release" and ret in (b"0",b"0x0"):
            m=THIS.search(args)
            if m:
                obj=int(m[1],16)
                need(obj!=resource and aliases.get(obj)!=vborn)
                aliases.pop(obj,None)
        if not owner.startswith(b"ID3D11DeviceContext"):
            continue
        if name=="ExecuteCommandList":
            candidate=None # unseen deferred writes
        elif name in ("GenerateMips","DiscardView","DiscardView1"):
            ptr=VIEW_OP.search(args)
            if ptr is None or int(ptr[1],16) in aliases:
                candidate=None
        elif name=="Map":
            ptr=MAPPED.search(args)
            if ptr and int(ptr[1],16)==resource and int(ptr[2])==view["mip"] and ret in SUCCESS:
                candidate=None
        elif name=="DiscardResource":
            ptr=RESOURCE_OP.search(args)
            if ptr and int(ptr[1],16)==resource:
                candidate=None
        else:
            ptr=DEST.search(args)
            if ptr and int(ptr[1],16)==resource:
                candidate=None
                if name in ("UpdateSubresource","UpdateSubresource1"):
                    update=UPDATE.search(args)
                    if update:
                        mip,size,pitch=map(int,update.groups())
                        if mip==view["mip"] and span(size,pitch,row,rows):
                            candidate=(call,size,pitch,"update")
    need(authenticated)
    return candidate


def packed_blocks(raw,write,view):
    _,size,pitch,_=write
    row,rows=footprint(view)
    need(len(raw)==size and span(size,pitch,row,rows))
    return b"".join(raw[i*pitch:i*pitch+row] for i in range(rows))


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    a=p.parse_args()
    phase="inputs"
    try:
        root=a.root.resolve(strict=True)
        trace,exe=trace_inputs(root)
        sampled=load(root/"opening-sampled-views.private.json",65536)
        binding=load(root/"opening-draw-binding.private.json",4096)
        need(sampled["complete"] and all(sampled[k]==binding[k] for k in ("draw_call","shader_pass")))
        selected,=[v for slot,v in sampled["views"].items() if slot!=str(binding["source_slot"])]
        phase="format"
        footprint(selected["view"])
        work=root/"opening-blocks-private"
        work.mkdir()
        report=work/"history.private.txt"
        phase="dump"
        dump(trace,exe,report,METHODS)
        phase="history"
        with report.open("rb") as f:
            write=live_block_write(f.read(REPORT_MAX+1),binding["draw_call"],selected)
        need(write is not None)
        call,size,_,origin=write
        phase="blob"
        dump(trace,exe,work/"payload.private.txt",METHODS,blobs=True,calls=[call])
        outputs=list(work.glob("blob_call*.bin"))
        need(len(outputs)==1 and outputs[0].name==f"blob_call{call}.bin")
        status=outputs[0].stat(follow_symlinks=False)
        need(stat.S_ISREG(status.st_mode) and status.st_size==size)
        raw=packed_blocks(outputs[0].read_bytes(),write,selected["view"])
        phase="output"
        with (work/"material.private.blocks").open("xb") as f:
            f.write(raw)
        with (work/"material.private.json").open("x",encoding="utf-8") as f:
            json.dump(dict(draw_call=binding["draw_call"],shader_pass=binding["shader_pass"],
                           view=selected["view"],sha256=sha256(raw).hexdigest()),f)
    except (OSError,ValueError,TypeError,KeyError,IndexError,subprocess.SubprocessError):
        print(f"Original Windows DXGI opening material blocks: phase={phase}_unverified azahar=false")
        return 1
    print(f"Original Windows DXGI opening material blocks: phase=verified origin={origin} azahar=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
