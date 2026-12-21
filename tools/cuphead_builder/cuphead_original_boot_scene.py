"""Recover private bootstrap inputs from the first original player scene."""
from __future__ import annotations

import argparse
from collections import defaultdict
from hashlib import sha256
import json
import os
from pathlib import Path

from .cuphead_collision_layout import Metadata, blob, rows, table_name, type_name
from .cuphead_stage_graph import stage_graph
from .cuphead_stage_index import data_directory

CALLBACKS=("Awake","OnEnable","Start")
GAME="Assembly-CSharp.dll"


class BootSceneError(ValueError):
    pass


class UnmappedNativeBootClasses(BootSceneError):
    def __init__(self,classes):
        super().__init__("stage_forest_unmapped_engine_type")
        self.classes=tuple(classes)


def need(ok,label):
    if not ok:
        raise BootSceneError(label)


def file_sha(path):
    with path.open("rb") as source:
        checksum=sha256()
        for chunk in iter(lambda:source.read(1024*1024),b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def script_rows(graph,script_sources):
    scene=graph["scene"]
    need(scene["build_index"]==0 and scene["serialized_level"]=="level0" and
         graph["serialized_file"]=="level0","boot_scene_wrong_player_build_index")
    need(not graph["graph_issues"],"boot_scene_invalid_hierarchy")
    objects={x["path_id"]:x for x in graph["objects"]}
    found=[]
    for node in objects.values():
        if node["type"]!="MonoBehaviour":
            continue
        def edges(field):
            return [r for r in node["references"] if r["field"]==field]
        (owners,scripts)=(edges(x) for x in ("/m_GameObject","/m_Script"))
        need(len(owners)==1 and owners[0]["status"]=="resolved_local" and
             owners[0]["target_type"]=="GameObject","boot_scene_unbound_script_owner")
        owner=objects.get(owners[0]["path_id"],{})
        need(owner.get("type")=="GameObject" and
             sum(r["status"]=="resolved_local" and r["path_id"]==node["path_id"] and
                 r["field"].startswith("/m_Component/") for r in owner["references"])==1,
             "boot_scene_unbound_script_slot")
        identity=None
        if len(scripts)==1:
            edge=scripts[0]
            if edge.get("target_type")=="MonoScript" and edge["status"]=="resolved_local":
                identity=script_sources.get(("level0",edge["path_id"]))
            elif edge.get("target_type")=="MonoScript" and edge["status"]=="resolved_external":
                identity=script_sources.get((edge["target_file"],edge["path_id"]))
        found.append({"component_path_id":node["path_id"],"owner_path_id":owner["path_id"],
                      "script":identity,"serialized_status":node["status"],
                      "enabled":node["fields"].get("m_Enabled"),"owner_active":owner["fields"].get("m_IsActive")})
    return found


def type_methods(tables):
    types=rows(tables,"TypeDef")
    tids={id(x):0x02000000|i for i,x in enumerate(types,1)}
    mids={id(x):0x06000000|i for i,x in enumerate(rows(tables,"MethodDef"),1)}
    byname=defaultdict(list)
    for t in types:
        byname[type_name(t)].append(t)
    def callbacks(scope):
        asm,namespace,name=scope
        if asm not in (GAME,"Assembly-CSharp"):
            return "external_assembly",[]
        targets=byname[(namespace+"." if namespace else "")+name]
        if len(targets)!=1:
            return "unresolved_game_type",[]
        t=targets[0]
        record=[]
        visited=set()
        while id(t) not in visited:
            visited.add(id(t))
            for link in t.MethodList:
                method=link.row
                label=str(method.Name)
                if label not in CALLBACKS:
                    continue
                record.append({"message":label,"method":mids[id(method)],"declaring_type":tids[id(t)],
                               "plain_instance_void":blob(method.Signature)==b"\x20\x00\x01" and
                               not method.Flags.mdStatic and not method.Flags.mdAbstract and
                               method.ImplFlags.miManaged and method.ImplFlags.miIL and bool(method.Rva)})
            parent=t.Extends
            if table_name(parent)!="TypeDef":
                return "game_type_found",record
            t=parent.row
        raise BootSceneError("boot_scene_cyclic_managed_hierarchy")
    return callbacks


def managed_startup_hooks(tables,resolve_scope):
    method_rows={id(row):0x06000000|i for i,row in enumerate(rows(tables,"MethodDef"),1)}
    hooks=[]
    for attribute in rows(tables,"CustomAttribute"):
        if table_name(attribute.Parent)!="MethodDef" or table_name(attribute.Type)!="MemberRef":
            continue
        ctor=attribute.Type.row
        if table_name(ctor.Class)!="TypeRef":
            continue
        ref=ctor.Class.row
        if type_name(ref)!="UnityEngine.RuntimeInitializeOnLoadMethodAttribute":
            continue
        need(resolve_scope(tables,ref)[2]=="UnityEngine.CoreModule" and str(ctor.Name)==".ctor",
             "boot_scene_runtime_init_wrong_scope")
        method=attribute.Parent.row
        raw=blob(attribute.Value)
        need(raw[:2]==b"\x01\x00" and method.Flags.mdStatic and
             blob(method.Signature)==b"\x00\x00\x01" and method.ImplFlags.miManaged and bool(method.Rva),
             "boot_scene_runtime_init_wrong_method")
        # An enum argument is retained privately. Its Unity scheduling order
        # requires a separate proof; do not assign a phase from the name.
        hooks.append({"method":method_rows[id(method)],"attribute_blob_hex":raw.hex(),
                      "constructor_signature_hex":blob(ctor.Signature).hex()})
    need(len({x["method"] for x in hooks})==len(hooks),"boot_scene_duplicate_runtime_init")
    return hooks


def read_source(installation, *, native=False, sprite_world=None):
    data=data_directory(installation)
    generated={}
    private_camera={} if native else None
    asm=data/"Managed"/GAME
    serialized=data/"level0"
    need(not asm.parent.is_symlink() and asm.is_file() and not asm.is_symlink(),
         "boot_scene_missing_original_assembly")
    need(serialized.is_file() and not serialized.is_symlink(),"boot_scene_missing_serialized_level")
    image,scene_digest=file_sha(asm),file_sha(serialized)
    graph=stage_graph(data,"0",generate_script_fields=True,private_scene_scripts=generated,
                      private_boot_camera_render=private_camera)
    scene_scripts=script_rows(graph,generated)
    md=Metadata(asm)
    try:
        tables=md.game.net.mdtables
        need(len(rows(tables,"Assembly"))==1 and str(rows(tables,"Assembly")[0].Name)=="Assembly-CSharp",
             "boot_scene_wrong_original_image")
        callbacks=type_methods(tables)
        hooks=managed_startup_hooks(tables,md.resolve_ref)
        for item in scene_scripts:
            found,targets=callbacks(item["script"]) if item["script"] is not None else ("unbound_script",[])
            item["lookup"]=found
            item["candidate_methods"]=targets
        receipt={"schema":"cuphead-original-boot-scene-v1",
                 "original_assembly_sha256":image,"scene_source_sha256":scene_digest,
                 "scene":graph["scene"],"objects":graph["summary"]["object_count"],
                 "scripts":scene_scripts,"runtime_init_candidates":hooks,
                 "covers_dispatch_order":False,"covers_scene_activation":False}
        batch,receiver=None,None
        if native:
            from .cuphead_stage_managed_storage import RawStorage
            from .cuphead_playerinput_layout import playerinput_layout_from_metadata
            canonical=playerinput_layout_from_metadata(md,image)
            storage=RawStorage(md,image).build((GAME,"","CupheadStartScene"),(canonical,))
            batch,receiver=bind_native_boot_scene(graph,generated,receipt,storage,private_camera=private_camera)
    finally:
        md.close()
    need(image==file_sha(asm) and scene_digest==file_sha(serialized),"boot_scene_source_changed")
    if sprite_world is not None:
        from .cuphead_stage_world_plan import build_plan
        sprite_world.append(build_plan(graph,boot=True)|{"serialized_sha256":scene_digest})
    return receipt,batch,receiver


def plan(installation):
    return read_source(installation)[0]


def bind_native_boot_scene(graph,scripts,receipt,layout,*,engine_sizes=None,private_camera=None):
    from .cuphead_first_awake_proof import OWNER,source_receiver
    from .cuphead_prefab_engine_abi import probe_native_prefab_engine_sizes
    from .cuphead_stage_forest_binding import bind_boot_view_state,bind_forest,bind_source_scalars,source_direct_reference_contracts
    from .cuphead_stage_world_plan import build_plan

    image=receipt["original_assembly_sha256"]
    path=source_receiver(receipt,image)
    capability=layout.get("authoritative_component",{})
    need(layout.get("assembly_sha256")==image and
         (capability.get("namespace"),capability.get("class"),capability.get("typedef_token"))==
         ("","CupheadStartScene",OWNER),"boot_scene_wrong_native_receiver_layout")
    owners={row["transform"]:row for g in build_plan(graph,boot=True)["roots"] for row in g["owners"]}
    matches=[o for o in owners.values() if any(c["path_id"]==path for c in o["components"])]
    need(len(matches)==1 and matches[0]["game_object"]==receipt["scripts"][0]["owner_path_id"],
         "boot_scene_wrong_native_receiver_owner")
    script,=receipt["scripts"]
    need(type(script.get("enabled")) in (int,bool) and script["enabled"]==1,
         "boot_scene_start_not_enabled")
    ancestor=matches[0]
    while ancestor:
        need(ancestor["active_self"],"boot_scene_start_not_active")
        ancestor=owners.get(ancestor["parent"])
    sizes=probe_native_prefab_engine_sizes() if engine_sizes is None else engine_sizes
    unmapped={c["type"] for owner in owners.values() for c in owner["components"]
              if c["type"]!="MonoBehaviour" and c["type"] not in sizes}
    if unmapped:
        from UnityPy.enums import ClassIDType
        standard={kind.name for kind in ClassIDType}
        raise UnmappedNativeBootClasses(sorted(unmapped & standard)[:16])
    abi=dict(mono_scripts=scripts,managed_capabilities=(capability,),assembly_sha256=image,
             engine_sizes=sizes,boot=True)
    batch=bind_forest(graph,**abi)
    links=source_direct_reference_contracts(graph,batch,(layout,),image)
    if links:
        batch=bind_forest(graph,reference_contracts=links,**abi)
    batch=bind_source_scalars(graph,batch,(layout,),image)
    receiver=batch.member_paths[len(batch.owners):].index(path)
    need(batch.components[receiver][1]==OWNER,"boot_scene_unverified_native_receiver")
    return bind_boot_view_state(graph,batch,private_camera),receiver


def emit_native(installation,path,arm11_cc=None,*,receipt_path=None,sprite_path=None,bundle_root=None,page_dir=None,
                opening_mesh_observations=None):
    from .cuphead_levels_private_data import exclusive_write
    from .cuphead_stage_forest_binding import render_private_forest_source,verify_scene_forest_arm11
    need(page_dir is None or sprite_path is not None,"boot_scene_pages_require_sprite_catalog")
    need(opening_mesh_observations is None or page_dir is not None,"boot_scene_meshes_require_page_archive")
    world=[] if sprite_path is not None else None
    receipt,batch,receiver=read_source(installation,native=True,sprite_world=world)
    sprite_source=None
    if world is not None:
        from .cuphead_stage_sprite_sources import load_original_stage_renderers,render_private_boot_sprite_catalog
        if page_dir is not None:
            from .cuphead_stage_page_archive import collect,prepare_collected
            sprites,resolver,bundle=collect(installation,world[0],bundle_root)
        else:
            sprites=load_original_stage_renderers(installation,world[0],bundle_root=bundle_root)
        sprite_source=render_private_boot_sprite_catalog(batch,sprites)
        if page_dir is not None:
            summary=prepare_collected(installation,world[0],page_dir,sprites,resolver,bundle,
                                      opening_mesh_observations=opening_mesh_observations)
            print("Original boot texture archive:",
                  f"source_textures={summary['source_textures']} pages={summary['packed_pages']} gpu_draw=false")
    if arm11_cc:
        verify_scene_forest_arm11(batch,arm11_cc,boot_receiver=receiver)
    exclusive_write(path,render_private_forest_source(batch,boot_receiver=receiver))
    if sprite_source is not None:
        exclusive_write(sprite_path,sprite_source)
        print(f"Original boot sprite catalog: source_rows={len(sprites)} drawing=false")
    if receipt_path:
        exclusive_write(receipt_path,json.dumps(receipt,indent=2).encode("utf-8")+b"\n")
    return receipt,batch,receiver


def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("installation",type=Path)
    cli.add_argument("--private-output",type=Path)
    cli.add_argument("--private-native-source",type=Path)
    cli.add_argument("--private-sprite-native-source",type=Path)
    cli.add_argument("--bundle-root",type=Path)
    cli.add_argument("--private-page-dir",type=Path)
    cli.add_argument("--arm11-cc",default=os.getenv("ARM11_CC"))
    args=cli.parse_args(argv)
    if args.private_page_dir and not args.private_sprite_native_source:
        cli.error("page archive requires the exact private boot sprite catalog")
    if args.private_sprite_native_source and not args.private_native_source:
        cli.error("sprite catalog requires the exact private boot materializer")
    try:
        if args.private_native_source:
            item,batch,_=emit_native(args.installation,args.private_native_source,args.arm11_cc,
                                     receipt_path=args.private_output,
                                     sprite_path=args.private_sprite_native_source,bundle_root=args.bundle_root,
                                     page_dir=args.private_page_dir)
            print("Original boot materializer:",
                  f"roots={batch.roots} owners={len(batch.owners)} components={len(batch.components)} "
                  f"arm11_structure={'passed' if args.arm11_cc else 'not_run'} activation_verified=false")
        else:
            item=plan(args.installation)
        if args.private_output is not None and not args.private_native_source:
            with os.fdopen(os.open(args.private_output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"w",
                           encoding="utf-8") as out:
                json.dump(item,out,indent=2)
                out.write("\n")
        scripts=item["scripts"]
        # Emit only established callback labels and MethodDef IDs. Class
        # names, scene paths, properties and original IL stay private.
        for event in CALLBACKS:
            candidates=sorted({m["method"] for script in scripts for m in script["candidate_methods"]
                               if m["message"]==event and m["plain_instance_void"]})
            if candidates:
                print(f"Original boot callback candidates ({event}):",
                      ",".join(f"0x{x:08x}" for x in candidates))
        print("Original boot scene:",
              f"build_index=0 objects={item['objects']} scripts={len(scripts)} "
              f"bound_game_types={sum(x['lookup']=='game_type_found' for x in scripts)} "
              f"unbound={sum(x['lookup']!='game_type_found' for x in scripts)} "
              f"runtime_init_candidates={len(item['runtime_init_candidates'])} activation_verified=false")
    except (ValueError,OSError,KeyError,TypeError) as exc:
        if args.private_native_source:
            safe={"boot_scene_missing_original_assembly","boot_scene_missing_serialized_level",
                  "boot_scene_source_changed","boot_scene_wrong_native_receiver_layout",
                  "boot_scene_wrong_native_receiver_owner","boot_scene_start_not_enabled","boot_scene_start_not_active",
                  "stage_forest_unmapped_engine_type","stage_forest_unmapped_managed_type",
                  "stage_forest_legacy_view_layer_flag_unverified",
                  "stage_world_bad_game_object_state","stage_world_authored_root_order_missing",
                  "private_player_arm11_compile_unavailable","private_player_arm11_compile_failed",
                  "private_player_arm11_execution_failed"}
            code=str(exc)
            engine=(" builtin_classes="+",".join(exc.classes) if isinstance(exc,UnmappedNativeBootClasses)
                    and exc.classes else "")
            print("Original boot materializer:",
                  f"phase={code if code in safe else 'unverified'}{engine} activation_verified=false")
        else:
            print("Original boot scene: source or managed bindings unavailable; activation_verified=false")
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
