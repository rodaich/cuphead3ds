"""Read original title preload names from the closed loaders' serialized databases."""
import argparse
import json
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path, PurePosixPath
from types import SimpleNamespace

from .cuphead_arm11_aot import read_methods
from .cuphead_collision_layout import Metadata,blob,rows,table_name,type_name
from .cuphead_dialoguer_resource import Resources
from .cuphead_original_boot_scene import file_sha
from .cuphead_script_schema import HEADER,VERSION,ManagedScriptSchemas
from .cuphead_strict_tree_bytes import exact_tree_bytes
from .cuphead_playerdata_layout import signed_mscorlib
from .cuphead_stage_graph import generate_script_payload,script_header
from .cuphead_stage_index import create_index,data_directory,select_scene
from .cuphead_stage_managed_storage import RawStorage
from .cuphead_start_preload_arm import verify_archive as verify_preload_archive
from .cuphead_stage_forest_binding import exclusive_write
from . import cuphead_title_bundle_routes as bundle_routes
from . import cuphead_title_audio_clip_type as audio_clip_type
from .cuphead_startup_prefab_source import bound_resource,lookup_boot_resource,resource_prefab
from .cuphead_transform_list_proof import GAME,at,exact_body

KINDS=((0x020003b2,"SpriteAtlasLoader"),(0x020003af,"MusicLoader"))
GETTER=0x06000ba9
GETTER_SIG="2000151225020e1d0e"
GETTER_BYTES="a6e026699bcfcc8541b9913138bbcdee459e99ba2c4779364609a7bc48d7f384"
GET_NAMES=0x06000b73
AWAKE=0x06000b70
AWAKE_BYTES="889a44f6a113ed6d522800223881ff136a9f29f20066e1e9256d1dc9b68fdfa4"
DICT="151225020e1d0e"
DB_FIELDS=(
    (0x1562,"INTERNAL_persistentAssetNames","061d0e"),
    (0x1563,"INTERNAL_persistentAssetNamesDLC","061d0e"),
    (0x1564,"INTERNAL_sceneAssetMappings","061d128ec4"),
    (0x1565,"_persistentAssets","0615123d010e"),
    (0x1566,"_persistentAssetsDLC","0615123d010e"),
    (0x1567,"_sceneAssetMappings","06"+DICT),
)
MAP_FIELDS=((0x1568,"sceneName","060e"),(0x1569,"assetNames","061d0e"))
DB_WIRE=object()
LOCATION_WIRE=object()
LOCATION_FIELDS=((0x1520,"dlcAssetNames","061d0e"),(0x1521,"_dlcAssets","0615123d010e"))


SOURCE_PHASES=frozenset({
    "resource_index", "startup_resource", "startup_forest", "source_stability", "audio_clip_metadata",
    "bundle_managed_route", "bundle_location_schema", "bundle_dlc_platform", "bundle_loader_scope", "bundle_objects",
    *(f"{bank}_location{suffix}" for bank in ("atlas","music") for suffix in (
        "_script","_payload","_pointer","_names","_local_header","_local_extent")),
    *(f"{bank}_{step}" for bank in ("atlas","music") for step in (
        "singleton_site", "loader_script", "loader_payload", "database_pointer",
        "database_script", "database_payload", "database_local_header",
        "database_local_extent", "database_owner", "dictionary_rows")),
})
SAFE_REPORT_PHASES=SOURCE_PHASES | bundle_routes.ROUTE_PHASES | {"managed_route","emit_private","serialized_databases"}
SOURCE_ERRORS=(ValueError,KeyError,AttributeError,TypeError,OSError,IndexError,RuntimeError,ImportError)


class SourceError(ValueError):
    pass


@contextmanager
def source_phase(label):
    try:
        yield
    except SourceError:
        raise
    except bundle_routes.RouteError as error:
        detail=str(error)
        raise SourceError(detail if detail in bundle_routes.ROUTE_PHASES else label) from None
    except SOURCE_ERRORS:
        raise SourceError(label) from None


