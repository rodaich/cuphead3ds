"""Recover bounded D3D11 rasterizer and viewport state at the authenticated draw."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
import subprocess
from decimal import Decimal, InvalidOperation

from .cuphead_opening_trace import CALL, PTR, REPORT_MAX, SUCCESS, THIS, dump, need, trace_inputs
from .cuphead_opening_trace_ia_words import load

METHODS=("CreateRasterizerState","CreateRasterizerState1","CreateRasterizerState2","Release",
         "RSSetState","RSSetViewports","RSSetScissorRects","ClearState","ExecuteCommandList",
         "SwapDeviceContextState","FinishCommandList","Draw","DrawIndexed")
FLOAT=rb"[-+]?(?:[0-9]{1,14}(?:\.[0-9]{0,14})?|\.[0-9]{1,14})(?:[eE][-+]?[0-9]{1,3})?"
BOOL=rb"(TRUE|FALSE|0|1|true|false)"
VIEWPORT=re.compile(rb"\{TopLeftX = ("+FLOAT+rb"), TopLeftY = ("+FLOAT+rb"), Width = ("+
                    FLOAT+rb"), Height = ("+FLOAT+rb"), MinDepth = ("+FLOAT+rb"), MaxDepth = ("+FLOAT+rb")\}")
SCISSOR=re.compile(rb"\{left = (-?[0-9]{1,10}), top = (-?[0-9]{1,10}), right = (-?[0-9]{1,10}), bottom = (-?[0-9]{1,10})\}")
RASTER=re.compile(rb"\{FillMode = (D3D11_FILL_(?:SOLID|WIREFRAME)), CullMode = (D3D11_CULL_(?:NONE|FRONT|BACK)), "
                  rb"FrontCounterClockwise = "+BOOL+rb", DepthBias = (-?[0-9]{1,10}), DepthBiasClamp = ("+FLOAT+
                  rb"), SlopeScaledDepthBias = ("+FLOAT+rb"), DepthClipEnable = "+BOOL+rb", ScissorEnable = "+BOOL+
                  rb", MultisampleEnable = "+BOOL+rb", AntialiasedLineEnable = "+BOOL+
                  rb"(?:, ForcedSampleCount = ([0-9]{1,2})(?:, ConservativeRaster = (D3D11_CONSERVATIVE_RASTERIZATION_MODE_(?:OFF|ON)))?)?\}")
CREATE=re.compile(rb", pRasterizerDesc = &?(\{.{1,1024}\}), ppRasterizerState(?:1|2)? = &("+PTR+rb")$")
SET=re.compile(rb", pRasterizerState = ("+PTR+rb"|NULL)$")
VP_SET=re.compile(rb", NumViewports = ([0-9]{1,2}), pViewports = (.{1,4096})$")
SC_SET=re.compile(rb", NumRects = ([0-9]{1,2}), pRects = (.{1,4096})$")
VIEWPORT_NAMES=("x","y","width","height","min_depth","max_depth")
RASTER_NAMES=("fill","cull","front_ccw","depth_bias","depth_bias_clamp","slope_depth_bias",
              "depth_clip","scissor","multisample","antialias_lines","forced_samples","conservative")
DEFAULT_RASTER=dict(fill="D3D11_FILL_SOLID",cull="D3D11_CULL_BACK",front_ccw=False,depth_bias=0,
                    depth_bias_clamp="0",slope_depth_bias="0",depth_clip=True,scissor=False,
                    multisample=False,antialias_lines=False,forced_samples=0,
                    conservative="D3D11_CONSERVATIVE_RASTERIZATION_MODE_OFF")


def raster_desc(raw,version):
    m=RASTER.fullmatch(raw)
    if not m or (m[11] is not None)!=(version>=1) or (m[12] is not None)!=(version==2):
        return None
    fields=[x.decode("ascii") if x is not None else None for x in m.groups()]
    for i in (2,6,7,8,9):
        fields[i]=fields[i].lower() in ("true","1")
    if not -2147483648<=int(fields[3])<=2147483647:
        return None
    fields[3]=int(fields[3])
    fields[10]=int(fields[10] or 0)
    if fields[10] not in (0,1,2,4,8,16) or any(abs(Decimal(fields[i]))>Decimal("3.4028235e38") for i in (4,5)):
        return None
    fields[11]=fields[11] or DEFAULT_RASTER["conservative"]
    return dict(zip(RASTER_NAMES,fields,strict=True))


def structs(raw,count,pattern):
    if count==0 and raw in (b"{}",b"NULL"):
        return []
    if not 1<=count<=16:
        return None
    if raw.startswith(b"&") and count==1:
        data=raw[1:]
    elif raw.startswith(b"{{") and raw.endswith(b"}}"):
        data=raw[1:-1]
    else:
        return None
    at=0
    result=[]
    for n in range(count):
        m=pattern.match(data,at)
        if not m:
            return None
        result.append([x.decode("ascii") for x in m.groups()])
        at=m.end()
        if n+1<count:
            if data[at:at+2]!=b", ":
                return None
            at+=2
    return result if at==len(data) else None


def raster_at_draw(data,draw,context):
    need(0<len(data)<=REPORT_MAX and type(draw) is int and draw>0 and type(context) is int and context>0)
    states={}
    raster=viewports=scissors=None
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
        if method.startswith(b"CreateRasterizerState") and owner.startswith(b"ID3D11Device") and ret in SUCCESS:
            m=CREATE.search(args)
            if m:
                ptr=int(m[2],16)
                version=int(method[-1:]) if method[-1:] in (b"1",b"2") else 0
                desc=raster_desc(m[1],version)
                old=states.get(ptr)
                if old is not None and old[1]==desc:
                    continue # the device can return a cached equivalent state
                states[ptr]=(call,desc)
            continue
        ref=THIS.search(args)
        if not ref:
            continue
        obj=int(ref[1],16)
        if method==b"Release" and ret in (b"0",b"0x0"):
            states.pop(obj,None)
            if obj==context:
                raster=viewports=scissors=None
        elif owner.startswith(b"ID3D11DeviceContext") and obj==context:
            if method==b"ClearState":
                raster=(0,0) # documented implicit rasterizer state
                viewports=scissors=None
            elif method in (b"ExecuteCommandList",b"SwapDeviceContextState",b"FinishCommandList"):
                raster=viewports=scissors=None
            elif method==b"RSSetState":
                m=SET.search(args)
                if not m:
                    raster=None
                elif m[1]==b"NULL":
                    raster=(0,0)
                else:
                    ptr=int(m[1],16)
                    raster=(ptr,states[ptr][0]) if ptr in states else None
            elif method==b"RSSetViewports":
                m=VP_SET.search(args)
                viewports=structs(m[2],int(m[1]),VIEWPORT) if m else None
            elif method==b"RSSetScissorRects":
                m=SC_SET.search(args)
                scissors=structs(m[2],int(m[1]),SCISSOR) if m else None
            elif call==draw and method in (b"Draw",b"DrawIndexed"):
                desc=None
                origin="unresolved"
                if raster==(0,0):
                    desc=dict(DEFAULT_RASTER)
                    origin="default"
                elif raster and (state:=states.get(raster[0])) and state[0]==raster[1] and state[1]:
                    desc=state[1]
                    origin="bound"
                return dict(rasterizer=desc,rasterizer_origin=origin,
                            viewports=[dict(zip(VIEWPORT_NAMES,r,strict=True)) for r in viewports] if viewports is not None else None,
                            scissors=scissors)
    return None


def profile(packet):
    raster,viewports,scissors=(packet[k] for k in ("rasterizer","viewports","scissors"))
    if not viewports or len(viewports)!=1:
        return "viewport_unverified"
    x,y,w,h,z0,z1=(Decimal(viewports[0][k]) for k in VIEWPORT_NAMES)
    if not (x==y==z0==0 and z1==1 and 0<w<=16384 and 0<h<=16384 and
            w==w.to_integral_value() and h==h.to_integral_value()):
        return "viewport_not_origin_integral"
    if not raster:
        return "rasterizer_unverified"
    if raster["scissor"]:
        return "scissor_enabled" if scissors else "scissor_unverified"
    if not (raster["fill"]=="D3D11_FILL_SOLID" and raster["cull"]=="D3D11_CULL_NONE" and
            not any(raster[k] for k in ("multisample","antialias_lines","forced_samples","depth_bias")) and
            raster["conservative"]==DEFAULT_RASTER["conservative"] and
            Decimal(raster["depth_bias_clamp"])==Decimal(raster["slope_depth_bias"])==0):
        return "rasterizer_not_simple"
    # This alone doesn't prove matching RTV size, blend/write state, or samplers.
    return "simple_rs"



def raster_classes(desc):
    if desc is None:
        return "state_unresolved"
    codes=[]
    if desc["fill"]!="D3D11_FILL_SOLID":
        codes.append("wireframe")
    if desc["cull"]!="D3D11_CULL_NONE":
        codes.append("cull_front" if desc["cull"]=="D3D11_CULL_FRONT" else "cull_back")
    codes.append("front_ccw" if desc["front_ccw"] else "front_cw")
    for key in ("scissor","multisample","antialias_lines","forced_samples"):
        if desc[key]:
            codes.append(key)
    if not desc["depth_clip"]:
        codes.append("depth_clip_off")
    if abs(desc["depth_bias"]) or Decimal(desc["depth_bias_clamp"]) or Decimal(desc["slope_depth_bias"]):
        codes.append("depth_bias")
    if desc["conservative"]!=DEFAULT_RASTER["conservative"]:
        codes.append("conservative")
    return ",".join(codes)


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    a=p.parse_args()
    phase="inputs"
    try:
        root=a.root.resolve(strict=True)
        trace,exe=trace_inputs(root)
        bound=load(root/"opening-draw-binding.private.json",4096)
        draw,ctx=(bound[k] for k in ("draw_call","context"))
        phase="dump"
        path=root/"opening-raster-calls.private.txt"
        dump(trace,exe,path,METHODS)
        phase="parse"
        with path.open("rb") as f:
            result=raster_at_draw(f.read(REPORT_MAX+1),draw,ctx)
        need(result is not None)
        state=profile(result)
        phase="output"
        with (root/"opening-raster-state.private.json").open("x",encoding="utf-8") as f:
            json.dump(dict(draw_call=draw,shader_pass=bound["shader_pass"],**result),f)
    except (OSError,ValueError,KeyError,TypeError,IndexError,InvalidOperation,subprocess.SubprocessError):
        print(f"Original Windows DXGI opening rasterizer: phase={phase}_unverified azahar=false")
        return 1
    print(f"Original Windows DXGI opening rasterizer: phase={state} "
          f"origin={result['rasterizer_origin']} viewport_count={len(result['viewports'] or [])} "
          f"classes={raster_classes(result['rasterizer'])} azahar=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
