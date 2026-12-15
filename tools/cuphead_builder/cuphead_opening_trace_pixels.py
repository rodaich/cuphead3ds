"""Compare sparse original opening shader reference pixels with private Unity readback."""
from argparse import ArgumentParser
from decimal import Decimal, InvalidOperation
from hashlib import sha256
from math import floor
from pathlib import Path
import re

from .cuphead_opening_fragment_c import live_indices, output_indices, varying_words
from .cuphead_opening_trace import REPORT_MAX, need
from .cuphead_opening_trace_blocks import MAX_BYTES, footprint
from .cuphead_opening_trace_ia_words import load
from .cuphead_opening_trace_prior import bounded, receipt, verify_prior
from .cuphead_opening_trace_raster import raster_classes
from .cuphead_opening_trace_replay import fullscreen_quad, restore_plan
from .cuphead_opening_vertex_ir import evaluate_words, f32, f32_bits, from_bits

LINEAR8={"DXGI_FORMAT_R8G8B8A8_UNORM","DXGI_FORMAT_B8G8R8A8_UNORM","DXGI_FORMAT_B8G8R8X8_UNORM"}

def address(i,n,mode):
    if mode=="WRAP":
        return i%n
    if mode=="CLAMP":
        return min(max(i,0),n-1)
    need(mode=="MIRROR")
    i%=2*n
    return i if i<n else 2*n-1-i


def sampler_profile(state):
    m=re.fullmatch(r"D3D11_FILTER_MIN_MAG_MIP_(POINT|LINEAR)|"
                   r"D3D11_FILTER_MIN_MAG_(POINT|LINEAR)_MIP_(?:POINT|LINEAR)",state["filter"])
    need(m is not None and Decimal(state["min_lod"])<=0<=Decimal(state["max_lod"]))
    prefix="D3D11_TEXTURE_ADDRESS_"
    modes=[state[k].removeprefix(prefix) for k in ("u","v")]
    need(all(x in ("CLAMP","WRAP","MIRROR") for x in modes))
    return (m[1] or m[2]),*modes


def scaled_axis(u,n,mode,offset,subtexel_bits):
    if subtexel_bits:
        # D3D11.3 sections 3.2.4.1 and 7.18.5–8: reduce the repeating
        # coordinate first, then scale, offset for linear and snap.
        if mode=="WRAP":
            u=f32(u-floor(u))
        elif mode=="MIRROR":
            u=f32(u-2*floor(u/2))
        elif mode=="CLAMP":
            u=max(0.,min(1.,u))
    pos=f32(f32(u*n)-offset)
    if subtexel_bits:
        scale=1<<subtexel_bits
        pos=round(pos*scale)/scale
    return pos


def fetch(data,w,h,profile,u,v,*,subtexel_bits=0):
    kind,wrap_u,wrap_v=profile
    need(abs(u)<=65536 and abs(v)<=65536 and subtexel_bits in (0,8))
    def point(x,y):
        a=4*(address(y,h,wrap_v)*w+address(x,w,wrap_u))
        return tuple(f32(i/255) for i in data[a:a+4])
    offset=0. if kind=="POINT" else 0.5
    x=scaled_axis(u,w,wrap_u,offset,subtexel_bits)
    y=scaled_axis(v,h,wrap_v,offset,subtexel_bits)
    ix,iy=floor(x),floor(y)
    if kind=="POINT":
        return point(ix,iy)
    fx,fy=f32(x-ix),f32(y-iy)
    def mix(a,b,t):
        return f32(a+f32(f32(b-a)*t))
    return tuple(mix(mix(a,b,fx),mix(c,d,fx),fy) for a,b,c,d in
                 zip(point(ix,iy),point(ix+1,iy),point(ix,iy+1),point(ix+1,iy+1),strict=True))