def need(ok):
    if not ok:
        raise ValueError("title_preload_source_unverified")


def prove_db_wire(md,raw,db,mapping):
    # A Unity 2017 ScriptableObject owns exactly three public serialized
    # arrays. The three private cache fields are CLR-only and must carry no
    # custom attribute that could change serialization eligibility.
    t=raw.tables
    need(str(db.TypeNamespace or "")==str(mapping.TypeNamespace or "")=="" and
         mapping.Flags.tdSerializable and mapping.Flags.tdAutoLayout and
         not mapping.Flags.tdExplicitLayout and not mapping.Flags.tdSequentialLayout and
         not mapping.Flags.tdInterface and not mapping.Flags.tdAbstract and
         table_name(mapping.Extends)=="TypeRef")
    signed_mscorlib(md,mapping.Extends.row,"System.Object")
    attrs={id(a.Parent.row) for a in rows(t,"CustomAttribute") if table_name(a.Parent)=="Field"}
    for owner,field_spec,visible in ((db,DB_FIELDS,3),(mapping,MAP_FIELDS,2)):
        need(tuple(raw.row_fields(owner))==tuple(
             (f"0x{0x04000000|rid:08x}",name,bytes.fromhex(sig)) for rid,name,sig in field_spec))
        for i,(rid,_,_) in enumerate(field_spec):
            field=at(t,"Field",rid)
            f=field.Flags
            need(not (f.fdStatic or f.fdLiteral or f.fdNotSerialized or f.fdInitOnly) and
                 f.fdPublic==(i<visible) and f.fdPrivate==(i>=visible))
            if i>=visible:
                need(id(field) not in attrs)
    return DB_WIRE


def prove_location_wire(md):
    t=md.game.net.mdtables
    owner=at(t,"TypeDef",0x3a9)
    need(type_name(owner)=="AssetLocationDatabase" and table_name(owner.Extends)=="TypeRef" and
         owner.Flags.tdAutoLayout and not owner.Flags.tdInterface and not owner.Flags.tdAbstract)
    _,base,module=md.resolve_ref(t,owner.Extends.row)
    need(type_name(base)=="UnityEngine.ScriptableObject" and module=="UnityEngine.CoreModule")
    needs=[]
    for (rid,name,sig),slot in zip(LOCATION_FIELDS,owner.FieldList):
        f=at(t,"Field",rid)
        need(slot.row is f and str(f.Name)==name and blob(f.Signature).hex()==sig and f.Flags.fdPrivate and
             not (f.Flags.fdStatic or f.Flags.fdNotSerialized or f.Flags.fdInitOnly or f.Flags.fdLiteral))
        needs.append(f)
    need(len(owner.FieldList)==len(needs)==2)
    attrs=[a for a in rows(t,"CustomAttribute") if table_name(a.Parent)=="Field" and
           any(a.Parent.row is f for f in needs)]
    need(len(attrs)==1 and attrs[0].Parent.row is needs[0] and table_name(attrs[0].Type)=="MemberRef" and
         blob(attrs[0].Value)==bytes.fromhex("01000000"))
    attr=attrs[0].Type.row
    need(table_name(attr.Class)=="TypeRef" and type_name(attr.Class.row)=="UnityEngine.SerializeField" and
         str(attr.Name)==".ctor" and blob(attr.Signature)==bytes.fromhex("200001"))
    _,definition,module=md.resolve_ref(t,attr.Class.row)
    need(type_name(definition)=="UnityEngine.SerializeField" and module=="UnityEngine.CoreModule" and
         sum(str(m.row.Name)==".ctor" and blob(m.row.Signature)==bytes.fromhex("200001") and
             not m.row.Flags.mdStatic for m in definition.MethodList)==1)
    return LOCATION_WIRE


