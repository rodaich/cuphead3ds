"""Join an authenticated, privately observed Unity order to original CAB identities."""
import json
import re

from .cuphead_start_fx_source import read_exact_texture_bundle
from .cuphead_levels_private_data import exclusive_write

MAX_ROWS=4096
LIMIT=8*1024*1024
HEADER="cuphead-screen-fx-order-v1"
LABEL="start_fx_order_unverified"


def need(ok):
    if not ok:
        raise ValueError(LABEL)


def key(name,w,h,mips):
    need(type(name) is str and len(name)<=256 and all(type(n) is int for n in (w,h,mips))
         and 0<w<=32768 and 0<h<=32768 and 0<mips<=32)
    units=name.encode("utf-16-be","surrogatepass").hex()
    need(0<len(units)<=1024)
    return (units,w,h,mips)


def identities(serialized,unused_companion):
    result=[]
    for cab,file in serialized.items():
        for path_id,obj in file.objects.items():
            if obj.type.name!="Texture2D":
                continue
            need(type(cab) is str and 0<len(cab)<=256 and type(path_id) is int and path_id!=0)
            tex=obj.read()
            match=key(tex.m_Name,tex.m_Width,tex.m_Height,tex.m_MipCount)
            result.append((*match,cab,path_id))
            need(len(result)<=MAX_ROWS)
    return result


def parse_order(raw):
    need(type(raw) is bytes and 0<len(raw)<=LIMIT and raw.endswith(b"\n"))
    lines=raw.decode("ascii").splitlines()
    h=re.fullmatch(HEADER+r" ([1-9][0-9]{0,3})",lines[0]) if lines else None
    need(h is not None and lines[-1]=="end")
    count=int(h[1])
    need(count<=MAX_ROWS and len(lines)==count+2)
    rows=[]
    for i,line in enumerate(lines[1:-1]):
        m=re.fullmatch(r"T (0|[1-9][0-9]{0,3}) ([1-9][0-9]{0,4}) ([1-9][0-9]{0,4}) ([1-9][0-9]?) U([0-9a-f]{4,1024})",line)
        need(m is not None and len(m[5])%4==0 and int(m[1])==i)
        need(int(m[2])<=32768 and int(m[3])<=32768 and int(m[4])<=32)
        rows.append((m[5],int(m[2]),int(m[3]),int(m[4])))
    need(len(set(rows))==len(rows))
    return rows


def join_order(source,observed):
    need(type(source) is list and 0<len(source)<=MAX_ROWS and len(source)==len(observed))
    by_key={}
    seen=set()
    for r in source:
        need(type(r) in (list,tuple) and len(r)==6)
        match=tuple(r[:4])
        origin=tuple(r[4:])
        need(match not in by_key and origin not in seen and
             type(origin[0]) is str and 0<len(origin[0])<=256 and type(origin[1]) is int and origin[1]!=0)
        by_key[match]=origin
        seen.add(origin)
    need(len(set(observed))==len(observed) and set(observed)==set(by_key))
    return tuple(by_key[k] for k in observed)


def prepare(root,player,game,digest):
    rows=read_exact_texture_bundle(player,game,identities)
    need(0<len(rows)<=MAX_ROWS and len({tuple(row[:4]) for row in rows})==len(rows))
    private={"source_sha":digest,"textures":rows}
    exclusive_write(root/"screen-fx-source.private.json",json.dumps(private,separators=(",",":")).encode("ascii"))
    return len(rows)
