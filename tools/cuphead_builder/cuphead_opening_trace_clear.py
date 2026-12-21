"""Find a candidate for a full clear of the original opening color source.

This does not prove the camera, depth/stencil, actual screen colors, or a native
frame. Unknown operations after a clear invalidate the candidate.
"""
from argparse import ArgumentParser
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import struct
import subprocess
import time

from .cuphead_boot_noise_observation import opening_readback
from .cuphead_opening_camera_census import NAME as CAMERA_CENSUS, parse_evidence
from .cuphead_opening_trace_prior import bounded, receipt
from .cuphead_opening_trace import (
    CALL, MARKER_CREATES, PTR, REPORT_MAX, SUCCESS, SURFACE_IDS, THIS, VIEWS,
    marker_window, need, read_surface_identity, trace_inputs,
)
from .cuphead_opening_trace_ia_words import load
from .cuphead_opening_trace_target import TEX_OUT, VIEW, resource_desc, target_at_draw, typed_view

RGBA="DXGI_FORMAT_R8G8B8A8_UNORM"
COLOR=rb"([-+]?(?:[0-9]{1,4}(?:\.[0-9]{0,12})?|\.[0-9]{1,12})(?:[eE][-+]?[0-9]{1,3})?)"
CLEAR=re.compile(rb"this = ("+PTR+rb"), pRenderTargetView = ("+PTR+
                 rb"), ColorRGBA = \{"+rb", ".join([COLOR]*4)+rb"\}")
DEST=re.compile(rb"(?:^|, )pDstResource = ("+PTR+rb"), ")
OM_SINGLE=re.compile(rb"this = ("+PTR+rb"), NumViews = 1, ppRenderTargetViews = &("+PTR+
                     rb"), pDepthStencilView = (NULL|"+PTR+rb")")
D24="DXGI_FORMAT_D24_UNORM_S8_UINT"
D24_STORAGE="DXGI_FORMAT_R24G8_TYPELESS"
DEPTH_VIEW=re.compile(rb"this = "+PTR+rb", pResource = ("+PTR+rb"), pDesc = (NULL|"
    rb"&?\{Format = DXGI_FORMAT_D24_UNORM_S8_UINT, ViewDimension = D3D11_DSV_DIMENSION_TEXTURE2D, "
    rb"Flags = (?:0|0x0), Texture2D = \{MipSlice = 0\}\}), ppDepthStencilView = &("+PTR+rb")")
DEPTH_CLEAR=re.compile(rb"this = "+PTR+rb", pDepthStencilView = ("+PTR+
    rb"), ClearFlags = (?:D3D11_CLEAR_DEPTH \| D3D11_CLEAR_STENCIL|D3D11_CLEAR_STENCIL \| D3D11_CLEAR_DEPTH|3|0x3), "
    rb"Depth = "+COLOR+rb", Stencil = ([0-9]{1,3})")
DRAW_ONE=re.compile(rb"this = ("+PTR+rb"), VertexCount = ([0-9]{1,10}), StartVertexLocation = [0-9]{1,10}")
DRAW_INDEXED=re.compile(rb"this = ("+PTR+rb"), IndexCount = ([0-9]{1,10}), StartIndexLocation = [0-9]{1,10}, BaseVertexLocation = -?[0-9]{1,10}")
MAX_SOURCE_DRAWS=256
NO_WRITES=set(("AddRef","Release","QueryInterface","GetDevice","GetType","GetDesc","ClearState",
               "VSSetShader","PSSetShader","IASetInputLayout","IASetVertexBuffers","IASetIndexBuffer",
               "IASetPrimitiveTopology","VSSetConstantBuffers","PSSetConstantBuffers","PSSetSamplers",
               "PSSetShaderResources","OMSetRenderTargets","OMSetBlendState","OMSetDepthStencilState",
               "RSSetState","RSSetViewports","RSSetScissorRects","ClearDepthStencilView"))

# A depth-first clear can only bridge state calls that cannot write or
# rebind either view. A fuller color history is still tracked separately.
DEPTH_FIRST_STATE=NO_WRITES-{"OMSetRenderTargets","ClearState","ClearDepthStencilView",
                             "Release","AddRef","QueryInterface","GetDevice","GetType","GetDesc"}