def wire_tree(stock,wire=DB_WIRE):
    def node(kind,name,*children):
        return SimpleNamespace(m_Type=kind,m_Name=name,m_Children=children,m_MetaFlag=0)
    def strings(name):
        return node("vector",name,node("Array","Array",node("int","size"),node("string","data")))
    need(stock.m_Type=="MonoBehaviour" and tuple(n.m_Name for n in stock.m_Children)==HEADER)
    if wire is LOCATION_WIRE:
        return node("MonoBehaviour","Base",*stock.m_Children,strings(LOCATION_FIELDS[0][1]))
    need(wire is DB_WIRE)
    db_rows=node("vector",DB_FIELDS[2][1],node("Array","Array",node("int","size"),
                 node("SceneAssetMapping","data",node("string",MAP_FIELDS[0][1]),strings(MAP_FIELDS[1][1]))))
    return node("MonoBehaviour","Base",*stock.m_Children,strings(DB_FIELDS[0][1]),strings(DB_FIELDS[1][1]),db_rows)


def mono_stock(version):
    from UnityPy.enums import ClassIDType
    from UnityPy.helpers.Tpk import get_typetree_node
    return get_typetree_node(ClassIDType.MonoBehaviour,version)


def decode_original_db(obj,header,wire,label):
    with source_phase(label+"_local_header"):
        version=getattr(obj.assets_file,"unity_version",None)
        need(wire in (DB_WIRE,LOCATION_WIRE) and obj.type.name=="MonoBehaviour" and isinstance(version,str) and
             VERSION.fullmatch(version) and type(obj.byte_start) is int and obj.byte_start>=0 and
             obj.byte_start%4==0 and type(obj.byte_size) is int and 0<obj.byte_size<=8*1024*1024)
        tree=wire_tree(mono_stock(obj.version),wire)
    with source_phase(label+"_local_extent"):
        data=obj.get_raw_data()
        need(type(data) is bytes and len(data)==obj.byte_size)
        parsed=exact_tree_bytes(tree,data,obj.reader.endian)
        need(isinstance(parsed,dict) and all(parsed.get(key)==value for key,value in header.items()))
        for _,name,_ in DB_FIELDS[:2] if wire is DB_WIRE else LOCATION_FIELDS[:1]:
            bank=parsed.get(name)
            need(type(bank) is list and len(bank)<=2048)
            for entry in bank:
                units(entry)
        return parsed


def proof(md,methods,image):
    # Verify exact CIL of the closed GetPreloadAssetNames route and link it
    # to the original serialized dictionary getter, not a scan of filenames.
    key=verify_preload_archive(methods,lambda rid:getattr(md.game.net.user_strings.get(rid),"value",None))
    row=methods[GETTER]
    need(sha256(bytes.fromhex("".join(i["bytes"] for i in row["instructions"]))).hexdigest()==GETTER_BYTES)
    awake=methods[AWAKE]
    need(sha256(bytes.fromhex("".join(i["bytes"] for i in awake["instructions"]))).hexdigest()==AWAKE_BYTES)
    exact_body(md.game,methods,0x3a4,AWAKE&0xffffff,"Awake","200001",
               edges={0:0x0a000555,2:0x0a000167,5:0x0a0004ec,8:0x0a000555},branches={3:7})
    exact_body(md.game,methods,0x3a4,GET_NAMES&0xffffff,"GetPreloadAssetNames","00011d0e0e",
               edges={0:0x0a000555,1:0x0a000559,2:GETTER,5:0x0a00055a,8:0x0100008b})
    exact_body(md.game,methods,0x3b0,0xba9,"get_sceneAssetMappings",GETTER_SIG,
               edges={1:0x04001567,4:0x0a0005be,5:0x04001567,7:0x04001564,17:0x04001567,
                      19:0x04001568,21:0x04001569,22:0x0a0005bf,33:0x04001567})
    t=md.game.net.mdtables
    raw=RawStorage(md,image)
    for tag,name in KINDS:
        row=at(t,"TypeDef",tag&0xffffff)
        need(type_name(row)==name)
        raw.asset_loader_prefix(row)
    db,mapping=at(t,"TypeDef",0x3b0),at(t,"TypeDef",0x3b1)
    need(type_name(db)=="RuntimeSceneAssetDatabase" and type_name(mapping)=="SceneAssetMapping")
    fields=dict((name,(tok,sig.hex())) for tok,name,sig in raw.row_fields(db))
    need(fields.get("INTERNAL_sceneAssetMappings")==("0x04001564","061d128ec4") and
         fields.get("_sceneAssetMappings")==("0x04001567","06"+DICT))
    need(tuple((tok,name,sig.hex()) for tok,name,sig in raw.row_fields(mapping))==(
         ("0x04001568","sceneName","060e"),("0x04001569","assetNames","061d0e")))
    for rid,name,sig in ((0x55a,"TryGetValue","2002021300101301"),
                         (0x5be,".ctor","200001"),(0x5bf,"Add","20020113001301")):
        ref=at(t,"MemberRef",rid)
        need(str(ref.Name)==name and blob(ref.Signature).hex()==sig and
             table_name(ref.Class)=="TypeSpec" and blob(ref.Class.row.Signature).hex()==DICT)
    return key,bound_resource(md,methods),prove_db_wire(md,raw,db,mapping)


