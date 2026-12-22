"""Compile the original CupheadCore loaders' attached ScriptableObjects."""
from pathlib import Path

from .cuphead_collision_layout import Metadata, blob, rows, table_name, type_name
from .cuphead_dialoguer_resource import Resources
from .cuphead_original_boot_scene import file_sha
from .cuphead_playerinput_layout import playerinput_layout_from_metadata
from .cuphead_script_schema import ManagedScriptSchemas
from .cuphead_stage_managed_storage import ASSET_LOADER_GAME_SHA, RawStorage
from .cuphead_startup_prefab_source import bound_resource, lookup_boot_resource, resource_prefab
from .cuphead_title_preload_sources import GAME, parsed_script, prove_db_wire, prove_location_wire, units
from .cuphead_transform_list_proof import at

CASES=(
    (0x3a1,"AssetBundleLoader",((0x1506,"atlasLocationDatabase",0x3a9),(0x1507,"musicLocationDatabase",0x3a9))),
    (0x3b2,"SpriteAtlasLoader",((0x1510,"sceneAssetDatabase",0x3b0),(0x1511,"assetLocationDatabase",0x3a9))),
    (0x3af,"MusicLoader",((0x1510,"sceneAssetDatabase",0x3b0),(0x1511,"assetLocationDatabase",0x3a9))),
    (0x3b3,"TextureLoader",((0x1510,"sceneAssetDatabase",0x3b0),(0x1511,"assetLocationDatabase",0x3a9))),
)
SCENE_FIELDS=("INTERNAL_persistentAssetNames","INTERNAL_persistentAssetNamesDLC","INTERNAL_sceneAssetMappings")
LOCATION_FIELDS=("dlcAssetNames",)
NULL={"m_FileID":0,"m_PathID":0}


def require(test,code):
    if not test:
        raise ValueError("boot_asset_databases_"+code)


def field_scope(md,raw,rid,name,target):
    t=raw.tables
    f=at(t,"Field",rid)
    owner=at(t,"TypeDef",0x3a1 if rid in (0x1506,0x1507) else 0x3a4)
    target_type=at(t,"TypeDef",target)
    require(any(x.row is f for x in owner.FieldList) and not f.Flags.fdStatic and
            f.Flags.fdPrivate and not (f.Flags.fdLiteral or f.Flags.fdNotSerialized or f.Flags.fdInitOnly) and
            str(f.Name)==name and raw.resolve_reference(target<<2)[0]==f"0x{0x02000000|target:08x}" and
            blob(f.Signature).hex()==("06128ec0" if target==0x3b0 else "06128ea4"),"field")
    require(type_name(target_type)==("RuntimeSceneAssetDatabase" if target==0x3b0 else "AssetLocationDatabase"),"field")
    attrs=[x for x in rows(t,"CustomAttribute") if table_name(x.Parent)=="Field" and x.Parent.row is f]
    require(len(attrs)==1 and table_name(attrs[0].Type)=="MemberRef" and
            blob(attrs[0].Value)==bytes.fromhex("01000000"),"serialized_field")
    ref=attrs[0].Type.row
    require(table_name(ref.Class)=="TypeRef" and str(ref.Name)==".ctor" and blob(ref.Signature)==b"\x20\x00\x01",
            "serialized_field")
    _,definition,module=md.resolve_ref(t,ref.Class.row)
    require(type_name(definition)=="UnityEngine.SerializeField" and module=="UnityEngine.CoreModule" and
            sum(str(i.row.Name)==".ctor" and not i.row.Flags.mdStatic and
                blob(i.row.Signature)==b"\x20\x00\x01" for i in definition.MethodList)==1,"serialized_field")


def managed(assembly):
    image=file_sha(assembly)
    require(image==ASSET_LOADER_GAME_SHA,"assembly")
    md=Metadata(assembly)
    try:
        raw=RawStorage(md,image)
        canonical=playerinput_layout_from_metadata(md,image)
        t=raw.tables
        wire=prove_db_wire(md,raw,at(t,"TypeDef",0x3b0),at(t,"TypeDef",0x3b1))
        location=prove_location_wire(md)
        key=bound_resource(md)
        sizes=[]
        for index,(rid,kind,fields) in enumerate(CASES):
            layout=raw.build((GAME,"",kind),(canonical,))
            abi=layout["authoritative_component"]
            require(abi["typedef_token"]==0x02000000|rid,"receiver")
            for offset,(field,name,target) in zip((0,4),fields,strict=True):
                field_scope(md,raw,field,name,target)
                token=f"0x{0x04000000|field:08x}"
                if index:
                    inherited=layout["closed_asset_loader_prefix"]["fields"][token]
                    require(inherited["offset"]==offset and inherited["reference"] and
                            inherited["width"]==4,"storage")
                else:
                    require(layout["fields"][token]["offset"]==offset and
                            layout["reference_slot_shapes"][token]=={"width":4,"shape":"class",
                                "raw_type_token":f"0x{0x02000000|target:08x}"},"storage")
            sizes.append(abi["instance_payload_bytes"])
        return image,key,wire,location,tuple(sizes)
    finally:
        md.close()


def strings(values):
    require(type(values) is list and len(values)<=2048,"strings")
    return tuple(units(v) for v in values)


