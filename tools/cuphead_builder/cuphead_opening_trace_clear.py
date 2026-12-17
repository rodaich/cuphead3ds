"""Find a candidate for a full clear of the original opening color source.

This does not prove the camera, depth/stencil, actual screen colors, or a native
frame. Unknown operations after a clear invalidate the candidate.
"""
from argparse import ArgumentParser
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import subprocess
import time

from .cuphead_boot_noise_observation import opening_readback
from .cuphead_opening_trace_prior import bounded, receipt
from .cuphead_opening_trace import (
    CALL, MARKER_CREATES, PTR, REPORT_MAX, SUCCESS, THIS, VIEWS, marker_window, need, trace_inputs,
)
from .cuphead_opening_trace_ia_words import load
from .cuphead_opening_trace_target import TEX_OUT, VIEW, resource_desc, target_at_draw, typed_view

RGBA="DXGI_FORMAT_R8G8B8A8_UNORM"
COLOR=rb"([-+]?(?:[0-9]{1,4}(?:\.[0-9]{0,12})?|\.[0-9]{1,12})(?:[eE][-+]?[0-9]{1,3})?)"
CLEAR=re.compile(rb"this = ("+PTR+rb"), pRenderTargetView = ("+PTR+
                 rb"), ColorRGBA = \{"+rb", ".join([COLOR]*4)+rb"\}")
DEST=re.compile(rb"(?:^|, )pDstResource = ("+PTR+rb"), ")
OM_SINGLE=re.compile(rb"this = ("+PTR+rb"), NumViews = 1, ppRenderTargetViews = &("+PTR+
                     rb"), pDepthStencilView = (?:NULL|"+PTR+rb")")
DRAW_ONE=re.compile(rb"this = ("+PTR+rb"), VertexCount = ([0-9]{1,10}), StartVertexLocation = [0-9]{1,10}")
DRAW_INDEXED=re.compile(rb"this = ("+PTR+rb"), IndexCount = ([0-9]{1,10}), StartIndexLocation = [0-9]{1,10}, BaseVertexLocation = -?[0-9]{1,10}")
MAX_SOURCE_DRAWS=256
NO_WRITES=set(("AddRef","Release","QueryInterface","GetDevice","GetType","GetDesc","ClearState",
               "VSSetShader","PSSetShader","IASetInputLayout","IASetVertexBuffers","IASetIndexBuffer",
               "IASetPrimitiveTopology","VSSetConstantBuffers","PSSetConstantBuffers","PSSetSamplers",
               "PSSetShaderResources","OMSetRenderTargets","OMSetBlendState","OMSetDepthStencilState",
               "RSSetState","RSSetViewports","RSSetScissorRects","ClearDepthStencilView"))

def source_color_history(data,source,ctx,before):
    """Find the last exact full clear and ordered simple draws targeting its color subresource.

    Never infers visibility, scene ownership, depth, or a SpriteRenderer identity.
    """
    need(0<len(data)<=REPORT_MAX and source>0 and ctx>0 and before>0)
    live=None
    views={}
    candidate=None
    bound=0
    draws=[]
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
            terminal=THIS.search(args)
            closed=(n==before and owner.startswith(b"ID3D11DeviceContext") and terminal is not None
                    and int(terminal[1],16)==ctx and method in (b"Draw",b"DrawIndexed"))
            break
        name=method.decode("ascii")
        obj=THIS.search(args)
        obj=int(obj[1],16) if obj else 0
        if owner.startswith(b"ID3D11Device") and name in MARKER_CREATES and ret in SUCCESS:
            m=TEX_OUT.search(args)
            if m and int(m[1],16)==source:
                live=resource_desc(args) if re.search(rb", MiscFlags = (?:0|0x0)\},",args) else None
                views.clear()
                bound=0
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
            if vp==bound:
                bound=0
            m=VIEW.search(args)
            if role==1 and live and m and int(m[1],16)==source:
                v=typed_view(m[2],live,1)
                if v and v["format"]==RGBA and v["mip"]==0:
                    views[vp]=v
            continue
        if name=="Release" and ret in (b"0",b"0x0"):
            if obj in (source,ctx):
                live=None
                views.clear()
                bound=0
                candidate=None
            views.pop(obj,None)
            if obj==bound:
                bound=0
            continue
        context=owner.startswith(b"ID3D11DeviceContext")
        if context and name=="OMSetRenderTargets":
            if obj==ctx:
                om=OM_SINGLE.fullmatch(args)
                bound=int(om[2],16) if om and int(om[2],16) in views else 0
            continue
        if context and name=="ClearState" and obj==ctx:
            bound=0
            continue
        if context and name in ("Draw","DrawIndexed"):
            draw=(DRAW_ONE if name=="Draw" else DRAW_INDEXED).fullmatch(args)
            if (candidate and obj==ctx and bound in views and draw and
                 0<int(draw[2])<=0xffffffff and len(draws)<MAX_SOURCE_DRAWS):
                draws.append((n,name))
            else:
                candidate=None
            continue
        if owner.startswith(b"ID3D11DeviceContext") and name=="ClearRenderTargetView":
            m=CLEAR.fullmatch(args)
            view=views.get(int(m[2],16)) if m else None
            if (obj==ctx and view and view["format"]==RGBA and view["mip"]==0 and
                live["format"]==RGBA and live["mips"]==live["arrays"]==live["samples"]==1):
                colors=tuple(Decimal(v.decode("ascii")) for v in m.groups()[2:])
                candidate=(n,colors) if all(0<=v<=1 for v in colors) else None
                draws.clear()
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
            bound=0
    need(closed)
    return (*candidate,tuple(draws)) if candidate else None


def full_color_clear(data,source,ctx,before):
    result=source_color_history(data,source,ctx,before)
    return result[:2] if result is not None and not result[2] else None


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
        color=source_color_history(data,marker["source"],binding["context"],binding["draw_call"])
        need(color is not None)
        records=root/"receipts"
        blit=receipt(records,"opening-material-blit.private.txt",512)
        classification=opening_readback(records,blit)[0]
        width,height=target["width"],target["height"]
        need(tuple(map(int,blit.splitlines()[1].split()[1:3]))==(width,height))
        raw=bounded(records/"opening-source.private.rgba",width*height*4)
        if not color[2]:
            need(classification=="uniform" and matches_uniform_readback(raw,color[1],width,height))
        result={"schema":"cuphead-opening-source-color-history-v1",
                "blit_call":binding["draw_call"],"source_clear_call":color[0],
                "draws":[{"call":call,"method":method} for call,method in color[2]],
                "uniform_readback_verified":not color[2],"camera_draw_order_verified":False}
        with (root/"opening-source-color-history.private.json").open("x",encoding="ascii") as out:
            json.dump(result,out)
    except (OSError,ValueError,TypeError,KeyError,IndexError,InvalidOperation):
        print("Original Windows opening source clear: unverified camera_clear_only=false azahar=false")
        return 1
    print(f"Original Windows opening source clear: color_history=candidate color_draws={len(color[2])} "
          "camera_clear_only=false camera_draw_order_verified=false azahar=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