def parsed_script(resources,node,schemas,expected,required,label,wire=None):
    resolver=resources.resolver
    with source_phase(label+"_script"):
        path,obj=resources.reader(node)
        digest=file_sha(path)
        head=script_header(obj)
        script=resources.follow(node,head["m_Script"],"MonoScript")
        script_path,_=resources.reader(script)
        script_digest=file_sha(script_path)
        script_type=resources.read(script)
        need(script_type.get("m_AssemblyName") in (GAME,"Assembly-CSharp") and
             (script_type.get("m_Namespace"),script_type.get("m_ClassName"))==("",expected))
    with source_phase(label+"_payload"):
        def valid(tree):
            return (isinstance(tree,dict) and all(k in tree for k in required) and
                    all(tree.get(k)==v for k,v in head.items()))
        try:
            tree=obj.read_typetree(check_read=True)
            need(valid(tree))
        except SOURCE_ERRORS:
            try:
                tree,keys=generate_script_payload(obj,head,resolver.cache[path],resolver.external_lists[path],
                                                 resolver.readers[path],resolver,schemas)
                need(all(k in keys for k in required) and valid(tree))
            except SOURCE_ERRORS:
                if not ((expected=="RuntimeSceneAssetDatabase" and wire is DB_WIRE) or
                        (expected=="AssetLocationDatabase" and wire is LOCATION_WIRE)):
                    raise
                tree=decode_original_db(obj,head,wire,label)
                need(valid(tree))
    # The MonoScript may live in the same file. Check both reads agree.
    with source_phase("source_stability"):
        need(path.name!=script_path.name or digest==script_digest)
    return tree,{path.name:digest,script_path.name:script_digest}


def units(value,limit=768):
    need(type(value) is str)
    data=value.encode("utf-16-le",errors="strict")
    need(len(data)<=limit*2)
    return tuple(int.from_bytes(data[i:i+2],"little") for i in range(0,len(data),2))


def title_names(key,rows):
    """Exact dictionary Add scope: preserve ordinal keys and original name order."""
    need(type(rows) is list and len(rows)<=1024)
    seen=set()
    wanted=units(key)
    result=None
    for row in rows:
        need(type(row) is dict and set(row)=={"sceneName","assetNames"})
        scene=units(row["sceneName"])
        names=row["assetNames"]
        need(scene not in seen and type(names) is list and len(names)<=2048)
        seen.add(scene)
        exact=tuple(units(n) for n in names)
        if scene==wanted:
            result=exact
    # No row => original GetPreloadAssetNames allocates an empty string[];
    # a present but empty row is a distinct authored managed array.
    return result


