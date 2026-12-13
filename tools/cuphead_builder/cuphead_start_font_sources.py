"""Bind the original startup font requests to physical UnityFS container entries.

This reports asset identity and source coverage, not the runtime order of
AssetBundle.LoadAllAssets, glyph extraction, or native text rendering.
"""
import argparse
from collections import Counter
from hashlib import sha256
import json
import re
from pathlib import Path,PurePosixPath
import stat
import struct

from .cuphead_arm11_aot import read_methods
from .cuphead_bundle_texture_payload import _stamp,read_payload_bundle,MAX_BUNDLE_FILE
from .cuphead_collision_layout import Metadata
from .cuphead_original_boot_scene import file_sha
from .cuphead_stage_forest_binding import exclusive_write
from .cuphead_stage_index import data_directory
from .cuphead_start_font_dispatch_arm import prove


class FontSourceError(ValueError):
    """Fixed reason label safe for the original source job."""


def check(ok,label):
    if not ok:
        raise FontSourceError(label)


def asset_path(value):
    check(type(value) is str and 0<len(value)<=512 and value.isascii() and value.isprintable() and
          not any(c in value for c in "\\:\0") and
          all(p not in ("",".","..") for p in value.split("/")),"font_container_name")
    return PurePosixPath(value.casefold())


def file_member(path,origin,members):
    """Do not use a UnityPy environment-wide name search for PPtrs."""
    check(type(path) is str and 0<len(path)<=384 and path.isascii(),"font_external_pointer")
    if path.startswith("archive:/"):
        parts=path[len("archive:/"):].split("/")
        check(len(parts)==2 and parts[0] in (origin,parts[1]),"font_external_pointer")
        candidate=parts[1]
    else:
        candidate=path
    check(re.fullmatch(r"[A-Za-z0-9_.-]{1,256}",candidate) and candidate in members,"font_external_pointer")
    return candidate


def resolve(ptr,origin,members):
    file_id=getattr(ptr,"m_FileID",None)
    pid=getattr(ptr,"m_PathID",None)
    check(type(file_id) is int and file_id>=0 and type(pid) is int and pid!=0 and
          -(1<<63)<=pid<(1<<63),"font_pointer")
    chosen=origin
    if file_id:
        external=members[origin].externals
        check(file_id<=len(external),"font_external_pointer")
        chosen=file_member(getattr(external[file_id-1],"path",None),origin,members)
    file=members[chosen]
    obj=file.objects.get(pid)
    check(obj is not None and obj.assets_file is file and obj.path_id==pid,"font_pointer")
    return chosen,obj


def describe_tmp(obj,cab,members):
    check(obj.type.name=="MonoBehaviour","font_tmp_script")
    body=obj.read()
    script_cab,script=resolve(body.m_Script,cab,members)
    check(script.type.name=="MonoScript","font_tmp_script")
    t=script.read()
    check((t.m_AssemblyName,t.m_Namespace,t.m_ClassName)==("Assembly-CSharp.dll","TMPro","TMP_FontAsset"),
          "font_tmp_script")
    return {"class":"TMP_FontAsset","script":[script_cab,script.path_id]}


def container_rows(members,*,typed_subassets=False):
    check(type(members) is dict and 0<len(members)<=128 and
          sum(len(f.objects) for f in members.values())<=65536,"font_container_scope")
    containers=[(cab,o) for cab,file in members.items() for o in file.objects.values() if o.type.name=="AssetBundle"]
    check(len(containers)==1,"font_container_scope")
    cab,obj=containers[0]
    check(obj.assets_file is members[cab],"font_container_scope")
    bundle=obj.read()
    check(not getattr(bundle,"m_IsStreamedSceneAssetBundle",False) and
          len(bundle.m_PreloadTable)<=65536 and 0<len(bundle.m_Container)<=256,"font_container_scope")
    seen=set()
    out=[]
    for name,info in bundle.m_Container:
        normalized=asset_path(name)
        check(typed_subassets or normalized not in seen,"font_container_duplicate")
        seen.add(normalized)
        begin,n=info.preloadIndex,info.preloadSize
        check(type(begin) is int and type(n) is int and 0<=begin<=len(bundle.m_PreloadTable) and
              0<=n<=len(bundle.m_PreloadTable)-begin,"font_preload_extent")
        out.append((normalized,info.asset,begin,n))
    return cab,out


