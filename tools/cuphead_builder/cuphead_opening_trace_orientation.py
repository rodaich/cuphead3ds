"""Independently identify the Unity RGBA readback row order using actual GPU copies."""
from argparse import ArgumentParser
from hashlib import sha256
import json
from pathlib import Path
import re

from .cuphead_opening_trace import CALL, MARKER_COPIES, MARKER_CREATES, PTR, REPORT_MAX, SUCCESS, THIS, need
from .cuphead_opening_trace_ia_words import load
from .cuphead_opening_trace_prior import bounded, receipt, verify_prior
from .cuphead_opening_trace_target import TEX_OUT, resource_desc

WIDTH,HEIGHT,SPAN=79,19,13
COPY=re.compile(rb"pDstResource = ("+PTR+rb"), DstSubresource = 0, DstX = ([0-9]{1,3}), "
                rb"DstY = ([0-9]{1,3}), DstZ = 0, pSrcResource = ("+PTR+rb"), SrcSubresource = 0, "
                rb"pSrcBox = &?\{left = ([0-9]{1,5}), top = ([0-9]{1,5}), front = 0, "
                rb"right = ([0-9]{1,5}), bottom = ([0-9]{1,5}), back = 1\}(?:, CopyFlags = 0)?$")


def copies(data,after,source,context,width=WIDTH,required_format=None):
    need(0<len(data)<=REPORT_MAX)
    texture=None
    boxes=[]
    last=-1
    for line in data.splitlines():
        if not line.strip():
            continue
        m=CALL.fullmatch(line)
        need(m is not None)
        n,owner,method,args,ret=m.groups()
        n=int(n)
        need(n>last)
        last=n
        if n<=after:
            continue
        name=method.decode("ascii")
        if name in MARKER_CREATES and owner.startswith(b"ID3D11Device") and ret in SUCCESS:
            out=TEX_OUT.search(args)
            if not out:
                continue
            desc=resource_desc(args)
            if desc and (desc["width"],desc["height"],desc["samples"],desc["arrays"],desc["mips"])==(width,HEIGHT,1,1,1):
                need(required_format is None or desc["format"]==required_format)
                need(texture is None)
                texture=int(out[1],16)
        elif name in MARKER_COPIES and owner.startswith(b"ID3D11DeviceContext") and texture is not None:
            copy=COPY.search(args)
            ctx=THIS.search(args)
            if not copy or int(copy[1],16)!=texture:
                continue
            mid=int(copy[4],16)
            need(mid==source and ctx is not None and int(ctx[1],16)==context)
            dx,dy=int(copy[2]),int(copy[3])
            sx,sy,right,bottom=map(int,copy.groups()[4:])
            need(dx in (5,22,39) and 0<=dy<HEIGHT and sx+SPAN==right and sy+1==bottom and
                 dx not in {b[0] for b in boxes})
            boxes.append((dx,dy,sx,sy))
            if len(boxes)==3:
                return boxes
    return None


def orientation(native,mark,w,h,boxes,width=WIDTH):
    need(len(native)==4*w*h and len(mark)==4*width*HEIGHT and len(boxes)==3)
    def strip(pixels,w,h,x,y,top):
        need(0<=x<=w-SPAN and 0<=y<h)
        i=4*((y if top else h-1-y)*w+x)
        return pixels[i:i+4*SPAN]
    matches=[]
    for target_top in (True,False):
        for marker_top in (True,False):
            pairs=[(strip(native,w,h,sx,sy,target_top),strip(mark,width,HEIGHT,dx,dy,marker_top))
                   for dx,dy,sx,sy in boxes]
            if all(a==b for a,b in pairs) and len({a for a,_ in pairs})>=2:
                matches.append((target_top,marker_top))
    need(len(matches)==1)
    return matches[0]


def run(root,mark_phase):
    records=root/"receipts"
    binding=load(root/"opening-draw-binding.private.json",4096)
    marker=load(root/"opening-marker-window.private.json",4096)
    target=load(root/"opening-target-state.private.json",65536)
    output=load(root/"opening-output-state.private.json",65536)
    need(verify_prior(records,binding,marker,target,output)==(True,True))
    mark_phase("capture")
    raw=receipt(records,"opening-orientation.private.txt",256)
    identities=receipt(records,"opening-surfaces-after.private.txt",256).splitlines()[0].split()
    header,row,end=raw.splitlines()
    need(header.split()==[b"cuphead-opening-orientation-v1",identities[1],identities[2]] and end==b"end")
    digest=re.fullmatch(rb"orientation 79 19 ([0-9a-f]{64})",row)
    need(digest is not None)
    probe=bounded(records/"opening-orientation.private.rgba",4*WIDTH*HEIGHT)
    need(sha256(probe).hexdigest().encode()==digest[1])
    mark_phase("copy_trace")
    data=bounded(root/"opening-surface-views.private.txt",REPORT_MAX)
    box=copies(data,marker["range"][1],marker["destination"],binding["context"])
    need(box is not None)
    mark_phase("row_compare")
    w,h=(target["destination"][k] for k in ("width","height"))
    target_bytes=bounded(records/"opening-destination.private.rgba",4*w*h)
    target_top,probe_top=orientation(target_bytes,probe,w,h,box)
    mark_phase("output")
    with (root/"opening-row-orientation.private.json").open("x",encoding="utf-8") as f:
        json.dump(dict(draw_call=binding["draw_call"],shader_pass=binding["shader_pass"],
                       target_top=target_top,marker_top=probe_top),f)
    return target_top,probe_top


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    args=p.parse_args()
    phase="inputs"
    def mark(value):
        nonlocal phase
        phase=value
    try:
        target_top,probe_top=run(args.root.resolve(strict=True),mark)
    except (OSError,ValueError,TypeError,KeyError,IndexError):
        print(f"Original Windows DXGI opening row origin: phase={phase}_unverified azahar=false")
        return 1
    print("Original Windows DXGI opening row origin: phase=verified "
          f"target={'top' if target_top else 'bottom'} marker={'top' if probe_top else 'bottom'} "
          "method=gpu_copies azahar=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