def source_inputs(data,prefab_key,title_key,loader,wire=None,route_context=None):
    with source_phase("resource_index"):
        resources=Resources(data,loader)
        schemas=ManagedScriptSchemas(data)
        managers={p.name:file_sha(p) for p in resources.manager_paths}
    with source_phase("startup_resource"):
        source,pointer=lookup_boot_resource(resources.manager_trees(),prefab_key)
    with source_phase("startup_forest"):
        _,owners,_=resource_prefab(resources,source,pointer)
        nodes=[row for owner in owners for row in owner["components"] if row.get("kind")=="MonoBehaviour"]
    results=[]
    for (tag,name),bank in zip(KINDS,("atlas","music"),strict=True):
        with source_phase(bank+"_singleton_site"):
            matches=[tuple(row["scope"]) for row in nodes if tuple(row.get("script",())) in
                     [(asm,"",name) for asm in (GAME,"Assembly-CSharp")]]
            need(len(matches)==1)
            component=matches[0]
        fields,loader_sources=parsed_script(resources,component,schemas,name,("sceneAssetDatabase",),
                                            bank+"_loader")
        with source_phase(bank+"_database_pointer"):
            db=resources.follow(component,fields["sceneAssetDatabase"],"MonoBehaviour")
        values,db_sources=parsed_script(resources,db,schemas,"RuntimeSceneAssetDatabase",
                                          ("INTERNAL_sceneAssetMappings",),bank+"_database",wire)
        with source_phase(bank+"_database_owner"):
            need(values.get("m_GameObject")=={"m_FileID":0,"m_PathID":0})
        with source_phase(bank+"_dictionary_rows"):
            result=title_names(title_key,values["INTERNAL_sceneAssetMappings"])
        with source_phase("source_stability"):
            for file,digest in (*loader_sources.items(),*db_sources.items()):
                need(managers.setdefault(file,digest)==digest)
        results.append((tag,result))
    with source_phase("source_stability"):
        need(all(file_sha(data/file)==digest for file,digest in managers.items()))
    if route_context is not None:
        route_context.update(resources=resources,nodes=nodes,checksums=managers,schemas=schemas)
    return tuple(results)


def location_banks(data,ctx,wire):
    r=ctx["resources"]
    digests=ctx["checksums"]
    with source_phase("bundle_loader_scope"):
        from .cuphead_original_boot_scene import script_rows
        from .cuphead_stage_graph import stage_graph
        matches=[tuple(c["scope"]) for c in ctx["nodes"]
                 if tuple(c.get("script",())) in ((GAME,"","AssetBundleLoader"),("Assembly-CSharp","","AssetBundleLoader"))]
        scope={}
        path=data/"level0"
        original=file_sha(path)
        graph=stage_graph(data,"0",generate_script_fields=True,private_scene_scripts=scope)
        scene=script_rows(graph,scope)
        need(all(x["script"] for x in scene) and r.resolver._load(path) is not None)
        r.resolver.paths_by_name[path.name]=path
        need(digests.setdefault(path.name,original)==original)
        matches.extend(("level0",x["component_path_id"]) for x in scene
                      if tuple(x["script"]) in ((GAME,"","AssetBundleLoader"),("Assembly-CSharp","","AssetBundleLoader")))
        need(len(matches)==1)
        node=matches[0]
    banks=[]
    for pre in ("atlas","music"):
        field=pre+"LocationDatabase"
        # Authenticate both central loader fields from the original clone or
        # scene, not from an unrelated loader with a similarly named DB.
        tree,source=parsed_script(r,node,ctx["schemas"],"AssetBundleLoader",(field,),pre+"_location")
        with source_phase(pre+"_location_pointer"):
            db=r.follow(node,tree[field],"MonoBehaviour")
        mapped,db_sources=parsed_script(r,db,ctx["schemas"],"AssetLocationDatabase",("dlcAssetNames",),
                                       pre+"_location",wire)
        with source_phase(pre+"_location_names"):
            names=mapped["dlcAssetNames"]
            need(mapped.get("m_GameObject")=={"m_FileID":0,"m_PathID":0} and type(names) is list and len(names)<=2048)
            for n in names:
                units(n)
            banks.append(frozenset(names))
        with source_phase("source_stability"):
            for filename,digest in (*source.items(),*db_sources.items()):
                need(digests.setdefault(filename,digest)==digest)
    with source_phase("source_stability"):
        need(all(file_sha(data/file)==digest for file,digest in digests.items()))
    return tuple(banks)


