"""Authenticate original opening source/target view descriptors and sample counts."""
from argparse import ArgumentParser
from decimal import Decimal, InvalidOperation
import json
from pathlib import Path
import re

from .cuphead_opening_trace import CALL, MARKER_CREATES, PTR, REPORT_MAX, SUCCESS, THIS, VIEWS, live_opening_views, need
from .cuphead_opening_trace_ia_words import load

FORMAT=rb"(DXGI_FORMAT_[A-Z0-9_]{1,56})"
TEX=re.compile(rb", pDesc = &?\{Width = ([0-9]{1,6}), Height = ([0-9]{1,6}), MipLevels = ([0-9]{1,2}), "
               rb"ArraySize = ([0-9]{1,5}), Format = "+FORMAT+rb", SampleDesc = \{Count = ([0-9]{1,2}), "
               rb"Quality = ([0-9]{1,10}|0x[0-9a-fA-F]{1,8}|D3D11_(?:STANDARD|CENTER)_MULTISAMPLE_PATTERN)\},")
TEX_OUT=re.compile(rb", ppTexture2D1? = &("+PTR+rb")$")
VIEW=re.compile(rb", pResource = ("+PTR+rb"), pDesc = (NULL|&?\{.{1,512}\}),")
VIEW_DESC=re.compile(rb"&?\{Format = "+FORMAT+rb", ViewDimension = (D3D11_(?:SRV|RTV)_DIMENSION_TEXTURE2D(?:MS)?), "
                     rb"Texture2D(?:MS)? = \{(.{1,192})\}\}")
SRV_FIELDS=re.compile(rb"MostDetailedMip = ([0-9]{1,2}), MipLevels = ([0-9]{1,10}|-1|0xffffffff)(?:, PlaneSlice = (0))?")
RTV_FIELDS=re.compile(rb"MipSlice = ([0-9]{1,2})(?:, PlaneSlice = (0))?")
MS_FIELDS=re.compile(rb"UnusedField_NothingToDefine = [0-9]{1,10}")
SAFE_RGBA={"DXGI_FORMAT_R8G8B8A8_UNORM","DXGI_FORMAT_R8G8B8A8_UNORM_SRGB",
           "DXGI_FORMAT_B8G8R8A8_UNORM","DXGI_FORMAT_B8G8R8A8_UNORM_SRGB",
           "DXGI_FORMAT_B8G8R8X8_UNORM","DXGI_FORMAT_B8G8R8X8_UNORM_SRGB",
           "DXGI_FORMAT_R16G16B16A16_FLOAT","DXGI_FORMAT_R11G11B10_FLOAT",
           "DXGI_FORMAT_R10G10B10A2_UNORM"}


def resource_desc(args):
    m=TEX.search(args)
    if not m:
        return None
    w,h,mips,arrays=map(int,m.groups()[:4])
    samples=int(m[6])
    if not (0<w<=16384 and 0<h<=16384 and 0<=mips<=max(w,h).bit_length() and
            1<=arrays<=2048 and 1<=samples<=32 and (samples==1 or mips==1)):
        return None
    return dict(width=w,height=h,mips=mips or max(w,h).bit_length(),arrays=arrays,
                format=m[5].decode("ascii"),samples=samples,quality=m[7].decode("ascii"))


def default_format(fmt,role):
    return fmt in SAFE_RGBA or (role==0 and re.fullmatch(
        r"DXGI_FORMAT_(?:BC[1237]_UNORM(?:_SRGB)?|BC[45]_[US]NORM|BC6H_[US]F16)",fmt) is not None)


def typed_view(raw,tex,role):
    if tex["arrays"]!=1:
        return None
    ms=tex["samples"]!=1
    if raw==b"NULL":
        fmt=tex["format"]
        if not default_format(fmt,role):
            return None # not an unambiguous typed default
        mip=0
        count=tex["mips"] if role==0 else 1
    else:
        m=VIEW_DESC.fullmatch(raw)
        if not m:
            return None
        kind=b"SRV" if role==0 else b"RTV"
        if m[2]!=b"D3D11_"+kind+b"_DIMENSION_TEXTURE2D"+(b"MS" if ms else b""):
            return None
        fmt=m[1].decode("ascii")
        if fmt=="DXGI_FORMAT_UNKNOWN":
            fmt=tex["format"]
            if not default_format(fmt,role):
                return None
        if ms:
            if not MS_FIELDS.fullmatch(m[3]):
                return None
            mip,count=0,1
        elif role==0:
            fields=SRV_FIELDS.fullmatch(m[3])
            if not fields:
                return None
            mip=int(fields[1])
            count=tex["mips"]-mip if fields[2] in (b"4294967295",b"-1",b"0xffffffff") else int(fields[2])
        else:
            fields=RTV_FIELDS.fullmatch(m[3])
            if not fields:
                return None
            mip,count=int(fields[1]),1
    if not 0<=mip<tex["mips"] or not 0<count<=tex["mips"]-mip:
        return None
    return dict(format=fmt,mip=mip,levels=count,width=max(1,tex["width"]>>mip),
                height=max(1,tex["height"]>>mip),samples=tex["samples"],quality=tex["quality"])


