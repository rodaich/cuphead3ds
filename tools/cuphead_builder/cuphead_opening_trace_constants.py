"""Read the exact vertex and pixel constant words of the private opening draw."""
from argparse import ArgumentParser
import json
from pathlib import Path
import re
import subprocess

from .cuphead_opening_trace import CALL, PTR, REPORT_MAX, SUCCESS, THIS, dump, ia_array, need, trace_inputs
from .cuphead_opening_trace_buffers import METHODS, byte_reader, load_blobs, plan_writes

CB_METHODS=("CreateBuffer","Release","VSSetConstantBuffers","PSSetConstantBuffers",
            "VSSetConstantBuffers1","PSSetConstantBuffers1","ClearState","ExecuteCommandList",
            "SwapDeviceContextState","FinishCommandList","Draw","DrawIndexed")
CB_ARGS=re.compile(rb", StartSlot = ([0-9]+), NumBuffers = ([0-9]+), ppConstantBuffers = (.*)$")
CB_WINDOW=re.compile(rb"(.+?), pFirstConstant = (.+?), pNumConstants = (.+)$")
CB_DESC=re.compile(rb", pDesc = &?\{ByteWidth = ([0-9]+), Usage = [A-Z0-9_]+, BindFlags = D3D11_BIND_CONSTANT_BUFFER,")
CB_OUT=re.compile(rb", ppBuffer = &("+PTR+rb")$")


def require_words(index,shader_pass):
    with index.open("rb") as f:
        raw=f.read(REPORT_MAX+1)
    need(0<len(raw)<=REPORT_MAX and type(shader_pass) is int and 0<=shader_pass<3)
    manifest=json.loads(raw)
    need(manifest["schema"]=="cuphead-opening-dxbc-v3")
    vertex=manifest["vertex_buffer_routes"][shader_pass]
    pixel=manifest["fragment_buffer_routes"][shader_pass]
    need(len(vertex)==1 and vertex[0]["phase"] is None)
    required={}
    for stage,rows in (("VS",vertex[0]["routes"]),("PS",pixel)):
        need(isinstance(rows,list) and len(rows)<=256)
        shader="progVertex" if stage=="VS" else "progFragment"
        reg=manifest["registers"][shader_pass][shader]
        dxbc=manifest["passes"][shader_pass][shader]
        need(len(reg)==len(dxbc)==1 and reg[0]["sha256"]==dxbc[0]["shader_sha256"])
        for word in rows:
            slot,vector,lane,offset=(word[k] for k in ("buffer_slot","vector","lane","byte_offset"))
            need(all(type(x) is int for x in (slot,vector,lane,offset)) and
                 0<=slot<14 and 0<=lane<4 and
                 0<=vector<reg[0]["buffers"][str(slot)]["extent"][0] and
                 offset==vector*16+lane*4 and offset+4<=word["buffer_size"])
            key=(stage,slot)
            words=required.setdefault(key,{})
            need(offset not in words)
            words[offset]=(vector,lane)
    need(bool(required))
    return required