def inspect(members,kind,filename):
    source,entries=container_rows(members,typed_subassets=kind==1)
    if kind==1:
        query=asset_path(filename)
        hits=[entry for entry in entries if query in (entry[0],PurePosixPath(entry[0].name),
                                                       PurePosixPath(entry[0].stem))]
        # A typed LoadAsset<Font> can share a container key with imported
        # dependencies. Resolve each row locally before filtering by class.
        # Names alone cannot distinguish the Font from its sub-assets.
        candidates=[]
        keys=set()
        for name,ptr,start,n in hits:
            cab,obj=resolve(ptr,source,members)
            key=(name,cab,obj.path_id,start,n)
            if obj.type.name=="Font" and key not in keys:
                candidates.append((name,ptr,start,n))
                keys.add(key)
        check(len(candidates)==1,"font_legacy_name")
    else:
        candidates=entries
    result=[]
    seen=set()
    for name,ptr,start,n in candidates:
        cab,obj=resolve(ptr,source,members)
        identity=(cab,obj.path_id)
        check(identity not in seen,"font_object_alias")
        seen.add(identity)
        row={"cab":cab,"path":obj.path_id,"preload":[start,n]}
        if kind==1:
            check(obj.type.name=="Font","font_legacy_class")
            row["class"]="Font"
        elif obj.type.name=="Material":
            row["class"]="Material"
        else:
            row.update(describe_tmp(obj,cab,members))
        result.append(row)
    check(kind==1 or sum(r["class"]=="TMP_FontAsset" for r in result)==1,"font_tmp_count")
    return result



MAX_FONT_BYTES=16<<20
MAX_FONT_BANK_BYTES=80<<20
SFNT_TAGS={b"\x00\x01\x00\x00",b"OTTO",b"true"}


def legacy_sfnt(data):
    """Verify an embedded standalone font's bounded table directory.

    Collections and Unity glyph-only fonts are not guessed as SFNT. This
    does not parse glyph bytecode or prove Unity text-rendering semantics.
    """
    check(type(data) in (bytes,list) and len(data)<=MAX_FONT_BYTES,"font_legacy_payload_bound")
    check(len(data)>=12,"font_legacy_payload_empty")
    try:
        raw=bytes(data)
    except (ValueError,TypeError,OverflowError):
        raise FontSourceError("font_legacy_payload_shape") from None
    check(raw[:4] in SFNT_TAGS,"font_legacy_payload_magic")
    count,=struct.unpack_from(">H",raw,4)
    base=12+16*count
    check(1<=count<=256 and base<=len(raw),"font_legacy_payload_directory")
    tables={}
    regions=[]
    for i in range(count):
        tag,_,offset,length=struct.unpack_from(">4sIII",raw,12+16*i)
        check(all(32<=v<=126 for v in tag),
              "font_legacy_payload_directory")
        check(tag not in tables and not (offset&3) and base<=offset<=len(raw) and length<=len(raw)-offset,
              "font_legacy_payload_directory")
        tables[tag]=length
        if length:
            regions.append((offset,offset+length))
    regions.sort()
    check(all(a[1]<=b[0] for a,b in zip(regions,regions[1:])) and tables.get(b"head",0)>=54 and
          tables.get(b"cmap",0)>=4 and tables.get(b"maxp",0)>=6,"font_legacy_payload_directory")
    check((raw[:4]==b"OTTO" and (tables.get(b"CFF ",0) or tables.get(b"CFF2",0))) or
          (raw[:4]!=b"OTTO" and tables.get(b"glyf",0) and tables.get(b"loca",0)),
          "font_legacy_payload_outlines")
    return raw


def capture_legacy_font(members,verified):
    cab,pid=verified["cab"],verified["path"]
    item=members[cab].objects[pid]
    check(item.type.name=="Font" and item.assets_file is members[cab],"font_legacy_class")
    return legacy_sfnt(getattr(item.read(),"m_FontData",None))

def verify_bank(root,routes,*,loader=read_payload_bundle,legacy_payloads=None):
    root=Path(root)
    check(root.is_dir() and not root.is_symlink(),"font_bank_root")
    root=root.resolve(strict=True)
    check(len(routes)==50 and [r[:2] for r in routes]==([(1,i) for i in range(1,21)]+
           [(2,i) for i in range(1,31)]) and len({r[2] for r in routes})==50,"font_bank_routes")
    rows=[]
    reasons=Counter()
    consumed=0
    packed=0
    for kind,ordinal,name,filename in routes:
        check(type(name) is str and re.fullmatch("[a-z0-9_]{1,160}",name),"font_bank_routes")
        row={"kind":kind,"ordinal":ordinal,"bundle":name}
        try:
            path=root/name
            check(path.is_file() and not path.is_symlink() and path.resolve(strict=True)==path,"font_bundle_missing")
            st=path.stat(follow_symlinks=False)
            check(stat.S_ISREG(st.st_mode) and 0<st.st_size<=MAX_BUNDLE_FILE,"font_bundle_extent")
            check(st.st_size<=(2<<30)-consumed,"font_bank_budget")
            consumed+=st.st_size
            stamp=_stamp(st)
            digest=file_sha(path)
            payload=None
            def visit(members,_):
                nonlocal payload
                objects=inspect(members,kind,filename)
                if kind==1 and legacy_payloads is not None:
                    try:
                        payload=capture_legacy_font(members,objects[0])
                        check(len(payload)<=MAX_FONT_BANK_BYTES-packed,"font_legacy_payload_bound")
                    except FontSourceError as exc:
                        row["payload_blocked"]=str(exc)
                        payload=None
                    except (ValueError,TypeError,OSError,KeyError,IndexError,AttributeError,RuntimeError,EOFError):
                        row["payload_blocked"]="font_legacy_payload_unverified"
                return objects
            row["objects"]=loader(path,stamp,visit)
            check(_stamp(path.stat(follow_symlinks=False))==stamp and file_sha(path)==digest and
                  _stamp(path.stat(follow_symlinks=False))==stamp,"font_bundle_changed")
            row["sha256"]=digest
            if payload is not None:
                row["legacy_payload"]={"file":f"font-{ordinal:02d}.sfnt","bytes":len(payload),
                                       "sha256":sha256(payload).hexdigest()}
                legacy_payloads[ordinal]=payload
                packed+=len(payload)
        except FontSourceError as exc:
            reasons[str(exc)]+=1
            row={"kind":kind,"ordinal":ordinal,"bundle":name,"blocked":str(exc)}
        except (ValueError,TypeError,OSError,KeyError,IndexError,AttributeError,RuntimeError,EOFError):
            reasons["font_bundle_unverified"]+=1
            row={"kind":kind,"ordinal":ordinal,"bundle":name,"blocked":"font_bundle_unverified"}
        rows.append(row)
    return rows,reasons



