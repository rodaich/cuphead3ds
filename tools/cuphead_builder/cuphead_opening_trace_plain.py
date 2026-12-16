"""Locate the original no-material Blit's private D3D11 marker window.

A unique draw in this window is only a candidate. Even matching private
readbacks do not establish general texel mapping or native proof.
"""
import argparse
from decimal import InvalidOperation
from hashlib import sha256
import json
from pathlib import Path
import re
import stat

from .cuphead_opening_trace import (
    CALL, CREATE_METHODS, IA_METHODS, MARKER_COPIES, MARKER_CREATES, REPORT_MAX, STATE_METHODS,
    THIS, VIEWS, VIEW_STATE, dump, marker_window, match_pairs, need, opening_bound_sources,
    opening_draw_ia, trace_inputs,
)
from .cuphead_opening_trace_prior import bounded, receipt
from .cuphead_opening_trace_raster import METHODS as RASTER_METHODS, profile, raster_at_draw
from .cuphead_opening_trace_output import METHODS as OUTPUT_METHODS, output_at_draw, qualify
from .cuphead_opening_trace_target import typed_targets_at_draw, viewport_target
from .cuphead_opening_trace_orientation import copies, orientation, HEIGHT
from .cuphead_opening_dxbc import dxbc

IDENTITY = re.compile(rb"cuphead-opening-plain-surface-ids-v1 ([0-9]{1,10}) ([0-9a-f]{16}) ([0-9a-f]{16})\nend\n")


def locate(before, after, report):
    a,b=(IDENTITY.fullmatch(x.replace(b"\r\n",b"\n")) for x in (before,after))
    need(a is not None and b is not None and a.groups()==b.groups())
    frame,source,destination=a.groups()
    need(0<=int(frame)<2**31 and int(source,16)>0 and int(destination,16)>0 and source!=destination)
    window=marker_window(report,plain=True)
    if window is None:
        return "marker_window_missing",None
    start,end,src,dst,context=window
    draws=[]
    for line in report.splitlines():
        call=CALL.fullmatch(line)
        if not call:
            continue
        number,owner,method,args,_=call.groups()
        if not start<int(number)<end or not owner.startswith(b"ID3D11DeviceContext"):
            continue
        ptr=THIS.search(args)
        if method in (b"Draw",b"DrawIndexed",b"DrawInstanced",b"DrawIndexedInstanced",b"DrawAuto",
                      b"DrawInstancedIndirect",b"DrawIndexedInstancedIndirect",b"ExecuteCommandList"):
            need(ptr is not None)
            draws.append((int(number),int(ptr[1],16),method))
    if not draws:
        return "draw_missing",None
    if len(draws)!=1:
        return "draw_ambiguous",None
    number,owner,kind=draws[0]
    if owner!=context or kind not in (b"Draw",b"DrawIndexed"):
        return "draw_unsupported",None
    return "candidate",dict(schema="cuphead-opening-plain-draw-candidate-v1", frame=int(frame),
        draw_call=number, range=[start,end], source=src, destination=dst, context=context,
        draw_bound=False, native_plain_proof=0)


def inspect_draw(report,candidate):
    """Resolve only observed, live state. Geometry, sampling and pixels are unproved."""
    lo,hi=candidate["range"]
    ctx,draw=candidate["context"],candidate["draw_call"]
    window=(lo,hi,candidate["source"],candidate["destination"],ctx)
    valid,slots,output_view=opening_bound_sources(report,window,draw)
    if not valid or output_view is None or len(slots)!=1:
        return "views_unverified",None
    slot,view=next(iter(slots.items()))
    targets=typed_targets_at_draw(report,window,draw,slot,view,output_view)
    source,dst=targets["source"],targets["destination"]
    def rgba8(row):
        return row is not None and row["format"]=="DXGI_FORMAT_R8G8B8A8_UNORM" and (
            row["mip"],row["levels"],row["samples"],row["quality"])==(0,1,1,"0")
    if not rgba8(source) or not rgba8(dst):
        return "views_not_linear_rgba8",None
    if (source["width"],source["height"])!=(dst["width"],dst["height"]):
        return "size_mismatch",None
    raster=raster_at_draw(report,draw,ctx)
    if not raster or profile(raster)!="simple_rs" or not viewport_target(dst,raster):
        return "viewport_unverified",None
    output=output_at_draw(report,draw,ctx)
    overwritten=qualify(dict(targets,viewport_matches_target=True),raster,output)
    if overwritten!="single_sample_overwrite":
        return "output_unverified",None
    return "windows_state",dict(candidate,schema="cuphead-opening-plain-draw-windows-state-v1",
        input_view=view,output_view=output_view,source_slot=slot,views_bound=True,
        views=targets,windows_full_viewport=True,windows_rgba_write_state=True,
        geometry_verified=False,sampled_texels_verified=False,native_plain_proof=0)


