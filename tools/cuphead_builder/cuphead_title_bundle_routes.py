"""Resolve original typed title bundles with the verified Windows edition route."""
from contextlib import contextmanager
import json
import re
from hashlib import sha256
from pathlib import Path,PurePosixPath

from .cuphead_collision_layout import blob,identity,rows,table_name,type_name
from .cuphead_start_font_sources import resolve
from .cuphead_bundle_texture_payload import _stamp,MAX_BUNDLE_FILE,read_payload_bundle
from .cuphead_stage_forest_binding import exclusive_write
from .cuphead_transform_list_proof import at,exact_body

BUNDLES=(
    (0x06000b68,"GetSpriteAtlasBundleName",0x04001500,"82eb6cc88370d35878924819e3009e95d625d397627385dcd380dacc204f1d02"),
    (0x06000b69,"GetMusicBundleName",0x04001501,"024eecdc9acb896e19e0d86f3da458e3fd75b2f65d80d5275f579ae62bb0b3d5"),
)
CCTOR=0x06000b6d
BLOCKS=((0x06000b5c,"LoadSpriteAtlas","000212450e15125d01128085",0x04001506,0x06000b68,
         "f76c6a35e69fdb4f989bc0cc5e20127cc4fd5a50dcaa6eff7924a26d8becff72"),
        (0x06000b5d,"LoadMusic","000212450e15125d01128121",0x04001507,0x06000b69,
         "d412c097fa8db888334403434a476da869cf57a38790ae124d8103dd4eaaa870"))
LOC=0x06000b93
BUNDLE_MOVE=0x06005aa0
DLC_STREAMING_ASSETS=object()
SAFE_NAME=re.compile(r"[A-Za-z0-9_]{1,160}",re.ASCII)


ROUTE_PHASES=frozenset({
    "bundle_namespace","bundle_manifest","bundle_container_key","bundle_preload_span","bundle_pointer",
    "bundle_typed_object","bundle_root","bundle_catalog_row","bundle_dlc_route","bundle_filename",
    "bundle_route_alias","bundle_file","bundle_budget","bundle_decode","bundle_changed",
})


class RouteError(ValueError):
    pass


def need(ok,phase=None):
    if not ok:
        if phase in ROUTE_PHASES:
            raise RouteError(phase)
        raise ValueError("title_bundle_route_unverified")


@contextmanager
def route_phase(phase):
    try:
        yield
    except RouteError:
        raise
    except (ValueError,KeyError,TypeError,AttributeError,OSError,IndexError,RuntimeError,ImportError):
        raise RouteError(phase) from None


def body(md,methods,token,owner,name,sig,expected,edges,branches=None):
    code,_=exact_body(md.game,methods,owner,token&0xffffff,name,sig,edges=edges,branches=branches)
    need(sha256(b"".join(i.get_bytes() for i in code)).hexdigest()==expected)
    raw=at(md.game.net.mdtables,"MethodDef",token&0xffffff)
    need(raw.Flags.mdStatic==(token not in (LOC,BUNDLE_MOVE)) and raw.ImplFlags.miManaged and raw.ImplFlags.miIL)
    return code


def linked_clr_type(md,ref,module):
    # Metadata.resolve_ref is deliberately Unity-only. CLR types need an
    # independent exact signed AssemblyRef/Assembly match, not a scope bypass.
    scope=ref.ResolutionScope
    need(module in ("mscorlib","System.Core") and table_name(scope)=="AssemblyRef" and
         str(scope.row.Name)==module and identity(scope.row)[-1]==bytes.fromhex("b77a5c561934e089"))
    path=md.directory/(module+".dll")
    need(path.is_file() and not path.is_symlink())
    tables=md.load(path).net.mdtables
    definitions=rows(tables,"Assembly")
    need(len(definitions)==1 and identity(definitions[0])==identity(scope.row))
    found=[r for r in rows(tables,"TypeDef") if type_name(r)==type_name(ref)]
    need(len(found)==1)
    return found[0]


def linked_method(md,t,rid,owner,name,sig,module):
    m=at(t,"MemberRef",rid)
    need(str(m.Name)==name and blob(m.Signature).hex()==sig and
         table_name(m.Class)=="TypeRef" and type_name(m.Class.row)==owner)
    if module=="mscorlib":
        target=linked_clr_type(md,m.Class.row,module)
    else:
        _,target,actual=md.resolve_ref(t,m.Class.row)
        need(actual==module)
    candidates=[e.row for e in target.MethodList if str(e.row.Name)==name and blob(e.row.Signature).hex()==sig]
    if module=="mscorlib" or owner=="UnityEngine.Application":
        # Primitive signatures do not depend on module-specific type indices.
        need(len(candidates)==1 and bool(candidates[0].Flags.mdStatic)==sig.startswith("00"))
    else:
        # Engine return-reference coded indices are module-local, so verify
        # the raw MemberRef signature and exact engine type, not number equality.
        need(any(str(e.row.Name)==name and e.row.Flags.mdStatic for e in target.MethodList))