def emit(key,rows):
    need(tuple(tag for tag,_ in rows)==tuple(tag for tag,_ in KINDS))
    scene=units(key)
    need(bool(scene))
    lines=['#include "cuphead_title_preload_names.h"']
    def write(name,words):
        need(len(words)<=768 and all(type(w) is int and 0<=w<=65535 for w in words))
        if not words:
            return "{0,0u}"
        lines.append(f"static const uint16_t {name}[]={{"+",".join(f"{w}u" for w in words)+"};")
        return f"{{{name},{len(words)}u}}"
    scene_row=write("title_key",scene)
    out=[]
    for i,(tag,names) in enumerate(rows):
        present=names is not None
        names=names if present else ()
        need(len(names)<=2048)
        refs=[write(f"asset_{i}_{j}",name) for j,name in enumerate(names)]
        bank=f"names_{i}" if refs else "0"
        if refs:
            lines.append(f"static const CupAuthoredPreloadString {bank}[]={{"+",".join(refs)+"};")
        out.append(f"{{0x{tag:x}u,{int(present)}u,{len(names)}u,{bank}}}")
    lines.append("const CupTitlePreloadCatalog cup_original_title_preload_catalog={"+
                 scene_row+",{"+",".join(out)+"}};")
    return ("\n".join(lines)+"\n").encode("ascii")


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("installation",type=Path)
    p.add_argument("methods",type=Path)
    p.add_argument("--private-source",type=Path,required=True)
    p.add_argument("--private-routes",type=Path)
    p.add_argument("--bundle-root",type=Path,help="local private AssetBundles directory from the same edition")
    p.add_argument("--private-bundle-catalog",type=Path)
    p.add_argument("--private-music-pcm",type=Path)
    p.add_argument("--private-audio-clip-type",type=Path)
    p.add_argument("--private-sd-title",type=Path,
                   help="fresh private SD subtree: 3ds/cuphead3ds/title")
    p.add_argument("--private-sd-inventory",type=Path,
                   help="private inventory of checked title bundles and converted music")
    p.add_argument("--private-sd-pages",type=Path,
                   help="include exact title-pages.bin from private level1 page preparation")
    args=p.parse_args(argv)
    if args.private_bundle_catalog is not None and args.private_routes is None:
        p.error("--private-bundle-catalog requires --private-routes")
    if args.private_music_pcm is not None and args.private_routes is None:
        p.error("--private-music-pcm requires --private-routes")
    if args.private_audio_clip_type is not None and args.private_routes is None:
        p.error("--private-audio-clip-type requires --private-routes")
    if args.private_sd_title is not None and args.private_music_pcm is None:
        p.error("--private-sd-title requires --private-music-pcm")
    if args.private_sd_inventory is not None and args.private_sd_title is None:
        p.error("--private-sd-inventory requires --private-sd-title")
    if args.private_sd_pages is not None and args.private_sd_title is None:
        p.error("--private-sd-pages requires --private-sd-title")
    phase="managed_route"
    try:
        import UnityPy
        data=data_directory(args.installation)
        assembly=data/"Managed"/GAME
        need(assembly.is_file() and not assembly.is_symlink())
        image=file_sha(assembly)
        if args.private_audio_clip_type is not None:
            phase="audio_clip_metadata"
            audio_images=audio_clip_type.stable_images(assembly.parent)
            phase="managed_route"
        md=Metadata(assembly)
        try:
            methods=read_methods(args.methods,GAME)
            title,prefab,wire=proof(md,methods,image)
            prefixes=None
            location_wire=dlc_source=None
            if args.private_routes is not None:
                with source_phase("bundle_managed_route"):
                    prefixes=bundle_routes.prove(md,methods)
                if args.private_audio_clip_type is not None:
                    with source_phase("audio_clip_metadata"):
                        clip_type=audio_clip_type.prove(md,image,audio_images)
                with source_phase("bundle_location_schema"):
                    location_wire=prove_location_wire(md)
                with source_phase("bundle_dlc_platform"):
                    dlc_source=bundle_routes.prove_dlc_streaming_assets(md,methods)
        finally:
            md.close()
        selection=select_scene(create_index(data),"1",require_level=True)
        need(selection["serialized_level"]=="level1" and PurePosixPath(selection["scene_path"]).stem==title)
        phase="serialized_databases"
        ctx={} if args.private_routes is not None else None
        rows=source_inputs(data,prefab,title,UnityPy.load,wire,ctx)
        phase="emit_private"
        need(file_sha(assembly)==image)
        exclusive_write(args.private_source,emit(title,rows))
        if ctx is not None:
            dlc=location_banks(data,ctx,location_wire)
            with source_phase("bundle_objects"):
                root=(args.bundle_root.absolute() if args.bundle_root else
                      data.resolve(strict=True)/"StreamingAssets"/"AssetBundles")
                verified=bundle_routes.prepare(root,prefixes,rows,dlc,args.private_routes,
                            native_output=args.private_bundle_catalog,dlc_source=dlc_source)
            if args.private_audio_clip_type is not None:
                with source_phase("audio_clip_metadata"):
                    need(file_sha(assembly)==image and audio_clip_type.stable_images(assembly.parent)==audio_images)
                    exclusive_write(args.private_audio_clip_type, (json.dumps(clip_type,sort_keys=True)+"\n").encode("ascii"))
                print("Original title audio clip metadata: linked=true allocated=false")
            dlc_count=sum("".join(chr(v) for v in name) in bank
                          for (_,entries),bank in zip(rows,dlc,strict=True) for name in entries or ())
            print(f"Original title bundle routes: atlas={verified[0]} music={verified[1]} loaded=false "
                  f"dlc_locations={dlc_count}")
            if args.private_music_pcm is not None:
                from .cuphead_title_bundle_pcm import pack_music
                phase="title_music_pcm"
                doc=json.loads(args.private_routes.read_text(encoding="ascii"))
                need(doc["schema"]=="cuphead-original-title-bundles-v3" and
                     doc["banks"][1]["loader"]==0x020003af)
                count=pack_music(root,doc["banks"][1]["rows"],args.private_music_pcm)
                print(f"Original title music PCM: clips={count} playback=false")
                if args.private_sd_title is not None:
                    from .cuphead_title_sd import stage_title_sd
                    phase="title_sd_staging"
                    level=data/"level1"
                    scene_hash=None
                    if args.private_sd_pages is not None:
                        need(level.is_file() and not level.is_symlink())
                        scene_hash=file_sha(level)
                    files,tracks=stage_title_sd(root,doc,args.private_music_pcm,args.private_sd_title,
                        pages=args.private_sd_pages,expected_scene_sha256=scene_hash,
                        inventory=args.private_sd_inventory,
                        assembly_sha256=image if args.private_sd_inventory is not None else None)
                    print(f"Original title private SD: bundles={files} music_pcm={tracks} "
                          f"pages={str(scene_hash is not None).lower()} loaded=false")
    except SOURCE_ERRORS as exc:
        if isinstance(exc,SourceError) and str(exc) in SAFE_REPORT_PHASES:
            phase=str(exc)
        print(f"Original title scene preload catalogs: phase={phase} loaded=false")
        return 1
    print(f"Original title scene preload catalogs: atlas_names={len(rows[0][1] or ())} "
          f"music_names={len(rows[1][1] or ())} loaded=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