def constant_bindings(data,draw,context,required):
    need(0<len(data)<=REPORT_MAX and type(draw) is int and type(context) is int and draw>0 and context>0)
    buffers={}
    state={}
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
        name=method.decode("ascii")
        if name=="CreateBuffer" and owner.startswith(b"ID3D11Device") and ret in SUCCESS:
            out=CB_OUT.search(args)
            if out:
                ptr=int(out[1],16)
                buffers.pop(ptr,None)
                desc=CB_DESC.search(args)
                if desc and ptr>0 and 0<int(desc[1])<=16<<20 and int(desc[1])%16==0:
                    buffers[ptr]=(call,int(desc[1]))
            continue
        ptr=THIS.search(args)
        if not ptr:
            continue
        obj=int(ptr[1],16)
        if name=="Release" and ret in (b"0",b"0x0"):
            buffers.pop(obj,None)
            if obj==context:
                state.clear()
        elif owner.startswith(b"ID3D11DeviceContext") and obj==context:
            if name in ("ClearState","ExecuteCommandList","SwapDeviceContextState","FinishCommandList"):
                state.clear()
            elif name in ("VSSetConstantBuffers","PSSetConstantBuffers","VSSetConstantBuffers1","PSSetConstantBuffers1"):
                stage=name[:2]
                match=CB_ARGS.search(args)
                if not match:
                    state={k:v for k,v in state.items() if k[0]!=stage}
                    continue
                start,count=int(match[1]),int(match[2])
                need(0<=start<14 and 0<=count<=14-start)
                previous={slot:state.get((stage,slot)) for slot in range(start,start+count)}
                for slot in range(start,start+count):
                    state.pop((stage,slot),None)
                arr=match[3]
                first=counts=None
                if name.endswith("1"):
                    window=CB_WINDOW.fullmatch(arr)
                    if window is None:
                        continue
                    arr,first,counts=window.groups()
                    if first==counts==b"NULL":
                        first=counts=None
                    else:
                        first=ia_array(first,count,rb"[0-9]+")
                        counts=ia_array(counts,count,rb"[0-9]+")
                        if first is None or counts is None or any(int(x)%16 or int(x)>0xffffffff for x in first) or any(
                            int(y)>4096 or int(y)%16 for y in counts
                        ):
                            continue
                ids=ia_array(arr,count,PTR+b"|NULL")
                if ids is None:
                    continue
                for i,token in enumerate(ids):
                    if token==b"NULL" or (ptr:=int(token,16)) not in buffers:
                        continue
                    born,length=buffers[ptr]
                    offset,span=0,min(length,65536)
                    if first is not None:
                        x,y=int(first[i]),int(counts[i])
                        if not (0<=x<length//16 and 0<y<=4096 and x%16==y%16==0):
                            continue
                        offset,span=x*16,min(y*16,max(0,length-x*16))
                    prior=previous[start+i]
                    # D3D11.1 emulation can ignore offsets-only changes to a
                    # still-bound pointer. Require an unambiguous rebind.
                    if first is not None and prior and prior[:2]==(ptr,born) and prior[3:]!=(offset,span):
                        continue
                    state[(stage,start+i)]=ptr,born,length,offset,span
            elif call==draw and name in ("Draw","DrawIndexed"):
                result={}
                for key,words in required.items():
                    if key not in state:
                        return None
                    ptr,born,length,offset,span=state[key]
                    if buffers.get(ptr)!=(born,length) or not words or max(words)+4>span:
                        return None
                    result[key]=(ptr,born,length,offset)
                return result
    return None


def recover_constants(required,bindings,plan,blob):
    read=byte_reader(plan,blob)
    result=[]
    for (stage,slot),words in sorted(required.items()):
        ptr,_,length,base=bindings[(stage,slot)]
        need(plan[ptr][0]==length)
        for offset,(vector,lane) in sorted(words.items()):
            value=int.from_bytes(read(ptr,base+offset,4),"little")
            result.append({"stage":stage,"slot":slot,"vector":vector,"lane":lane,"word":value})
    return result


def run(root,index,phase):
    phase[:]=["receipt"]
    root=root.resolve(strict=True)
    trace,exe=trace_inputs(root)
    with (root/"opening-draw-binding.private.json").open("rb") as f:
        data=f.read(4097)
    need(0<len(data)<=4096)
    receipt=json.loads(data)
    draw,context,shader_pass=(receipt[k] for k in ("draw_call","context","shader_pass"))
    phase[:]=["shader_words"]
    required=require_words(index,shader_pass)
    work=root/"opening-constant-buffers-private"
    work.mkdir()
    phase[:]=["binding_dump"]
    dump(trace,exe,work/"bindings.private.txt",CB_METHODS)
    phase[:]=["binding_parse"]
    with (work/"bindings.private.txt").open("rb") as f:
        bindings=constant_bindings(f.read(REPORT_MAX+1),draw,context,required)
    if bindings is None:
        print("Original Windows DXGI opening constants: phase=bindings constants_recovered=false azahar=false")
        return
    births={ptr:born for ptr,born,_,_ in bindings.values()}
    phase[:]=["write_dump"]
    dump(trace,exe,work/"writes.private.txt",METHODS,memcpy=True)
    phase[:]=["write_parse"]
    with (work/"writes.private.txt").open("rb") as f:
        plan=plan_writes(f.read(REPORT_MAX+1),draw,births)
    phase[:]=["blob_dump"]
    blob=load_blobs(trace,exe,work,plan)
    if blob is None:
        print("Original Windows DXGI opening constants: phase=write_history constants_recovered=false azahar=false")
        return
    phase[:]=["word_coverage"]
    words=recover_constants(required,bindings,plan,blob)
    (work/"constants.private.json").write_text(
        json.dumps({"draw_call":draw,"shader_pass":shader_pass,"words":words}),encoding="utf-8")
    print("Original Windows DXGI opening constants: phase=verified constants_recovered=true "
          f"vertex_words={sum(w['stage']=='VS' for w in words)} "
          f"pixel_words={sum(w['stage']=='PS' for w in words)} azahar=false")


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("private_dxbc_index",type=Path)
    args=parser.parse_args()
    phase=["start"]
    try:
        run(args.root,args.private_dxbc_index,phase)
    except (OSError,ValueError,TypeError,IndexError,KeyError,subprocess.SubprocessError):
        print(f"Original Windows DXGI opening constants: phase={phase[0]}_unverified constants_recovered=false azahar=false")
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