def prove_dlc_streaming_assets(md,methods):
    """The original edition routes DLC to the same directory, not the same state.

    This is a private builder filesystem decision only. Do not infer installed
    DLC, entitlement, campaign availability, or SDK initialization from it.
    """
    t=md.game.net.mdtables
    need(type_name(at(t,"TypeDef",0x9b6))=="DLCManager")
    for token,name,sig,locals_,fingerprint,edges in (
        (0x06003a4d,"AssetBundlePath","00000e","07010e",
         "3c76d38915755ef618927060dfc7226728b5cdda7361e051e1ad8e5a3788b23a",{3:0x06003a5d}),
        (0x06003a5d,"assetBundlePath","000101100e","",
         "af6be287078bf61d7ddf5d3d71a9d1cefa5f606c516e30773a1d95a49edd1a37",{1:0x0a00052f}),
        (0x06003a4e,"UsesAlternateBundleLoadingMechanism","000002","070102",
         "487f54064e893e2488af88c3b26826a1f93def2bf4f6180cf56ec9daf712cd01",{3:0x06003a5e}),
        (0x06003a5e,"usesAlternateBundleLoadingMechanism","0001011002","",
         "e75bf468f90e7e25ab30c6b55fa7fd2f478cfc4fa024949ee3263e84ae22bffd",{}),
        (0x06003a50,"UnloadBundlesImmediately","000002","070102",
         "ec40fb46f7680c385fb619a6189e1bdaedcd9b599134a0cc0af0ece9338ff2b0",{3:0x06003a5f}),
        (0x06003a5f,"unloadBundlesImmediately","0001011002","",
         "e75bf468f90e7e25ab30c6b55fa7fd2f478cfc4fa024949ee3263e84ae22bffd",{}),
    ):
        body(md,methods,token,0x9b6,name,sig,fingerprint,edges)
        need((methods[token].get("local_signature_hex") or "")==locals_)
    linked_method(md,t,0x52f,"UnityEngine.Application","get_streamingAssetsPath","00000e",
                  "UnityEngine.CoreModule")
    return DLC_STREAMING_ASSETS


def prove(md,methods):
    t=md.game.net.mdtables
    for tok,name,field,digest in BUNDLES:
        body(md,methods,tok,0x3a1,name,"00010e0e",digest,{0:field,2:0x0a00051e,3:0x0a00019f})
    for tok,name,sig,location,bundle,digest in BLOCKS:
        body(md,methods,tok,0x3a1,name,sig,digest,{2:0x04001505,3:location,4:LOC,6:0x0a00051d,11:bundle},
             {7:10})
    body(md,methods,LOC,0x3a9,"get_dlcAssets","200015123d010e",
         "5fe036427a13b91d1a4203f9197fab31835db384b57b0f7d14ad96734f886551",
         {1:0x04001521,5:0x04001520,6:0x0a0005a3,7:0x04001521,9:0x04001521},{2:8})
    body(md,methods,0x06000b67,0x3a1,"getBasePath","00010e118e88",
         "57f52d723485620b484d74d7eeb2e3511be920e8eabd65061c9a2ecfc1aca510",
         {3:0x06003a4d,5:0x0a00052f},{2:5})
    path=body(md,methods,BUNDLE_MOVE,0xe6b,"MoveNext","200002",
              "3bdba59baa210977177da6ccc7577e132eb58b485d2a53a9dcf72fc7653753ae",
              {16:0x06000b67,22:0x0a00051f,29:0x0a00051f,35:0x06003a4e,62:0x0a000532},
              {34:59,36:59})
    literal=path[21].operand.value
    need(path[21].opcode.name=="ldstr" and literal>>24==0x70 and
         getattr(md.game.net.user_strings.get(literal&0xffffff),"value",None)=="AssetBundles")
    for rid,owner,name,sig,module in (
        (0x51f,"System.IO.Path","Combine","00020e0e0e","mscorlib"),
        (0x52f,"UnityEngine.Application","get_streamingAssetsPath","00000e","UnityEngine.CoreModule"),
        (0x532,"UnityEngine.AssetBundle","LoadFromFileAsync","000112835d0e","UnityEngine.CoreModule"),
        (0x51e,"System.String","ToLowerInvariant","20000e","mscorlib"),
        (0x19f,"System.String","Concat","00020e0e0e","mscorlib"),
    ):
        linked_method(md,t,rid,owner,name,sig,module)
    for rid,name,sig in ((0x51d,"Contains","2001021300"),(0x5a3,".ctor","20010115128299011300")):
        # Exact raw body fingerprints prove the call sites. Resolve the
        # constructed type by its exact generic representation.
        m=at(t,"MemberRef",rid)
        need(str(m.Name)==name and table_name(m.Class)=="TypeSpec" and
             blob(m.Class.row.Signature).hex()=="15123d010e")
        need(blob(m.Signature).hex()==sig)
    h=at(t,"TypeRef",0x3d>>2)
    need(type_name(h)=="System.Collections.Generic.HashSet`1")
    hset=linked_clr_type(md,h,"System.Core")
    need(sum(str(e.row.Name)=="Contains" and blob(e.row.Signature).hex()=="2001021300" and
             not e.row.Flags.mdStatic for e in hset.MethodList)==1)
    for rid,element,mod in ((0x21,"UnityEngine.U2D.SpriteAtlas","UnityEngine.CoreModule"),
                            (0x48,"UnityEngine.AudioClip","UnityEngine.AudioModule")):
        ref=at(t,"TypeRef",rid)
        _,loaded,module=md.resolve_ref(t,ref)
        need(type_name(ref)==type_name(loaded)==element and module==mod)
    owner=at(t,"TypeDef",0x3a1)
    need(type_name(owner)=="AssetBundleLoader")
    code=body(md,methods,CCTOR,0x3a1,".cctor","000001",
              "2ebdb845120a917c79570caf8b66b5c6c5232dafa328a70c5a46a2a5c13f4286",
              {1:0x04001500,3:0x04001501,5:0x04001502,7:0x04001503,9:0x04001504})
    out=[]
    for i in (0,2):
        inst=code[i]
        tok=inst.operand.value
        need(inst.opcode.name=="ldstr" and tok>>24==0x70)
        value=getattr(md.game.net.user_strings.get(tok&0xffffff),"value",None)
        need(type(value) is str and SAFE_NAME.fullmatch(value))
        out.append(value)
    return tuple(out)