def target_at_draw(data,binding,marker):
    draw,ctx,sview,dview,slot,num=(binding[k] for k in
                                  ("draw_call","context","input_view","output_view","source_slot","shader_pass"))
    lo,hi=marker["range"]
    src,dst=marker["source"],marker["destination"]
    need(marker["shader_candidates"]==[draw] and marker["shader_pass"]==num and sview!=dview)
    return typed_targets_at_draw(data,(lo,hi,src,dst,ctx),draw,slot,sview,dview)


def typed_targets_at_draw(data,window,draw,slot,sview,dview):
    need(sview!=dview and live_opening_views(data,window,draw,slot)==(True,sview,dview))
    src,dst=window[2:4]
    textures,views={},{}
    want={sview:(src,0),dview:(dst,1)}
    for line in data.splitlines():
        if not line.strip():
            continue
        row=CALL.fullmatch(line)
        need(row is not None)
        call,owner,method,args,ret=row.groups()
        n=int(call)
        if n>=draw:
            break
        name=method.decode("ascii")
        if name=="Release" and ret in (b"0",b"0x0"):
            obj=THIS.search(args)
            if obj:
                ptr=int(obj[1],16)
                textures.pop(ptr,None)
                views.pop(ptr,None)
        elif owner.startswith(b"ID3D11Device") and ret in SUCCESS:
            if name in MARKER_CREATES:
                m=TEX_OUT.search(args)
                if m and (ptr:=int(m[1],16)) in (src,dst):
                    textures[ptr]=(n,resource_desc(args))
            elif name in VIEWS:
                param,role=VIEWS[name]
                out=re.search(rb", "+param.encode()+rb" = &("+PTR+rb")$",args)
                if not out or (vp:=int(out[1],16)) not in want:
                    continue
                views.pop(vp,None)
                m=VIEW.search(args)
                if m and (rp:=int(m[1],16)) in textures and want[vp]==(rp,role):
                    born,tex=textures[rp]
                    views[vp]=(born,typed_view(m[2],tex,role) if tex else None)
    result=[]
    for vp in (sview,dview):
        rp,_=want[vp]
        item=views.get(vp)
        result.append(item[1] if item and rp in textures and textures[rp][0]==item[0] else None)
    return dict(source=result[0],destination=result[1])


def viewport_target(target,raster):
    vp=raster["viewports"]
    if not vp or len(vp)!=1 or not raster["rasterizer"]:
        return False
    p=vp[0]
    return all(Decimal(p[key])==value for key,value in
               (("x",0),("y",0),("width",target["width"]),("height",target["height"]),
                ("min_depth",0),("max_depth",1)))


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    a=p.parse_args()
    phase="inputs"
    try:
        root=a.root.resolve(strict=True)
        binding=load(root/"opening-draw-binding.private.json",4096)
        marker=load(root/"opening-marker-window.private.json",4096)
        phase="views"
        with (root/"opening-surface-views.private.txt").open("rb") as f:
            result=target_at_draw(f.read(REPORT_MAX+1),binding,marker)
        phase="raster"
        raster=load(root/"opening-raster-state.private.json",65536)
        need(all(binding[k]==raster[k] for k in ("draw_call","shader_pass")))
        source,dst=result["source"],result["destination"]
        vp=bool(dst and viewport_target(dst,raster))
        phase="output"
        with (root/"opening-target-state.private.json").open("x",encoding="utf-8") as f:
            json.dump(dict(draw_call=binding["draw_call"],shader_pass=binding["shader_pass"],
                           **result,viewport_matches_target=vp),f)
    except (OSError,ValueError,TypeError,KeyError,IndexError,InvalidOperation):
        print(f"Original Windows DXGI opening target: phase={phase}_unverified azahar=false")
        return 1
    # Sample counts are standard graphics state, not asset data.
    print(f"Original Windows DXGI opening target: phase={'verified' if source and dst else 'incomplete'} "
          f"source_samples={source['samples'] if source else 'unknown'} "
          f"target_samples={dst['samples'] if dst else 'unknown'} "
          f"viewport_matches={str(vp).lower()} azahar=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