def compare_readbacks(source_before,source_after,dst,w,h,source_top,destination_top):
    """Exact full-frame observation, not proof of general shader/UV semantics."""
    need(64<=w<=4096 and 32<=h<=4096 and w*h<=4194304)
    stride=4*w
    need(len(source_before)==len(source_after)==len(dst)==stride*h and source_before==source_after)
    src=memoryview(source_after)
    out=memoryview(dst)
    x_signal=y_signal=False
    for row in range(h):
        i=row*stride
        j=(row if source_top==destination_top else h-1-row)*stride
        line=src[i:i+stride]
        need(line==out[j:j+stride])
        # Require evidence that a reversal on either axis would change this image.
        if not y_signal:
            other=(h-1-row)*stride
            y_signal=line!=src[other:other+stride]
        if not x_signal:
            for x in range(0,stride//2,4):
                if line[x:x+4]!=line[stride-4-x:stride-x]:
                    x_signal=True
                    break
    need(x_signal and y_signal)


def pixel_observation(records,identity,report,packet):
    w,h=(packet["views"]["source"][k] for k in ("width","height"))
    need(64<=w<=4096 and 32<=h<=4096 and w*h<=4194304)
    expected=identity.splitlines()[0].split()[1:]
    data={}
    for phase, specs in (
        ("before", (("source",w,h),)),
        ("after", (("source",w,h),("destination",w,h),
                   ("source-rows",103,HEIGHT),("destination-rows",107,HEIGHT))),
    ):
        name=f"opening-plain-pixels-{phase}.private.txt"
        rows=receipt(records,name,1024).splitlines()
        need(len(rows)==2+len(specs) and rows[0].split()==[b"cuphead-opening-plain-pixels-v1",*expected]
             and rows[-1]==b"end")
        for row,(role,width,height) in zip(rows[1:-1],specs):
            label=f"plain-{phase}-{role}"
            fields=row.split()
            need(len(fields)==4 and fields[:3]==[label.encode(),str(width).encode(),str(height).encode()]
                 and re.fullmatch(rb"[0-9a-f]{64}",fields[-1]) is not None)
            raw=bounded(records/f"opening-{label}.private.rgba",4*width*height)
            need(len(raw)==4*width*height and sha256(raw).hexdigest().encode()==fields[-1])
            data[phase,role]=raw
    tops={}
    for role,width in (("source",103),("destination",107)):
        boxes=copies(report,packet["range"][1],packet[role],packet["context"],width,
                     "DXGI_FORMAT_R8G8B8A8_UNORM")
        need(boxes==[(5+17*i,2+4*i,3+7*i,h*(i+1)//7) for i in range(3)])
        tops[role],_=orientation(data["after",role],data["after",role+"-rows"],w,h,boxes,width)
    compare_readbacks(data["before","source"],data["after","source"],data["after","destination"],
                      w,h,tops["source"],tops["destination"])
    return dict(schema="cuphead-opening-plain-windows-pixel-observation-v1",draw_call=packet["draw_call"],
                frame=packet["frame"],width=w,height=h,source_top=tops["source"],
                destination_top=tops["destination"],windows_rgba_equal=True,
                geometry_verified=False,sampled_texels_verified=False,native_plain_proof=0)


def shader_identity(raw,kind):
    need(raw.startswith(b"DXBC") and kind in (0,1))
    for model in (4,5):
        try:
            row=dxbc(raw,kind,model)
        except ValueError:
            continue
        return dict(sha256=row["sha256"],model=row["model"])
    raise ValueError("opening_plain_shader_unverified")


def observe_pipeline(ia_report,shader_report,packet,blob):
    draw,context=packet["draw_call"],packet["context"]
    ia=opening_draw_ia(ia_report,draw,context)
    bindings=match_pairs(shader_report,{},None,selected=(draw,context))
    need(ia is not None and bindings is not None)
    stages={}
    for expected,kind,(stage,(name,size),created) in zip(("Vertex","Pixel"),(1,0),bindings,strict=True):
        need(stage==expected and created<draw)
        raw=blob(name,size)
        need(len(raw)==size)
        stages[stage.lower()]=dict(shader_identity(raw,kind),created=created)
    return dict(schema="cuphead-opening-plain-windows-pipeline-v1",draw_call=draw,context=context,
                frame=packet["frame"],input_assembly=ia,shaders=stages,
                vertex_bytes_recovered=False,geometry_verified=False,
                sampled_texels_verified=False,native_plain_proof=0)


def private_pipeline(root,trace,tool,packet):
    work=root/"opening-private-plain-pipeline"
    work.mkdir()
    ia=work/"ia.private.txt"
    shader=work/"shaders.private.txt"
    dump(trace,tool,ia,IA_METHODS)
    dump(trace,tool,shader,tuple(CREATE_METHODS)+STATE_METHODS,blobs=True)
    def blob(name,size):
        path=work/name
        info=path.stat(follow_symlinks=False)
        need(stat.S_ISREG(info.st_mode) and info.st_size==size)
        return bounded(path,size)
    result=observe_pipeline(bounded(ia,REPORT_MAX),bounded(shader,REPORT_MAX),packet,blob)
    with (root/"opening-plain-windows-pipeline.private.json").open("x",encoding="ascii") as out:
        json.dump(result,out)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    args=parser.parse_args()
    phase="unverified"
    state="not_checked"
    pixels="not_checked"
    pipeline="not_checked"
    try:
        root=args.root.resolve(strict=True)
        records=root/"receipts"
        need((records/"identity.private.txt").is_file())
        names=[f"opening-plain-surfaces-{p}.private.txt" for p in ("before","after")]
        if not any((records/(name+".entered")).is_file() for name in names):
            print("Original Windows opening plain Blit: phase=not_observed draw_bound=false native_plain_proof=false azahar=false")
            return 1
        if any((records/(name+suffix)).exists() for name in names for suffix in (".refused",".duplicate")):
            print("Original Windows opening plain Blit: phase=observation_refused draw_bound=false native_plain_proof=false azahar=false")
            return 1
        a,b=[receipt(records,name,256) for name in names]
        trace,tool=trace_inputs(root)
        report=root/"opening-plain-window.private.txt"
        methods=tuple(dict.fromkeys(MARKER_CREATES+MARKER_COPIES+tuple(VIEWS)+VIEW_STATE+
            RASTER_METHODS+OUTPUT_METHODS+("DrawInstanced","DrawIndexedInstanced","DrawAuto",
            "DrawInstancedIndirect","DrawIndexedInstancedIndirect")))
        dump(trace,tool,report,methods)
        data=bounded(report,REPORT_MAX)
        phase,candidate=locate(a,b,data)
        if candidate is not None:
            with (root/"opening-plain-draw-candidate.private.json").open("x",encoding="ascii") as out:
                json.dump(candidate,out)
            state,packet=inspect_draw(data,candidate)
            if packet is not None:
                with (root/"opening-plain-windows-state.private.json").open("x",encoding="ascii") as out:
                    json.dump(packet,out)
                try:
                    evidence=pixel_observation(records,b,data,packet)
                    with (root/"opening-plain-windows-pixels.private.json").open("x",encoding="ascii") as out:
                        json.dump(evidence,out)
                    pixels="windows_rgba_equal"
                except (OSError,ValueError,TypeError,KeyError,IndexError,RuntimeError):
                    pixels="unverified"
                try:
                    private_pipeline(root,trace,tool,packet)
                    pipeline="ia_vs_ps_bound"
                except (OSError,ValueError,TypeError,KeyError,IndexError,RuntimeError):
                    pipeline="unverified"
    except (OSError,ValueError,TypeError,KeyError,RuntimeError,InvalidOperation):
        phase="unverified"
    print(f"Original Windows opening plain Blit: phase={phase} state={state} pixels={pixels} pipeline={pipeline} native_plain_proof=false azahar=false")
    return 0 if phase=="candidate" else 1


if __name__=="__main__":
    raise SystemExit(main())