def source_color_history(data,source,ctx,before):
    """Find the last exact full clear and ordered simple draws targeting its color subresource.

    An optional associated depth/stencil clear can precede or follow the
    color clear, but must use the exact bound view pair before any draw.
    Never infers visibility, scene ownership, or a SpriteRenderer identity.
    """
    need(0<len(data)<=REPORT_MAX and source>0 and ctx>0 and before>0)
    live=None
    views={}
    depth_textures={}
    depth_views={}
    candidate=None
    depth=pending_depth=None
    color_view=bound=bound_depth=0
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
        context=owner.startswith(b"ID3D11DeviceContext")
        if not (context and obj==ctx and
                (name in DEPTH_FIRST_STATE or name=="ClearRenderTargetView")):
            pending_depth=None
        if owner.startswith(b"ID3D11Device") and name in MARKER_CREATES and ret in SUCCESS:
            m=TEX_OUT.search(args)
            if not m:
                candidate=None
                depth=None
                bound=bound_depth=0
                continue
            resource=int(m[1],16)
            tex=resource_desc(args) if re.search(rb", MiscFlags = (?:0|0x0)\},",args) else None
            prior_depth=depth_textures.pop(resource,None)
            if depth and depth[4]==resource:
                depth=None
            if depth_views.get(bound_depth)==resource:
                bound_depth=0
            if prior_depth is not None:
                depth_views={v:r for v,r in depth_views.items() if r!=resource}
            if (tex and tex["format"] in (D24,D24_STORAGE) and
                tex["mips"]==tex["arrays"]==tex["samples"]==1 and tex["quality"] in ("0","0x0")):
                depth_textures[resource]=(tex["width"],tex["height"],tex["format"])
            if resource==source:
                live=tex
                views.clear()
                bound=bound_depth=0
                candidate=depth=None
            continue
        if owner.startswith(b"ID3D11Device") and name=="CreateDepthStencilView" and ret in SUCCESS:
            out=re.search(rb", ppDepthStencilView = &("+PTR+rb")$",args)
            if not out:
                depth_views.clear()
                bound_depth=0
                depth=None
                continue
            vp=int(out[1],16)
            depth_views.pop(vp,None)
            views.pop(vp,None)
            if vp==bound:
                bound=0
            if vp==bound_depth or (depth and vp==depth[3]):
                bound_depth=0
                depth=None
            m=DEPTH_VIEW.fullmatch(args)
            if m:
                resource=int(m[1],16)
                storage=depth_textures.get(resource)
                # A typeless resource cannot prove a default DSV format.
                # Admit it only with the explicit typed mip-zero view above.
                if storage and (storage[2]==D24 or m[2]!=b"NULL"):
                    depth_views[vp]=resource
            continue
        if owner.startswith(b"ID3D11Device") and name in VIEWS and ret in SUCCESS:
            param,role=VIEWS[name]
            out=re.search(rb", "+param.encode()+rb" = &("+PTR+rb")$",args)
            if not out:
                candidate=None
                continue
            vp=int(out[1],16)
            views.pop(vp,None)
            depth_views.pop(vp,None)
            if vp==bound:
                bound=0
            if vp==bound_depth or (depth and vp==depth[3]):
                bound_depth=0
                depth=None
            m=VIEW.search(args)
            if role==1 and live and m and int(m[1],16)==source:
                v=typed_view(m[2],live,1)
                if v and v["format"]==RGBA and v["mip"]==0:
                    views[vp]=v
            continue
        if name=="Release" and ret in (b"0",b"0x0"):
            prior_depth=depth_textures.pop(obj,None)
            depth_views.pop(obj,None)
            if prior_depth is not None:
                if depth_views.get(bound_depth)==obj:
                    bound_depth=0
                depth_views={v:r for v,r in depth_views.items() if r!=obj}
            if obj==bound_depth or (depth and obj in depth[3:]):
                bound_depth=0
                depth=None
            if obj in (source,ctx):
                live=None
                views.clear()
                bound=0
                candidate=None
            views.pop(obj,None)
            if obj==bound:
                bound=0
            continue
        if context and name=="OMSetRenderTargets":
            if obj==ctx:
                om=OM_SINGLE.fullmatch(args)
                bound=int(om[2],16) if om and int(om[2],16) in views else 0
                bound_depth=int(om[3],16) if bound and om[3]!=b"NULL" else 0
            continue
        if context and name=="ClearState" and obj==ctx:
            bound=bound_depth=0
            continue
        if context and name in ("Draw","DrawIndexed"):
            draw=(DRAW_ONE if name=="Draw" else DRAW_INDEXED).fullmatch(args)
            if (candidate and obj==ctx and bound in views and draw and
                 0<int(draw[2])<=0xffffffff and len(draws)<MAX_SOURCE_DRAWS):
                draws.append((n,name))
                if depth and bound_depth!=depth[3]:
                    depth=None
            else:
                candidate=None
            continue
        if context and name=="ClearDepthStencilView":
            called=DEPTH_CLEAR.fullmatch(args)
            if obj==ctx and called and bound in views and int(called[1],16)==bound_depth:
                resource=depth_views.get(bound_depth)
                storage=depth_textures.get(resource)
                z,stencil=Decimal(called[2].decode("ascii")),int(called[3])
                if storage and storage[:2]==(live["width"],live["height"]) and z in (0,1) and stencil<=255:
                    pending_depth=(n,int(z),stencil,bound_depth,resource,bound)
            depth=pending_depth if candidate and not draws and bound==color_view else None
            continue
        if context and name=="ClearRenderTargetView":
            depth=None
            m=CLEAR.fullmatch(args)
            view=views.get(int(m[2],16)) if m else None
            if (obj==ctx and view and view["format"]==RGBA and view["mip"]==0 and
                live["format"]==RGBA and live["mips"]==live["arrays"]==live["samples"]==1):
                colors=tuple(Decimal(v.decode("ascii")) for v in m.groups()[2:])
                candidate=(n,colors) if all(0<=v<=1 for v in colors) else None
                color_view=int(m[2],16) if candidate else 0
                if pending_depth and bound==color_view==pending_depth[5] and bound_depth==pending_depth[3]:
                    depth=pending_depth
                pending_depth=None
                draws.clear()
            else:
                candidate=None
                pending_depth=None
            continue
        if owner.startswith(b"ID3D11DeviceContext") and name in (
            "CopyResource","CopySubresourceRegion","CopySubresourceRegion1","ResolveSubresource",
            "UpdateSubresource","UpdateSubresource1"
        ):
            dest=DEST.search(args)
            if dest and int(dest[1],16) not in (0,source):
                if depth and int(dest[1],16)==depth[4]:
                    depth=None
                continue
        if name not in NO_WRITES:
            candidate=None
            bound=bound_depth=0
            depth=None
    need(closed)
    return (*candidate,tuple(draws),depth[:3] if depth else None) if candidate else None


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


