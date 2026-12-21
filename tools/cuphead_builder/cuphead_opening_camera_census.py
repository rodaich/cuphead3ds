"""Validate the first original D3D11 opening Blit camera census privately."""
import argparse
from pathlib import Path
import re

from .cuphead_boot_noise_observation import opening_blit_phase
from .cuphead_opening_trace_prior import receipt

NAME="opening-camera-census.private.txt"
HEADER=b"cuphead-opening-camera-census-v1"
HEADER_WITH_CAMERA_WORDS=b"cuphead-opening-camera-census-v2"
HEADER_WITH_RENDER_HAZARDS=b"cuphead-opening-camera-census-v3"
MAX_BYTES=1024


def need(value):
    if not value:
        raise ValueError("opening_camera_census_unverified")


def signed_words(line,tag,count):
    fields=line.split(b" ")
    need(len(fields)==count+1 and fields[0]==tag and
         all(re.fullmatch(rb"-?[0-9]{1,10}",v) for v in fields[1:]))
    words=tuple(map(int,fields[1:]))
    need(all(-0x80000000<=v<=0x7fffffff for v in words))
    return words


def finite(words):
    return all((v&0x7f800000)!=0x7f800000 for v in words)


def parse_evidence(raw,blit):
    """Return aggregate observation plus private row-major binary32 words, if any."""
    need(len(raw)<=MAX_BYTES and opening_blit_phase(blit)[:2]==("opening_scene0","d3d11"))
    lines=raw.splitlines()
    need(len(lines) in (3,6,7) and lines[-1]==b"end")
    header=lines[0].split(b" ")
    need(len(header)==8 and header[0] in (HEADER,HEADER_WITH_CAMERA_WORDS,HEADER_WITH_RENDER_HAZARDS) and
         all(re.fullmatch(rb"[0-9]{1,10}",n) for n in header[1:]))
    frame,shader_pass,roots,sprites,enabled,others,canvases=map(int,header[1:])
    need(frame<=0x7fffffff and shader_pass in range(3) and
         shader_pass==int(blit.splitlines()[0].split()[3]) and roots<=1024 and
         enabled<=sprites and sprites+others+canvases<=4096)
    result={"roots":roots,"scene_sprites":sprites,"enabled_bound_sprites":enabled,
            "other_renderers":others,"canvases":canvases,"camera_current":False}
    camera=lines[1].split(b" ")
    if camera==[b"camera",b"0"]:
        need(len(lines)==3)
        return result,None
    has_hazards=header[0]==HEADER_WITH_RENDER_HAZARDS
    has_matrices=has_hazards or header[0]==HEADER_WITH_CAMERA_WORDS
    need(len(lines)==(7 if has_hazards else 6 if has_matrices else 3))
    need(len(camera)==16 and camera[:2]==[b"camera",b"1"] and
         all(re.fullmatch(rb"-?[0-9]{1,10}",n) for n in camera[2:]))
    same_scene,active,ortho,clear,display,target,*words=map(int,camera[2:])
    need(same_scene in (0,1) and active in (0,1) and ortho in (0,1) and
         clear in range(1,5) and display in range(8) and target in range(4) and
         all(-0x80000000<=v<=0x7fffffff and (v&0x7f800000)!=0x7f800000 for v in words))
    result.update(camera_current=True,camera_in_scene0=bool(same_scene),camera_enabled=bool(active),
                  orthographic=bool(ortho),clear_kind=("skybox","solid","depth","nothing")[clear-1],
                  target_kind=("display","source","destination","other")[target],
                  full_viewport=((words[0]&0x7fffffff)==(words[1]&0x7fffffff)==0 and
                                 words[2:4]==[0x3f800000,0x3f800000]))
    evidence=None
    if has_matrices:
        pix=signed_words(lines[2],b"pixels",5)
        view=signed_words(lines[3],b"view",16)
        projection=signed_words(lines[4],b"projection",16)
        need(finite(pix[:4]) and finite(view) and finite(projection))
        evidence={"frame":frame,"shader_pass":shader_pass,
                  "viewport":tuple(words[:4]),"background":tuple(words[4:]),
                  "pixel_rect":pix[:4],"culling_mask":pix[4],
                  "view":view,"projection":projection}
        result["camera_matrices_recorded"]=True
    if has_hazards:
        words=signed_words(lines[5],b"hazards",5)
        limits=(256,256,4096,16384,16384)
        need(all(0<=x<=limit for x,limit in zip(words,limits)) and words[0]+words[1]<=256)
        fields=("active_gui_layers","active_flare_layers","camera_command_buffers",
                "external_active_renderers","external_active_canvases")
        result.update(zip(fields,words))
        # These are Unity objects and configured buffers, not submitted draw
        # calls. Even a zero census is not renderer or native clear proof.
        evidence["render_hazards"]=dict(zip(fields,words))
    return result,evidence


def parse(raw,blit):
    return parse_evidence(raw,blit)[0]


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private_root",type=Path)
    args=p.parse_args(argv)
    records=args.private_root/"receipts"
    try:
        blit=receipt(records,"opening-material-blit.private.txt",512)
        raw=receipt(records,NAME,MAX_BYTES)
        result=parse(raw,blit)
    except (OSError,ValueError,UnicodeError,IndexError):
        print("Original opening camera census: unavailable scene_draw_verified=false")
        return 1
    public=" ".join(f"{k}={str(v).lower()}" for k,v in result.items())
    print(f"Original opening camera census: {public} scene_draw_verified=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