def stem(prefix,asset):
    need(type(prefix) is str and SAFE_NAME.fullmatch(prefix) and
         type(asset) is str and SAFE_NAME.fullmatch(asset))
    # Original ToLowerInvariant on the accepted ASCII subset. Never use
    # locale-sensitive arbitrary Unicode folding or substitute a file path.
    return prefix+asset.lower()


def object_for(members,name,kind):
    need(type(members) is dict and 0<len(members)<=128 and
         sum(len(file.objects) for file in members.values())<=65536,"bundle_namespace")
    candidates=set()
    manifests=0
    for cab,member in members.items():
        for obj in member.objects.values():
            if obj.type.name!="AssetBundle":
                continue
            manifests+=1
            public=obj.read()
            need(obj.assets_file is member and not getattr(public,"m_IsStreamedSceneAssetBundle",False),"bundle_manifest")
            entries=public.m_Container
            preload=public.m_PreloadTable
            need(isinstance(entries,list) and 0<len(entries)<=32768 and len(preload)<=65536,"bundle_manifest")
            for key,item in entries:
                need(type(key) is str and key.isascii() and "\\" not in key and
                     ":" not in key and not key.startswith("/") and
                     all(p not in ("",".","..") for p in key.split("/")),"bundle_container_key")
                p=PurePosixPath(key)
                if not (p.stem.lower()==name.lower() or key.lower()==name.lower()):
                    continue
                lo,n=item.preloadIndex,item.preloadSize
                need(type(lo) is int and type(n) is int and 0<=lo<=len(preload) and 0<=n<=len(preload)-lo,"bundle_preload_span")
                with route_phase("bundle_pointer"):
                    target,reader=resolve(item.asset,cab,members)
                if reader.type.name==kind:
                    candidates.add((target,reader.path_id))
    need(manifests==1,"bundle_manifest")
    need(len(candidates)==1,"bundle_typed_object")
    return next(iter(candidates))


