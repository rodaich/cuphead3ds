"""Join private pre/post Unity RGBA readback to the exact marked opening draw."""
from argparse import ArgumentParser
from hashlib import sha256
from pathlib import Path
import re

from .cuphead_boot_noise_observation import opening_readback
from .cuphead_opening_trace import need, read_surface_identity
from .cuphead_opening_trace_ia_words import load


def bounded(path,cap):
    with path.open("rb") as f:
        data=f.read(cap+1)
    need(0<len(data)<=cap)
    return data


def receipt(records,name,cap):
    path=records/name
    need(path.with_name(name+".entered").is_file() and
         not any(path.with_name(name+tail).exists() for tail in (".duplicate",".refused")))
    return bounded(path,cap).replace(b"\r\n",b"\n")


def verify_prior(records,binding,marker,target,output=None):
    draw,p=binding["draw_call"],binding["shader_pass"]
    need(type(draw) is int and draw>0 and type(p) is int and 0<=p<3 and
         marker["shader_pass"]==p and marker["shader_candidates"]==[draw] and
         target["draw_call"]==draw and target["shader_pass"]==p)
    before=receipt(records,"opening-surfaces-before.private.txt",256)
    after=receipt(records,"opening-surfaces-after.private.txt",256)
    prior=receipt(records,"opening-prior.private.txt",512)
    ids,ref,end=prior.splitlines()
    need(end==b"end" and read_surface_identity(before,after)[0]==p and
         (ids+b"\nend\n")==before)
    meta=re.fullmatch(rb"prior ([1-9][0-9]{0,3}) ([1-9][0-9]{0,3}) ([0-9a-f]{64})",ref)
    need(meta is not None)
    w,h=int(meta[1]),int(meta[2])
    need(w<=4096 and h<=4096 and w*h<=4194304 and
         target["destination"]["width"]==w and target["destination"]["height"]==h and
         target["destination"]["samples"]==1 and target["destination"]["mip"]==0)
    raw=bounded(records/"opening-prior.private.rgba",4*w*h)
    need(len(raw)==4*w*h and sha256(raw).hexdigest().encode()==meta[3])
    blit=receipt(records,"opening-material-blit.private.txt",512)
    lines=blit.splitlines()
    need(lines[0].split()[3]==str(p).encode("ascii") and
         tuple(map(int,lines[2].split()[1:3]))==(w,h))
    need(tuple(map(int,lines[1].split()[1:3]))==(target["source"]["width"],target["source"]["height"]) and
         target["source"]["samples"]==1 and target["source"]["mip"]==0)
    opening_readback(records,blit) # authenticates original source and post-draw bytes
    post=bounded(records/"opening-destination.private.rgba",4*w*h)
    if output is None:
        return raw!=post
    need(output["draw_call"]==draw and output["shader_pass"]==p)
    mask=output.get("desc",{}).get("write_mask")
    need(type(mask) is int and 0<=mask<=15)
    # Check preservation in Unity's converted RGBA32 domain only.
    unchanged=all(raw[i::4]==post[i::4] for i in range(4) if not (mask&(1<<i)))
    return raw!=post,unchanged


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    a=parser.parse_args()
    try:
        root=a.root.resolve(strict=True)
        changed,unchanged=verify_prior(root/"receipts",load(root/"opening-draw-binding.private.json",4096),
                             load(root/"opening-marker-window.private.json",4096),
                             load(root/"opening-target-state.private.json",65536),
                             load(root/"opening-output-state.private.json",65536))
    except (OSError,ValueError,KeyError,TypeError,IndexError):
        print("Original Windows DXGI opening pixel reference: phase=unverified azahar=false")
        return 1
    print("Original Windows DXGI opening pixel reference: phase=verified format=unity_rgba32 "
          f"destination_changed={str(changed).lower()} masked_channels_preserved={str(unchanged).lower()} native_comparison=false azahar=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
