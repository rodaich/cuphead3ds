"""Recover same-draw D3D11 output-merger and classify single-sample color overwrite."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
import subprocess

from .cuphead_opening_trace import CALL, PTR, REPORT_MAX, SUCCESS, THIS, dump, need, trace_inputs
from .cuphead_opening_trace_ia_words import load
from .cuphead_opening_trace_raster import BOOL, FLOAT, raster_classes

METHODS=("CreateBlendState","CreateBlendState1","OMSetBlendState","Release","ClearState",
         "ExecuteCommandList","SwapDeviceContextState","FinishCommandList","Draw","DrawIndexed")
CREATE=re.compile(rb", pBlendStateDesc = &?(\{.{1,12000}\}), ppBlendState1? = &("+PTR+rb")$")
SET=re.compile(rb", pBlendState = ("+PTR+rb"|NULL), BlendFactor = (NULL|\{.{1,150}\}), SampleMask = "
               rb"(D3D11_DEFAULT_SAMPLE_MASK|0x[0-9a-fA-F]{1,8}|[0-9]{1,10})$")
HEADER=re.compile(rb"\{AlphaToCoverageEnable = "+BOOL+rb", IndependentBlendEnable = "+BOOL+
                  rb", RenderTarget = (\{.{1,11900}\})\}")
BLEND=rb"(D3D11_BLEND_[A-Z0-9_]{1,40}|0x[0-9a-fA-F]{1,8}|[0-9]{1,3})"
OP=rb"(D3D11_BLEND_OP_[A-Z0-9_]{1,24}|0x[0-9a-fA-F]{1,8}|[0-9]{1,3})"
SLOT=re.compile(rb"\{BlendEnable = "+BOOL+rb"(?:, LogicOpEnable = "+BOOL+rb")?, SrcBlend = "+BLEND+
                rb", DestBlend = "+BLEND+rb", BlendOp = "+OP+rb", SrcBlendAlpha = "+BLEND+
                rb", DestBlendAlpha = "+BLEND+rb", BlendOpAlpha = "+OP+
                rb"(?:, LogicOp = (D3D11_LOGIC_OP_[A-Z0-9_]{1,32}|0x[0-9a-fA-F]{1,8}|[0-9]{1,3}))?, "
                rb"RenderTargetWriteMask = (0x[0-9a-fA-F]{1,2}|[0-9]{1,3})\}")
DEFAULT=dict(alpha_coverage=False,independent=False,blend=False,logic=False,write_mask=15,
             color_src="D3D11_BLEND_ONE",color_dst="D3D11_BLEND_ZERO",color_op="D3D11_BLEND_OP_ADD",
             alpha_src="D3D11_BLEND_ONE",alpha_dst="D3D11_BLEND_ZERO",alpha_op="D3D11_BLEND_OP_ADD",logic_op=None)


def uint(raw):
    return int(raw,16 if raw.startswith(b"0x") else 10)


def flag(token):
    return token.lower() in ("true","1")


def desc(raw,version):
    m=HEADER.fullmatch(raw)
    if not m:
        return None
    # The eight slots are fixed size. Only RT0 is bound for this authenticated draw.
    # Parse the rest for shape, but do not manufacture defaults for unused slots.
    data=m[3][1:-1]
    pos=0
    rows=[]
    for i in range(8):
        r=SLOT.match(data,pos)
        if r is None or (r[2] is not None)!=version or (r[9] is not None)!=version:
            return None
        mask=uint(r[10])
        if mask>15:
            return None
        rows.append((r,mask))
        pos=r.end()
        if i<7:
            if data[pos:pos+2]!=b", ":
                return None
            pos+=2
    if pos!=len(data):
        return None
    r,mask=rows[0]
    return dict(alpha_coverage=flag(m[1].decode()),independent=flag(m[2].decode()),
                blend=flag(r[1].decode()),logic=flag(r[2].decode()) if version else False,
                write_mask=mask,color_src=r[3].decode(),color_dst=r[4].decode(),color_op=r[5].decode(),
                alpha_src=r[6].decode(),alpha_dst=r[7].decode(),alpha_op=r[8].decode(),
                logic_op=r[9].decode() if version else None)


def output_at_draw(data,draw,context):
    need(0<len(data)<=REPORT_MAX and type(draw) is int and draw>0 and type(context) is int and context>0)
    states={}
    bound=None
    last=-1
    for line in data.splitlines():
        if not line.strip():
            continue
        row=CALL.fullmatch(line)
        need(row is not None)
        number,owner,method,args,ret=row.groups()
        call=int(number)
        need(call>last)
        last=call
        if call>draw:
            break
        if method in (b"CreateBlendState",b"CreateBlendState1") and owner.startswith(b"ID3D11Device") and ret in SUCCESS:
            m=CREATE.search(args)
            if m:
                ptr=int(m[2],16)
                d=desc(m[1],method.endswith(b"1"))
                if ptr not in states or states[ptr][1]!=d:
                    states[ptr]=(call,d)
            continue
        m=THIS.search(args)
        if not m:
            continue
        obj=int(m[1],16)
        if method==b"Release" and ret in (b"0",b"0x0"):
            states.pop(obj,None)
            if obj==context:
                bound=None
        elif obj==context and owner.startswith(b"ID3D11DeviceContext"):
            if method==b"ClearState":
                bound=(0,0,None,0xffffffff)
            elif method in (b"ExecuteCommandList",b"SwapDeviceContextState",b"FinishCommandList"):
                bound=None
            elif method==b"OMSetBlendState":
                x=SET.search(args)
                bound=None
                if x:
                    mask=0xffffffff if x[3]==b"D3D11_DEFAULT_SAMPLE_MASK" else uint(x[3])
                    need(mask<=0xffffffff)
                    factor=ia_factor(x[2])
                    if x[2]!=b"NULL" and factor is None:
                        continue
                    if x[1]==b"NULL":
                        bound=(0,0,factor,mask)
                    elif (ptr:=int(x[1],16)) in states:
                        bound=(ptr,states[ptr][0],factor,mask)
            elif call==draw and method in (b"Draw",b"DrawIndexed"):
                if bound is None:
                    return {}
                ptr,born,factor,mask=bound
                if ptr==0:
                    d,origin=DEFAULT,"default"
                elif ptr in states and states[ptr][0]==born and states[ptr][1] is not None:
                    d,origin=states[ptr][1],"bound"
                else:
                    return {}
                return dict(desc=d,origin=origin,factor=factor,sample_mask=mask)
    return None


def ia_factor(raw):
    if raw==b"NULL":
        return None
    m=re.fullmatch(rb"\{("+FLOAT+rb"), ("+FLOAT+rb"), ("+FLOAT+rb"), ("+FLOAT+rb")\}",raw)
    return [x.decode() for x in m.groups()] if m else None


def qualify(target,raster,output):
    if not target["destination"] or not target["source"] or not target["viewport_matches_target"]:
        return "target_unverified"
    if target["source"]["samples"]!=1 or target["destination"]["samples"]!=1:
        return "not_single_sample"
    flags=set(raster_classes(raster["rasterizer"]).split(","))
    # With triangles and a single-sample target, MultisampleEnable does not
    # itself require per-sample rendering. No culling/depth changes are relaxed.
    if flags-{"front_ccw","front_cw","multisample"}:
        return "raster_unverified"
    if not output:
        return "blend_unverified"
    d=output["desc"]
    if d["blend"] or d["logic"] or d["alpha_coverage"] or d["write_mask"]!=15 or not (output["sample_mask"]&1):
        return "not_overwrite"
    return "single_sample_overwrite"


def classes(output):
    if not output:
        return "state_unresolved"
    d=output["desc"]
    flags=[]
    for key in ("blend","logic","alpha_coverage"):
        if d[key]:
            flags.append(key)
    if d["blend"]:
        for key in ("color_src","color_dst","color_op","alpha_src","alpha_dst","alpha_op"):
            value=d[key]
            if value.startswith("D3D11_BLEND_"):
                flags.append(key+"_"+value.removeprefix("D3D11_BLEND_").lower())
            else:
                flags.append(key+"_enum_unresolved")
    if d["write_mask"]!=15:
        channels="".join(c for i,c in enumerate("rgba") if d["write_mask"]&(1<<i))
        flags.append("write_"+(channels or "none"))
    if not output["sample_mask"]&1:
        flags.append("sample_disabled")
    return ",".join(flags) or "full_color_write"


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    a=p.parse_args()
    phase="inputs"
    try:
        root=a.root.resolve(strict=True)
        trace,exe=trace_inputs(root)
        binding=load(root/"opening-draw-binding.private.json",4096)
        target=load(root/"opening-target-state.private.json",65536)
        raster=load(root/"opening-raster-state.private.json",65536)
        need(all(x[k]==binding[k] for x in (target,raster) for k in ("draw_call","shader_pass")))
        draw,ctx=(binding[k] for k in ("draw_call","context"))
        phase="dump"
        path=root/"opening-blend-calls.private.txt"
        dump(trace,exe,path,METHODS)
        phase="parse"
        with path.open("rb") as f:
            output=output_at_draw(f.read(REPORT_MAX+1),draw,ctx)
        need(output is not None)
        state=qualify(target,raster,output)
        phase="output"
        with (root/"opening-output-state.private.json").open("x",encoding="utf-8") as f:
            json.dump(dict(draw_call=draw,shader_pass=binding["shader_pass"],phase=state,**output),f)
    except (OSError,ValueError,TypeError,KeyError,IndexError,subprocess.SubprocessError):
        print(f"Original Windows DXGI opening output: phase={phase}_unverified azahar=false")
        return 1
    print(f"Original Windows DXGI opening output: phase={state} origin={output.get('origin','unresolved')} classes={classes(output)} azahar=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
