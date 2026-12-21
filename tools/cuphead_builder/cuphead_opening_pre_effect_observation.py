"""Private paired stock Unity camera state, never permission for native scanout."""
import argparse
from pathlib import Path

from .cuphead_opening_camera_census import signed_words, finite, need
from .cuphead_opening_trace_prior import receipt

NAME="opening-pre-effect-camera.private.txt"
HEADER=b"cuphead-opening-pre-effect-camera-v1"
MAX_BYTES=4096


def parse(raw):
    need(0<len(raw)<=MAX_BYTES)
    lines=raw.splitlines()
    need(len(lines)==14 and lines[1]==b"before" and lines[7]==b"after" and lines[13]==b"end")
    frame,next_frame=signed_words(lines[0],HEADER,2)
    need(0<=frame<next_frame)
    def sample(idx):
        words=signed_words(lines[idx],b"camera",16)
        need(words[0] in range(1,5) and words[1] in range(8) and words[3] in (0,1) and finite(words[4:]))
        active=signed_words(lines[idx+1],b"active",2)
        haz=signed_words(lines[idx+2],b"hazards",5)
        need(all(0<=n<=16384 for n in active) and
             all(0<=v<=limit for v,limit in zip(haz,(256,256,4096,active[0],active[1]))) and
             haz[0]+haz[1]<=256)
        view=signed_words(lines[idx+3],b"view",16)
        proj=signed_words(lines[idx+4],b"projection",16)
        need(finite(view) and finite(proj))
        return words,active,haz,view,proj
    before,after=sample(2),sample(8)
    return ("changed" if before!=after else
            "hazards_observed" if any(before[1]+before[2]) else
            "stable_camera_state_only")


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("receipt",type=Path)
    args=p.parse_args(argv)
    phase="not_observed"
    if (args.receipt/NAME).exists():
        try:
            phase=parse(receipt(args.receipt,NAME,MAX_BYTES))
        except (ValueError,OSError):
            phase="unverified"
    print(f"Original Windows pre-effect camera: phase={phase}; gpu_proof=false; azahar=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
