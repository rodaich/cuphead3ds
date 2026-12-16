"""Find a candidate for a full clear of the original opening color source.

This does not prove the camera, depth/stencil, actual screen colors, or a native
frame. Unknown operations after a clear invalidate the candidate.
"""
from argparse import ArgumentParser
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
import subprocess
import time

from .cuphead_boot_noise_observation import opening_readback
from .cuphead_opening_trace_prior import bounded, receipt
from .cuphead_opening_trace import CALL, MARKER_CREATES, PTR, REPORT_MAX, SUCCESS, THIS, VIEWS, marker_window, need, trace_inputs
from .cuphead_opening_trace_ia_words import load
from .cuphead_opening_trace_target import TEX_OUT, VIEW, resource_desc, target_at_draw, typed_view

RGBA="DXGI_FORMAT_R8G8B8A8_UNORM"
COLOR=rb"([-+]?(?:[0-9]{1,4}(?:\.[0-9]{0,12})?|\.[0-9]{1,12})(?:[eE][-+]?[0-9]{1,3})?)"
CLEAR=re.compile(rb"this = ("+PTR+rb"), pRenderTargetView = ("+PTR+
                 rb"), ColorRGBA = \{"+rb", ".join([COLOR]*4)+rb"\}")
DEST=re.compile(rb"(?:^|, )pDstResource = ("+PTR+rb"), ")
NO_WRITES=set(("AddRef","Release","QueryInterface","GetDevice","GetType","GetDesc","ClearState",
               "VSSetShader","PSSetShader","IASetInputLayout","IASetVertexBuffers","IASetIndexBuffer",
               "IASetPrimitiveTopology","VSSetConstantBuffers","PSSetConstantBuffers","PSSetSamplers",
               "PSSetShaderResources","OMSetRenderTargets","OMSetBlendState","OMSetDepthStencilState",
               "RSSetState","RSSetViewports","RSSetScissorRects","ClearDepthStencilView"))

def full_color_clear(data,source,ctx,before):
    need(0<len(data)<=REPORT_MAX and source>0 and ctx>0 and before>0)
    live=None
    views={}
    candidate=None
    last=-1
    closed=False
    for line in data.splitlines():
        if not line.strip():
            continue
        match=CALL.fullmatch(line)
        need(match is not None)
        number,owner,method,args,ret=match.groups()
        n=int(number)
        need(n>last)
        last=n
        if n>=before:
            closed=n==before and owner.startswith(b"ID3D11DeviceContext") and method in (b"Draw",b"DrawIndexed")
            break
        name=method.decode("ascii")
        obj=THIS.search(args)
        obj=int(obj[1],16) if obj else 0
        if owner.startswith(b"ID3D11Device") and name in MARKER_CREATES and ret in SUCCESS:
            m=TEX_OUT.search(args)
            if m and int(m[1],16)==source:
                live=resource_desc(args) if re.search(rb", MiscFlags = (?:0|0x0)\},",args) else None
                views.clear()
                candidate=None
            elif not m:
                candidate=None
            continue
        if owner.startswith(b"ID3D11Device") and name in VIEWS and ret in SUCCESS:
            param,role=VIEWS[name]
            out=re.search(rb", "+param.encode()+rb" = &("+PTR+rb")$",args)
            if not out:
                candidate=None
                continue
            vp=int(out[1],16)
            views.pop(vp,None)
            m=VIEW.search(args)
            if role==1 and live and m and int(m[1],16)==source:
                views[vp]=typed_view(m[2],live,1)
            continue
        if name=="Release" and ret in (b"0",b"0x0"):
            if obj in (source,ctx):
                live=None
                views.clear()
                candidate=None
            views.pop(obj,None)
            continue
        if owner.startswith(b"ID3D11DeviceContext") and name=="ClearRenderTargetView":
            m=CLEAR.fullmatch(args)
            view=views.get(int(m[2],16)) if m else None
            if (obj==ctx and view and view["format"]==RGBA and view["mip"]==0 and
                live["format"]==RGBA and live["mips"]==live["arrays"]==live["samples"]==1):
                colors=tuple(Decimal(v.decode("ascii")) for v in m.groups()[2:])
                candidate=(n,colors) if all(0<=v<=1 for v in colors) else None
            else:
                candidate=None
            continue
        if owner.startswith(b"ID3D11DeviceContext") and name in (
            "CopyResource","CopySubresourceRegion","CopySubresourceRegion1","ResolveSubresource",
            "UpdateSubresource","UpdateSubresource1"
        ):
            dest=DEST.search(args)
            if dest and int(dest[1],16) not in (0,source):
                continue
        if name not in NO_WRITES:
            candidate=None
    need(closed)
    return candidate


def dump_resource_history(trace,exe,path):
    command=[str(exe),"dump","--color=never",
             "--grep=^(ID3D11|IDXGI|IUnknown)[A-Za-z0-9_]*::",str(trace)]
    with path.open("xb") as out, subprocess.Popen(command,cwd=path.parent,stdout=out,stderr=subprocess.DEVNULL) as proc:
        deadline=time.monotonic()+55
        while proc.poll() is None:
            if time.monotonic()>deadline or path.stat().st_size>REPORT_MAX:
                proc.kill()
                proc.wait()
                raise ValueError("opening_clear_history_unverified")
            time.sleep(.15)
        need(proc.returncode==0)
    with path.open("rb") as f:
        return f.read(REPORT_MAX+1)


def matches_uniform_readback(raw,colors,width,height):
    pixels=width*height
    need(0<pixels<=4194304 and len(raw)==pixels*4 and len(colors)==4)
    rgba=bytes(round(v*255) for v in colors)
    return all(raw[channel::4].count(value)==pixels for channel,value in enumerate(rgba))


def main(argv=None):
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    a=p.parse_args(argv)
    try:
        root=a.root.resolve(strict=True)
        binding=load(root/"opening-draw-binding.private.json",4096)
        marker=load(root/"opening-marker-window.private.json",4096)
        trace,exe=trace_inputs(root)
        # Need the two post-draw marker copies as well, not just a guessed
        # end of interval or a draw number from a different trace.
        data=dump_resource_history(trace,exe,root/"opening-clear-history.private.txt")
        window=marker_window(data)
        need(window==(*marker["range"],marker["source"],marker["destination"],binding["context"]))
        target=target_at_draw(data,binding,marker)["source"]
        need(target and target["format"]==RGBA and target["mip"]==0 and target["levels"]==1 and target["samples"]==1)
        color=full_color_clear(data,marker["source"],binding["context"],binding["draw_call"])
        need(color is not None)
        records=root/"receipts"
        blit=receipt(records,"opening-material-blit.private.txt",512)
        need(opening_readback(records,blit)[0]=="uniform")
        width,height=target["width"],target["height"]
        need(tuple(map(int,blit.splitlines()[1].split()[1:3]))==(width,height))
        raw=bounded(records/"opening-source.private.rgba",width*height*4)
        need(matches_uniform_readback(raw,color[1],width,height))
    except (OSError,ValueError,TypeError,KeyError,IndexError,InvalidOperation):
        print("Original Windows opening source clear: unverified camera_clear_only=false azahar=false")
        return 1
    print("Original Windows opening source clear: color_history=candidate camera_clear_only=false azahar=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
