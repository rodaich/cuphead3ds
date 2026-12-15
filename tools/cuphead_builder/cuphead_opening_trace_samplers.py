"""Recover original PS sampler descriptors for the authenticated opening draw."""
from argparse import ArgumentParser
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re
import subprocess

from .cuphead_opening_fragment_c import live_indices, output_indices
from .cuphead_opening_trace import CALL, PTR, REPORT_MAX, SUCCESS, THIS, dump, ia_array, need, trace_inputs
from .cuphead_opening_trace_ia_words import load
from .cuphead_opening_trace_raster import FLOAT
from .cuphead_opening_trace_replay import restore_plan

METHODS=("CreateSamplerState","Release","PSSetSamplers","ClearState","ExecuteCommandList",
         "SwapDeviceContextState","FinishCommandList","Draw","DrawIndexed")
CREATE=re.compile(rb", pSamplerDesc = &?(\{.{1,2048}\}), ppSamplerState = &("+PTR+rb")$")
SET=re.compile(rb", StartSlot = ([0-9]{1,2}), NumSamplers = ([0-9]{1,2}), ppSamplers = (.{1,1024})$")
ADDRESS=rb"(D3D11_TEXTURE_ADDRESS_(?:WRAP|MIRROR|CLAMP|BORDER|MIRROR_ONCE))"
DESC=re.compile(rb"\{Filter = (D3D11_FILTER_[A-Z0-9_]{1,80}), AddressU = "+ADDRESS+
                rb", AddressV = "+ADDRESS+rb", AddressW = "+ADDRESS+rb", MipLODBias = ("+FLOAT+
                rb"), MaxAnisotropy = ([0-9]{1,2}), ComparisonFunc = (D3D11_COMPARISON_(?:NEVER|LESS|EQUAL|LESS_EQUAL|GREATER|NOT_EQUAL|GREATER_EQUAL|ALWAYS)|0x0|0), "
                rb"BorderColor = \{("+FLOAT+rb"), ("+FLOAT+rb"), ("+FLOAT+rb"), ("+FLOAT+
                rb")\}, MinLOD = ("+FLOAT+rb"), MaxLOD = ("+FLOAT+rb")\}")
KEYS=("filter","u","v","w","bias","anisotropy","compare","border_r","border_g","border_b",
      "border_a","min_lod","max_lod")


def sampler_desc(raw):
    m=DESC.fullmatch(raw)
    if not m:
        return None
    out=dict(zip(KEYS,(x.decode("ascii") for x in m.groups()),strict=True))
    if not (0<=int(out["anisotropy"])<=16 and Decimal(out["min_lod"])<=Decimal(out["max_lod"]) and
            all(abs(Decimal(out[k]))<=Decimal("3.402824e38") for k in
                ("bias","border_r","border_g","border_b","border_a","min_lod","max_lod"))):
        return None
    return out


def live_slots(index,p):
    need(index["schema"]=="cuphead-opening-dxbc-v3" and type(p) is int and 0<=p<3)
    dxbc,=index["passes"][p]["progFragment"]
    reg,=index["registers"][p]["progFragment"]
    pixel,=index["pixel_plans"][p]
    need(reg["sha256"]==dxbc["shader_sha256"] and pixel["phase"] is None)
    plan=restore_plan(pixel["plan"])
    live=live_indices(plan,output_indices(plan))
    slots=set()
    for i,op in enumerate(plan["nodes"]):
        if i in live and op[0]=="sample_channel":
            slot=plan["sample_sites"][op[1]]["sampler"]
            need(type(slot) is int and 0<=slot<16)
            slots.add(slot)
    need(bool(slots))
    return slots


def sampler_at_draw(data,draw,context,required):
    need(0<len(data)<=REPORT_MAX and type(draw) is int and draw>0 and type(context) is int and context>0)
    states={}
    binding={}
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
        if method==b"CreateSamplerState" and owner.startswith(b"ID3D11Device") and ret in SUCCESS:
            m=CREATE.search(args)
            if m:
                pointer=int(m[2],16)
                desc=sampler_desc(m[1])
                if pointer not in states or states[pointer][1]!=desc:
                    states[pointer]=(call,desc)
            continue
        code=THIS.search(args)
        if not code:
            continue
        obj=int(code[1],16)
        if method==b"Release" and ret in (b"0",b"0x0"):
            states.pop(obj,None)
            if obj==context:
                binding.clear()
        elif owner.startswith(b"ID3D11DeviceContext") and obj==context:
            if method in (b"ClearState",b"ExecuteCommandList",b"SwapDeviceContextState",b"FinishCommandList"):
                binding.clear()
            elif method==b"PSSetSamplers":
                m=SET.search(args)
                if not m:
                    binding.clear()
                    continue
                start,count=int(m[1]),int(m[2])
                need(0<=start<16 and 0<=count<=16-start)
                if not count:
                    continue
                ids=ia_array(m[3],count,PTR+b"|NULL")
                if ids is None and m[3]==b"NULL":
                    ids=[b"NULL"]*count
                for i in range(count):
                    slot=start+i
                    binding.pop(slot,None)
                    if ids is not None and ids[i]!=b"NULL":
                        ptr=int(ids[i],16)
                        if ptr in states:
                            binding[slot]=(ptr,states[ptr][0])
            elif call==draw and method in (b"Draw",b"DrawIndexed"):
                result={}
                for slot in sorted(required):
                    if slot in binding:
                        ptr,born=binding[slot]
                        if ptr in states and states[ptr][0]==born and states[ptr][1] is not None:
                            result[slot]=states[ptr][1]
                return result
    return None


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("index",type=Path)
    a=p.parse_args()
    phase="inputs"
    try:
        root=a.root.resolve(strict=True)
        trace,exe=trace_inputs(root)
        receipt=load(root/"opening-draw-binding.private.json",4096)
        draw,ctx,num=(receipt[k] for k in ("draw_call","context","shader_pass"))
        phase="sample_sites"
        slots=live_slots(load(a.index,REPORT_MAX),num)
        phase="dump"
        path=root/"opening-sampler-calls.private.txt"
        dump(trace,exe,path,METHODS)
        phase="parse"
        with path.open("rb") as f:
            found=sampler_at_draw(f.read(REPORT_MAX+1),draw,ctx,slots)
        need(found is not None)
        phase="output"
        with (root/"opening-sampler-state.private.json").open("x",encoding="utf-8") as f:
            json.dump(dict(draw_call=draw,shader_pass=num,complete=set(found)==slots,samplers=found),f)
    except (OSError,ValueError,KeyError,TypeError,IndexError,InvalidOperation,subprocess.SubprocessError):
        print(f"Original Windows DXGI opening samplers: phase={phase}_unverified azahar=false")
        return 1
    print(f"Original Windows DXGI opening samplers: phase={'verified' if set(found)==slots else 'incomplete'} "
          f"bound={len(found)}/{len(slots)} azahar=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