def emit_native(banks, *, pcm_companion=False):
    """Compile only the rows produced by original manifest and digest proof."""
    out=['#include "cuphead_title_bundle_catalog.h"']
    defs=[]
    need(len(banks)==2,"bundle_catalog_row")
    for idx,(bank,tag,kind) in enumerate(zip(banks,(0x020003b2,0x020003af),
                                             ("SpriteAtlas","AudioClip"),strict=True)):
        rows=bank["rows"]
        need(bank["loader"]==tag and len(rows)<=2048,"bundle_catalog_row")
        items=[]
        for ordinal,r in enumerate(rows):
            need(r["kind"]==kind and SAFE_NAME.fullmatch(r["key"]) and
                 re.fullmatch(r"[A-Za-z0-9_]{1,320}",r["bundle"]) and
                 re.fullmatch(r"[A-Za-z0-9_-]{1,160}",r["cab"]) and
                 type(r["path_id"]) is int and -(1<<63)<=r["path_id"]<1<<63 and r["path_id"] and
                 type(r["bytes"]) is int and 0<r["bytes"]<=MAX_BUNDLE_FILE and
                 type(r["location"]) is int and r["location"] in (0,1) and
                 re.fullmatch(r"[0-9a-f]{64}",r["sha256"]),"bundle_catalog_row")
            key=f"k{idx}_{ordinal}"
            out.append(f"static const uint16_t {key}[]={{"+",".join(str(ord(x)) for x in r["key"])+"};")
            digest="{"+",".join(str(x) for x in bytes.fromhex(r["sha256"]))+"}"
            pid=f"UINT64_C({r['path_id'] & ((1<<64)-1)})"
            items.append("{"+",".join((key,json.dumps(r["bundle"]),json.dumps(r["cab"]),pid,
                str(len(r["key"])),str(r["bytes"]),str(r["location"]),digest))+"}")
        if items:
            out.append(f"static const CupTitleBundleRow bank{idx}[]={{"+",\n".join(items)+"};")
        defs.append("{"+(f"bank{idx}" if rows else "0")+f",{tag}u,{len(rows)}u"+"}")
    symbol=("static const CupTitleBundleCatalog pcm_sources" if pcm_companion else
            "const CupTitleBundleCatalog cup_original_title_bundles")
    out.append(symbol+"={{"+",".join(defs)+"}};")
    return ("\n".join(out)+"\n").encode("ascii")


def prepare(root,prefixes,catalog,dlc_banks,output,*,native_output=None,dlc_source=None,loader=read_payload_bundle):
    root=Path(root)
    need(root.is_dir() and not root.is_symlink() and root.resolve(strict=True)==root and
         len(prefixes)==len(catalog)==len(dlc_banks)==2,"bundle_root")
    bank=[]
    unique={}
    consumed=0
    for prefix,(tag,entries),dlc,kind in zip(prefixes,catalog,dlc_banks,("SpriteAtlas","AudioClip"),strict=True):
        need(entries is None or type(entries) is tuple,"bundle_catalog_row")
        rows=[]
        for units in entries or ():
            key="".join(chr(word) for word in units)
            location=int(key in dlc)
            # Only this proven original edition can resolve both locations
            # under one directory. Preserve the original location in the row.
            need(not location or dlc_source is DLC_STREAMING_ASSETS,"bundle_dlc_route")
            with route_phase("bundle_filename"):
                filename=stem(prefix,key)
            path=root/filename
            reused=unique.get(filename)
            if reused is not None:
                need(reused["key"]==key and reused["kind"]==kind and reused["location"]==location,
                     "bundle_route_alias")
                rows.append(reused)
                continue
            need(path.is_file() and not path.is_symlink() and path.resolve(strict=True)==path,"bundle_file")
            st=path.stat(follow_symlinks=False)
            need(0<st.st_size<=MAX_BUNDLE_FILE and st.st_size<=(2<<30)-consumed,"bundle_budget")
            consumed+=st.st_size
            stamp=_stamp(st)
            digest=sha256()
            with path.open("rb") as fp:
                for chunk in iter(lambda:fp.read(1<<20),b""):
                    digest.update(chunk)
            with route_phase("bundle_decode"):
                cab,pid=loader(path,stamp,lambda members,_:object_for(members,key,kind))
            need(_stamp(path.stat(follow_symlinks=False))==stamp,"bundle_changed")
            again=sha256()
            with path.open("rb") as fp:
                for chunk in iter(lambda:fp.read(1<<20),b""):
                    again.update(chunk)
            need(again.digest()==digest.digest() and _stamp(path.stat(follow_symlinks=False))==stamp,"bundle_changed")
            row=dict(key=key,bundle=filename,kind=kind,location=location,cab=cab,path_id=pid,bytes=st.st_size,sha256=digest.hexdigest())
            unique[filename]=row
            rows.append(row)
        bank.append(dict(loader=tag,rows=rows))
    native=emit_native(bank) if native_output is not None else None
    exclusive_write(output,json.dumps(dict(schema="cuphead-original-title-bundles-v3",banks=bank),
                                       ensure_ascii=True).encode("ascii")+b"\n")
    if native is not None:
        exclusive_write(native_output,native)
    return tuple(len(x["rows"]) for x in bank)
