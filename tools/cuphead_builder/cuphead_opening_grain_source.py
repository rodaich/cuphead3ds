"""Bind the original grain MonoBehaviour's serialized fields to its CLR slots."""
from .cuphead_start_fx_initialize_arm import FX


def require(ok):
    if not ok:
        raise ValueError("opening_grain_source_layout")


def layout(storage):
    owner = "0x020003e2"
    require(storage["object_sizes"][owner] == 96)
    fields = tuple(f for f in storage["fields"].values() if f["owner_token"] == owner)
    def verified(name,sig,size,align):
        rows=[f for f in fields if f["symbol"]==FX+"::"+name]
        require(len(rows)==1 and rows[0]["signature_hex"]==sig)
        off=rows[0]["offset"]
        require(type(off) is int and 4<=off<=96-size and off%align==0)
        return off
    shader=verified("shader","0612809d",4,4)
    animated=verified("animated","0602",1,1)
    intensity=verified("intensity","060c",4,4)
    early=verified("earlyLoopPoint","0608",4,4)
    r,g,b=(verified(c,"06112d",8,4) for c in ("r","g","b"))
    slots=(intensity,early,r,r+4,g,g+4,b,b+4)
    require(len(set((*slots,shader,animated&~3)))==10)
    return shader,animated,slots


def emit(slots,authored,digest):
    shader,animated,words=slots
    values=(authored["intensity"],authored["early"]&0xffffffff,
            *(v for xy in authored["channels"] for v in xy))
    require(len(words)==len(values)==8 and len(digest)==32 and authored["animated"] in (0,1))
    def fmt(items):
        require(all(type(v) is int and 0<=v<=0xffffffff for v in items))
        return "{"+",".join(f"{v}u" for v in items)+"}"
    return ('#include "cuphead_opening_grain_source.h"\n'
            'const CupOpeningGrainSource cup_original_opening_grain_source={'+
            f'{shader}u,{animated}u,{fmt(words)},{authored["animated"]}u,{fmt(digest)},{fmt(values)}'+
            '};\n').encode("ascii")
