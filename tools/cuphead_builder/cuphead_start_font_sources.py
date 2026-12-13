"""Bind the original startup font requests to physical UnityFS container entries.

This reports asset identity and source coverage, not the runtime order of
AssetBundle.LoadAllAssets, glyph extraction, or native text rendering.
"""
import argparse
from collections import Counter
import json
import re
from pathlib import Path,PurePosixPath
import stat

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


def verify_bank(root,routes,*,loader=read_payload_bundle):
    root=Path(root)
    check(root.is_dir() and not root.is_symlink(),"font_bank_root")
    root=root.resolve(strict=True)
    check(len(routes)==50 and [r[:2] for r in routes]==([(1,i) for i in range(1,21)]+
           [(2,i) for i in range(1,31)]) and len({r[2] for r in routes})==50,"font_bank_routes")
    rows=[]
    reasons=Counter()
    consumed=0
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
            row["objects"]=loader(path,stamp,lambda members,_:inspect(members,kind,filename))
            check(_stamp(path.stat(follow_symlinks=False))==stamp and file_sha(path)==digest and
                  _stamp(path.stat(follow_symlinks=False))==stamp,"font_bundle_changed")
            row["sha256"]=digest
        except FontSourceError as exc:
            reasons[str(exc)]+=1
            row={"kind":kind,"ordinal":ordinal,"bundle":name,"blocked":str(exc)}
        except (ValueError,TypeError,OSError,KeyError,IndexError,AttributeError,RuntimeError,EOFError):
            reasons["font_bundle_unverified"]+=1
            row={"kind":kind,"ordinal":ordinal,"bundle":name,"blocked":"font_bundle_unverified"}
        rows.append(row)
    return rows,reasons


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("installation",type=Path)
    p.add_argument("methods",type=Path)
    p.add_argument("private_output",type=Path)
    args=p.parse_args(argv)
    try:
        data=data_directory(args.installation)
        managed=data/"Managed"/"Assembly-CSharp.dll"
        md=Metadata(managed)
        try:
            routes=prove(md,read_methods(args.methods,"Assembly-CSharp.dll"),file_sha(managed))
        finally:
            md.close()
        rows,reasons=verify_bank(data/"StreamingAssets"/"AssetBundles",routes)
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
    return int(bool(reasons))


if __name__=="__main__":
    raise SystemExit(main())
