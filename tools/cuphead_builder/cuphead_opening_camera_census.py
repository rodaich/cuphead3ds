"""Validate the first original D3D11 opening Blit camera census privately."""
import argparse
from pathlib import Path
import re

from .cuphead_boot_noise_observation import opening_blit_phase
from .cuphead_opening_trace_prior import receipt

NAME="opening-camera-census.private.txt"
HEADER=b"cuphead-opening-camera-census-v1"


def need(value):
    if not value:
        raise ValueError("opening_camera_census_unverified")


def parse(raw,blit):
    need(len(raw)<=512 and opening_blit_phase(blit)[:2]==("opening_scene0","d3d11"))
    lines=raw.splitlines()
    need(len(lines)==3 and lines[-1]==b"end")
    header=lines[0].split(b" ")
    need(len(header)==8 and header[0]==HEADER and
         all(re.fullmatch(rb"[0-9]{1,10}",n) for n in header[1:]))
    frame,shader_pass,roots,sprites,enabled,others,canvases=map(int,header[1:])
    need(frame<=0x7fffffff and shader_pass in range(3) and
         shader_pass==int(blit.splitlines()[0].split()[3]) and roots<=1024 and
         enabled<=sprites and sprites+others+canvases<=4096)
    result={"roots":roots,"scene_sprites":sprites,"enabled_bound_sprites":enabled,
            "other_renderers":others,"canvases":canvases,"camera_current":False}
    camera=lines[1].split(b" ")
    if camera==[b"camera",b"0"]:
        return result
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
    return result


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("private_root",type=Path)
    args=p.parse_args(argv)
    records=args.private_root/"receipts"
    try:
        blit=receipt(records,"opening-material-blit.private.txt",512)
        raw=receipt(records,NAME,512)
        result=parse(raw,blit)
    except (OSError,ValueError,UnicodeError,IndexError):
        print("Original opening camera census: unavailable scene_draw_verified=false")
        return 1
    public=" ".join(f"{k}={str(v).lower()}" for k,v in result.items())
    print(f"Original opening camera census: {public} scene_draw_verified=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
