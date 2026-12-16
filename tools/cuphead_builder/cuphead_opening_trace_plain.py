"""Locate the original no-material Blit's private D3D11 marker window.

A unique draw in this window is only a candidate. It does not establish
view-slot bindings, GPU state, the identity texel mapping, or native proof.
"""
import argparse
import json
from pathlib import Path
import re

from .cuphead_opening_trace import (
    CALL, MARKER_COPIES, MARKER_CREATES, REPORT_MAX, THIS, dump, marker_window, need, trace_inputs,
)
from .cuphead_opening_trace_prior import bounded, receipt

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


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    args=parser.parse_args()
    phase="unverified"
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
        dump(trace,tool,report,MARKER_CREATES+MARKER_COPIES+("Release","Draw","DrawIndexed",
            "DrawInstanced","DrawIndexedInstanced","DrawAuto","DrawInstancedIndirect",
            "DrawIndexedInstancedIndirect","ExecuteCommandList"))
        phase,candidate=locate(a,b,bounded(report,REPORT_MAX))
        if candidate is not None:
            with (root/"opening-plain-draw-candidate.private.json").open("x",encoding="ascii") as out:
                json.dump(candidate,out)
    except (OSError,ValueError,TypeError,KeyError,RuntimeError):
        phase="unverified"
    print(f"Original Windows opening plain Blit: phase={phase} draw_bound=false native_plain_proof=false azahar=false")
    return 0 if phase=="candidate" else 1


if __name__=="__main__":
    raise SystemExit(main())