def clip_corners(replay):
    rows,tri=replay["outputs"],replay["triangles"]
    need(fullscreen_quad(rows,tri))
    corners={}
    masks=[0,0]
    for i,j in enumerate(tri):
        x,y,_,w=map(from_bits,rows[j][:4])
        k=int(x==w)|(int(y==-w)<<1)
        corners[k]=rows[j][4:]
        masks[i//3]|=1<<k
    return [corners[k] for k in range(4)],sorted(masks)==[11,13]


def weights(diagonal,x,y,w,h):
    u,v=f32(f32(x+0.5)*f32(1/w)),f32(f32(y+0.5)*f32(1/h))
    if diagonal:
        return (f32(1-u),f32(u-v),0.,v) if u>=v else (f32(1-v),0.,f32(v-u),u)
    s=f32(u+v)
    return (f32(f32(1-u)-v),u,v,0.) if s<=1 else (0.,f32(1-v),f32(1-u),f32(s-1))


def compare(plan,replay,w,h,prior,post,sample,*,bottom_origin=True,cases=None):
    corners,diagonal=clip_corners(replay)
    roots=output_indices(plan)
    live=live_indices(plan,roots)
    lanes=varying_words(plan,live)
    need(all(len(c)==len(lanes) for c in corners))
    ckeys=sorted({tuple(op[1:]) for i,op in enumerate(plan["nodes"]) if i in live and op[0]=="constant"})
    constants={}
    for (slot,vec,lane),bits in zip(ckeys,replay["ps_words"],strict=True):
        constants.setdefault(slot,{}).setdefault(vec,{})[lane]=from_bits(bits)
    # Sample across the full original viewport; never rescale to a fixture.
    coords=sorted({(w*k//17,h*l//13) for k in (1,3,5,7,9,11,13,15) for l in (1,3,5,7,9,11)})
    sites=list(dict.fromkeys(op[1] for i,op in enumerate(plan["nodes"])
                             if i in live and op[0]=="sample_channel"))
    count=matched=near=max_error=0
    for x,y in coords:
        weight=weights(diagonal,x,y,w,h)
        inputs={}
        for i,(slot,_,lane) in enumerate(lanes):
            words=[c[i] for c in corners]
            f=from_bits(words[0])
            if len(set(words))>1:
                terms=[f32(from_bits(word)*t) for word,t in zip(words,weight,strict=True)]
                f=f32(f32(f32(terms[0]+terms[1])+terms[2])+terms[3])
            inputs.setdefault(slot,{})[lane]=f
        reads=[]
        def record(texture,sampler,u,v):
            result=sample(texture,sampler,u,v)
            site=sites[len(reads)]
            route=plan["sample_sites"][site]
            need((route["texture"],route["sampler"])==(texture,sampler))
            reads.append([site,texture,sampler,f32_bits(u),f32_bits(v),*map(f32_bits,result)])
            return result
        out=evaluate_words(plan,inputs,constants,sample=record if cases is not None else sample,live=live)
        # Unity ReadPixels starts at lower-left; D3D target origin is top-left.
        addr=4*((h-1-y if bottom_origin else y)*w+x)
        rgb=[round(max(0.,min(1.,from_bits(out[k])))*255) for k in roots[:3]]
        expect=post[addr:addr+4]
        error=max(abs(a-b) for a,b in zip(rgb,expect[:3],strict=True))
        need(prior[addr+3]==expect[3])
        matched+=error==0
        near+=error<=1
        max_error=max(max_error,error)
        count+=1
        if cases is not None:
            need(len(reads)==len(sites))
            cases.append(dict(samples=reads,inputs=[f32_bits(inputs[slot][lane]) for slot,_,lane in lanes],
                              words=[out[k] for k in roots],prior_alpha=prior[addr+3],win=list(expect)))
    return count,matched,near,max_error


def trial(root,set_phase,arm11=False):
    from PIL import Image
    records=root/"receipts"
    index=load(root/"opening-dxbc.private.json",REPORT_MAX)
    binding=load(root/"opening-draw-binding.private.json",4096)
    marker=load(root/"opening-marker-window.private.json",4096)
    target=load(root/"opening-target-state.private.json",65536)
    output=load(root/"opening-output-state.private.json",65536)
    raster=load(root/"opening-raster-state.private.json",65536)
    sampler=load(root/"opening-sampler-state.private.json",65536)
    views=load(root/"opening-sampled-views.private.json",65536)
    replay=load(root/"opening-vertex-replay.private.json",65536)
    work=root/"opening-blocks-private"
    material=load(work/"material.private.json",65536)
    need(all(x[k]==binding[k] for x in (raster,sampler,views,replay,material) for k in ("draw_call","shader_pass")))
    need(verify_prior(records,binding,marker,target,output)==(True,True))
    set_phase("draw_profile")
    desc=output["desc"]
    need(desc["write_mask"]==7 and not any(desc[x] for x in ("blend","logic","alpha_coverage")) and
         output["sample_mask"]&1 and target["viewport_matches_target"] and sampler["complete"] and views["complete"] and
         not (set(raster_classes(raster["rasterizer"]).split(","))-{"front_cw","front_ccw","multisample"}))
    set_phase("surface_encoding")
    src,dst=target["source"],target["destination"]
    pixfmt=receipt(records,"opening-material-blit.private.txt",512).splitlines()[1:3]
    need(all(v["format"] in LINEAR8 and v["samples"]==v["levels"]==1 for v in (src,dst)) and
         all(r.split()[5]==b"0" for r in pixfmt))
    source=bounded(records/"opening-source.private.rgba",4*src["width"]*src["height"])
    need(len(source)==4*src["width"]*src["height"] and source==source[:4]*(len(source)//4))
    if src["format"]=="DXGI_FORMAT_B8G8R8X8_UNORM":
        need(source[3]==255)
    source_value=tuple(f32(i/255) for i in source[:4])
    set_phase("block_encoding")
    source_slot=binding["source_slot"]
    mat_slot,=[int(slot) for slot in views["views"] if int(slot)!=source_slot]
    need(views["views"][str(source_slot)]["view"]==src and views["views"][str(mat_slot)]["view"]==material["view"])
    m=material["view"]
    row,nrows=footprint(m)
    raw=bounded(work/"material.private.blocks",MAX_BYTES)
    need(len(raw)==row*nrows and sha256(raw).hexdigest()==material["sha256"])
    codec={"DXGI_FORMAT_BC1_UNORM":1,"DXGI_FORMAT_BC2_UNORM":2,"DXGI_FORMAT_BC3_UNORM":3}.get(m["format"])
    need(codec is not None)
    pixels=Image.frombytes("RGBA",(m["width"],m["height"]),raw,"bcn",codec).tobytes()
    set_phase("sampler_profile")
    profiles={}
    for slot,row in views["views"].items():
        for sid in row["samplers"]:
            state=sampler["samplers"][str(sid)]
            profiles[int(slot),sid]=sampler_profile(state)
    def sampler(bits,flip):
        def sample(texture,sid,u,v):
            profile=profiles[texture,sid]
            if texture==source_slot:
                return source_value
            need(texture==mat_slot)
            return fetch(pixels,m["width"],m["height"],profile,u,f32(1.-v) if flip else v,
                         subtexel_bits=bits)
        return sample
    set_phase("pixel_compare")
    p=binding["shader_pass"]
    pixel,=index["pixel_plans"][p]
    need(pixel["phase"] is None)
    w,h=dst["width"],dst["height"]
    prior=bounded(records/"opening-prior.private.rgba",4*w*h)
    post=bounded(records/"opening-destination.private.rgba",4*w*h)
    plan=restore_plan(pixel["plan"])
    results={}
    # Do not use the best-fitting orientation to claim correctness. These
    # controlled variants isolate a discrepancy for a later raw readback.
    for name,bits,flip,bottom in (
        ("baseline",0,False,True),("d3d_min_precision",8,False,True),
        ("probe_target_origin",8,False,False),("probe_material_origin",8,True,True),
        ("probe_both_origins",8,True,False),
    ):
        results[name]=compare(plan,replay,w,h,prior,post,sampler(bits,flip),bottom_origin=bottom)
    native_result=None
    calibration=root/"opening-row-orientation.private.json"
    if calibration.is_file():
        orient=load(calibration,4096)
        need(all(orient[k]==binding[k] for k in ("draw_call","shader_pass")) and type(orient["target_top"]) is bool)
        cases=[] if arm11 else None
        scores=compare(plan,replay,w,h,prior,post,sampler(8,False),
                       bottom_origin=not orient["target_top"],cases=cases)
        results["gpu_calibrated_target"]=scores
        if arm11:
            from .cuphead_opening_trace_pixel_arm import verify
            set_phase("arm11_fragment")
            need(scores[0]==48 and scores[2]==48)
            verify(index,p,replay["ps_words"],cases,scores[1])
            native_result=scores
    elif arm11:
        set_phase("arm11_calibration")
        need(False)
    return results,native_result


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("--arm11",action="store_true")
    a=p.parse_args()
    phase="inputs"
    def mark(p):
        nonlocal phase
        phase=p
    try:
        results,native=trial(a.root.resolve(strict=True),mark,a.arm11)
    except (OSError,ValueError,TypeError,KeyError,IndexError,InvalidOperation,ImportError):
        kind="ARM11 sparse pixels" if a.arm11 else "sparse pixels"
        print(f"Original Windows DXGI opening {kind}: phase={phase}_unverified azahar=false")
        return 1
    n,exact,near,max_error=results.pop("baseline")
    print(f"Original Windows DXGI opening sparse pixels: phase=compared pixels={n} exact={exact} "
          f"within_one={near} max_rgb_error={max_error} arm11=false azahar=false")
    for model,(n,exact,near,max_error) in results.items():
        print(f"Original Windows DXGI opening pixel discrepancy: model={model} pixels={n} exact={exact} "
              f"within_one={near} max_rgb_error={max_error} diagnostic=true azahar=false")
    if native is not None:
        n,exact,near,max_error=native
        print(f"Original Windows DXGI opening ARM11 sparse pixels: phase=verified pixels={n} exact={exact} "
              f"within_one={near} max_rgb_error={max_error} samples=recorded gpu_draw=false azahar=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