def clear_camera_candidate(history,blit,camera_raw,surface_before,surface_after,width,height,draw_binding,marker):
    """Join independent same-frame Windows observations for the restricted clear-only path.

    It does not prove original camera instance identity on 3DS or authorize
    GPU clear values there (depth convention and pixel encoding are separate).
    Refusal here must not invalidate the general color history.
    """
    if history[2] or history[3] is None:
        return None
    camera,state=parse_evidence(camera_raw,blit)
    source_pass,_,_=read_surface_identity(surface_before,surface_after)
    frame=int(SURFACE_IDS.fullmatch(surface_before.replace(b"\r\n",b"\n"))[1])
    if not (state and state["frame"]==frame and state["shader_pass"]==source_pass and
            source_pass==draw_binding["shader_pass"]==marker["shader_pass"] and
            marker["shader_candidates"]==[draw_binding["draw_call"]] and
            marker["range"][0]<draw_binding["draw_call"]<marker["range"][1]):
        return None
    if not (all(camera.get(k) is True for k in ("camera_current","camera_in_scene0",
              "camera_enabled","orthographic","full_viewport")) and
            camera.get("clear_kind")=="solid" and camera.get("target_kind")=="source" and
            all(camera[k]==0 for k in ("enabled_bound_sprites","other_renderers","canvases"))):
        return None

    hazards=state.get("render_hazards")
    if hazards is not None and any(hazards.values()):
        return None

    def floats(words):
        return struct.unpack("<4f",struct.pack("<4i",*words))

    if floats(state["pixel_rect"])!=(0.0,0.0,float(width),float(height)):
        return None
    bg=floats(state["background"])
    rgba=[round(x*255) for x in history[1]]
    if not all(0<=x<=1 for x in bg) or [round(x*255) for x in bg]!=rgba:
        return None
    return {"frame":frame,"shader_pass":source_pass,"color_rgba8":rgba,
            "depth_stencil_clear":history[3],"managed_hazards_sampled":hazards is not None,
            "native_clear_authorized":False}


def maybe_clear_camera(history,blit,records,width,height,binding,marker):
    try:
        census=receipt(records,CAMERA_CENSUS,1024)
        before=receipt(records,"opening-surfaces-before.private.txt",256)
        after=receipt(records,"opening-surfaces-after.private.txt",256)
        return clear_camera_candidate(history,blit,census,before,after,width,height,binding,marker)
    except (OSError,ValueError,TypeError,KeyError,IndexError,struct.error):
        return None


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
        stock_camera=maybe_clear_camera(color,blit,records,width,height,binding,marker)
        result={"schema":"cuphead-opening-source-color-history-v1",
                "blit_call":binding["draw_call"],"source_clear_call":color[0],
                "draws":[{"call":call,"method":method} for call,method in color[2]],
                "uniform_readback_verified":not color[2],
                "depth_stencil_clear":color[3],"stock_clear_camera_candidate":stock_camera,
                "camera_draw_order_verified":False}
        with (root/"opening-source-color-history.private.json").open("x",encoding="ascii") as out:
            json.dump(result,out)
    except (OSError,ValueError,TypeError,KeyError,IndexError,InvalidOperation):
        print("Original Windows opening source clear: unverified camera_clear_only=false azahar=false")
        return 1
    print(f"Original Windows opening source clear: color_history=candidate color_draws={len(color[2])} "
          f"depth_stencil_clear={str(color[3] is not None).lower()} "
          f"stock_clear_camera_candidate={str(stock_camera is not None).lower()} "
          "native_clear_authorized=false camera_clear_only=false camera_draw_order_verified=false azahar=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