def database(values,tag):
    require(values.get("m_GameObject")==NULL,"database_owner")
    if tag==0x020003a9:
        return tag,strings(values[LOCATION_FIELDS[0]]),(),()
    rows_=values[SCENE_FIELDS[2]]
    require(type(rows_) is list and len(rows_)<=1024,"scene_rows")
    require(all(type(r) is dict and set(r)=={"sceneName","assetNames"} for r in rows_),"scene_rows")
    maps=tuple((units(r["sceneName"]),strings(r["assetNames"])) for r in rows_)
    require(len({key for key,_ in maps})==len(maps),"duplicate_scene_key")
    return tag,strings(values[SCENE_FIELDS[0]]),strings(values[SCENE_FIELDS[1]]),maps


def capture(data,loader):
    data=Path(data).resolve(strict=True)
    a=data/"Managed"/GAME
    image,key,scene_wire,location_wire,sizes=managed(a)
    resources=Resources(data,loader)
    before={p.name:file_sha(p) for p in resources.manager_paths}
    schemas=ManagedScriptSchemas(data)
    src,pointer=lookup_boot_resource(resources.manager_trees(),key)
    try:
        target=resources.follow(src,pointer,"GameObject")
    except ValueError:
        target=resources.follow(src,pointer,"MonoBehaviour")
    target_path,_=resources.reader(target)
    before.setdefault(target_path.name,file_sha(target_path))
    root,owners,_=resource_prefab(resources,src,pointer)
    require(root[0]==target[0],"prefab_scope")
    flat=[(owner_index,c) for owner_index,owner in enumerate(owners) for c in owner["components"]]
    require(1<=len(flat)<=320,"component_count")
    selected_owner=None
    db_by_scope={}
    databases,fixups=[],[]
    for i,(rid,kind,fields) in enumerate(CASES):
        choices=[(n,oi,c) for n,(oi,c) in enumerate(flat)
                 if tuple(c.get("script",())) in ((GAME,"",kind),("Assembly-CSharp","",kind))]
        require(len(choices)==1,"loader_scope")
        n,oi,c=choices[0]
        if selected_owner is None: selected_owner=oi
        require(oi==selected_owner and (not fixups or n>fixups[-1][0]),"loader_owner")
        names=tuple(name for _,name,_ in fields)
        component=tuple(c["scope"])
        val,stamp=parsed_script(resources,component,schemas,kind,names,"boot_loader")
        require(val.get("m_Enabled") in (True,1),"loader_disabled")
        for file,digest in stamp.items():
            require(before.setdefault(file,digest)==digest,"source_changed")
        indices=[]
        for _,name,rid_ in fields:
            edge=val[name]
            if edge==NULL:
                indices.append(None)
                continue
            ref=resources.follow(component,edge,"MonoBehaviour")
            tag=0x02000000|rid_
            if ref not in db_by_scope:
                if rid_==0x3b0:
                    expected,keys,wire="RuntimeSceneAssetDatabase",SCENE_FIELDS,scene_wire
                else:
                    expected,keys,wire="AssetLocationDatabase",LOCATION_FIELDS,location_wire
                values,stamp=parsed_script(resources,ref,schemas,expected,keys,"boot_database",wire)
                for file,digest in stamp.items():
                    require(before.setdefault(file,digest)==digest,"source_changed")
                require(len(databases)<8,"database_count")
                db_by_scope[ref]=len(databases)
                databases.append(database(values,tag))
            idx=db_by_scope[ref]
            require(databases[idx][0]==tag,"database_alias_type")
            indices.append(idx)
        fixups.append((n,0x02000000|rid,sizes[i],*indices))
    require(databases and file_sha(a)==image and all(file_sha(data/f)==d for f,d in before.items()),
            "source_changed")
    return len(flat),tuple(databases),tuple(fixups)


def emit(plan):
    count,databases,fixups=plan
    lines=['#include "cuphead_boot_asset_databases.h"']
    strings_by_units={}
    def string(value):
        if not value:
            return "{0,0u}"
        name=strings_by_units.get(value)
        if name is None:
            name=f"u_{len(strings_by_units)}"
            strings_by_units[value]=name
            lines.append(f"static const uint16_t {name}[]={{"+",".join(f"0x{x:04x}u" for x in value)+"};")
        return "{"+f"{name},{len(value)}u"+"}"
    arrays={}
    def array(values):
        if not values:
            return "{0u,0}"
        name=arrays.get(values)
        if name is None:
            content=",".join(string(value) for value in values)
            name=f"s_{len(arrays)}"
            arrays[values]=name
            lines.append(f"static const CupAuthoredPreloadString {name}[]={{"+content+"};")
        return "{"+f"{len(values)}u,{name}"+"}"
    rows_=[]
    for i,(tag,first,second,scenes) in enumerate(databases):
        a,b=array(first),array(second)
        name="0"
        if scenes:
            rows=["{"+string(k)+","+array(v)+"}" for k,v in scenes]
            name=f"scenes_{i}"
            lines.append(f"static const CupBootDatabaseScene {name}[]={{"+",".join(rows)+"};")
        rows_.append("{"+f"0x{tag:08x}u,{a},{b},{len(scenes)}u,{name}"+"}")
    rows_= ",".join(rows_)
    fixups_= ",".join("{"+",".join("CUP_BOOT_DATABASE_NULL" if n is None else f"0x{n:08x}u" for n in row)+"}"
                       for row in fixups)
    lines.extend(("static const CupBootDatabaseSource databases[]={"+rows_+"};",
                  "const CupBootAssetDatabaseCatalog cup_original_boot_asset_databases={"+
                  f"{count}u,{len(databases)}u,databases,"+"{"+fixups_+"}};"))
    return "\n".join(lines)+"\n"


def source(data):
    import UnityPy
    return emit(capture(data,UnityPy.load))