def legacy_catalog(rows,routes):
    """Emit only a full bank's separately compiled names/lengths/digests."""
    check(len(rows)==len(routes)==50,"font_legacy_catalog_scope")
    definitions=['#include "cuphead_legacy_font_payload.h"']
    records=[]
    def vector(values):
        return "{"+",".join(f"0x{x:02x}u" for x in values)+"}"
    for i,(row,route) in enumerate(zip(rows[:20],routes[:20]),1):
        kind,ordinal,bundle,asset=route
        data=row.get("legacy_payload",{})
        check((kind,ordinal)==(1,i) and (row["kind"],row["ordinal"],row["bundle"])==(kind,ordinal,bundle)
              and type(asset) is str and 0<len(asset)<=512 and asset.isascii() and asset.isprintable()
              and re.fullmatch(r"[a-z0-9_]{1,160}",bundle)
              and data.get("file")==f"font-{i:02d}.sfnt"
              and type(data.get("bytes")) is int and 12<=data["bytes"]<=MAX_FONT_BYTES
              and re.fullmatch(r"[a-f0-9]{64}",data.get("sha256","")),"font_legacy_catalog_scope")
        definitions.extend([f"static const uint16_t bundle{i}[]={vector(map(ord,bundle))};",
                            f"static const uint16_t asset{i}[]={vector(map(ord,asset))};"])
        digest=vector(bytes.fromhex(data["sha256"]))
        records.append(f"    {{{data['bytes']}u,{len(bundle)}u,{len(asset)}u,bundle{i},asset{i},{digest}}},")
    return ("\n".join([*definitions,"const CupLegacyFontRow cup_original_legacy_fonts[CUP_LEGACY_FONT_COUNT]={",
                       *records,"};",""])).encode("ascii")

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("installation",type=Path)
    p.add_argument("methods",type=Path)
    p.add_argument("private_output",type=Path)
    p.add_argument("--private-legacy-payload",type=Path)
    args=p.parse_args(argv)
    try:
        data=data_directory(args.installation)
        managed=data/"Managed"/"Assembly-CSharp.dll"
        md=Metadata(managed)
        try:
            routes=prove(md,read_methods(args.methods,"Assembly-CSharp.dll"),file_sha(managed))
        finally:
            md.close()
        blobs={} if args.private_legacy_payload else None
        rows,reasons=verify_bank(data/"StreamingAssets"/"AssetBundles",routes,legacy_payloads=blobs)
        if blobs is not None:
            args.private_legacy_payload.mkdir(mode=0o700)
            for ordinal,raw in blobs.items():
                exclusive_write(args.private_legacy_payload/f"font-{ordinal:02d}.sfnt",raw)
            if len(blobs)==20:
                exclusive_write(args.private_legacy_payload/"legacy-font-catalog.c",legacy_catalog(rows,routes))
        private={"schema":"boot-font-source-v1","raw_order_is_not_runtime_order":True,"rows":rows}
        exclusive_write(args.private_output,json.dumps(private,separators=(",",":")).encode("ascii"))
    except (ValueError,TypeError,OSError,KeyError,IndexError,AttributeError,RuntimeError):
        print("Original first Start font sources: phase=unverified runtime_order=false")
        return 1
    legacy=sum(r["kind"]==1 and "objects" in r for r in rows)
    tmp=sum(r["kind"]==2 and "objects" in r for r in rows)
    blockers=",".join(f"{k}:{v}" for k,v in sorted(reasons.items())) or "none"
    print(f"Original first Start font sources: legacy={legacy}/20 tmp={tmp}/30 "
          f"blockers={blockers} runtime_order=false rendering=false")
    if blobs is not None:
        payload_gaps=Counter(r["payload_blocked"] for r in rows if "payload_blocked" in r)
        report=",".join(f"{k}:{v}" for k,v in sorted(payload_gaps.items())) or "none"
        print(f"Original legacy font payload: verified_sfnt={len(blobs)}/20 blockers={report} rendering=false")
    return int(bool(reasons))


if __name__=="__main__":
    raise SystemExit(main())
