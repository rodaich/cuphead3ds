"""Extract the actual SceneManager destination for original title startup.

A private source inventory with real scene1 and its original Awake/Start
candidates. It does not attest native component activation or drawability.
"""
import argparse
from collections import Counter
import json
import os
from pathlib import Path

from .cuphead_collision_layout import Metadata,rows
from .cuphead_levels_private_data import exclusive_write
from .cuphead_original_boot_scene import file_sha,type_methods
from .cuphead_stage_graph import stage_graph
from .cuphead_stage_index import data_directory
from .cuphead_stage_world_plan import build_plan,summary,refs,linked


def need(ok,label):
    if not ok:
        raise ValueError(label)


def read_title_source(installation, *, _native=None):
    data=data_directory(installation).resolve(strict=True)
    original=data/"Managed"/"Assembly-CSharp.dll"
    serialized=data/"level1"
    need(all(p.resolve(strict=True)==p and p.is_file() and not p.is_symlink()
             for p in (original,serialized)),"original_title_source_identity")
    image,level=file_sha(original),file_sha(serialized)
    scripts={}
    graph=stage_graph(data,"1",generate_script_fields=True,private_scene_scripts=scripts)
    plan=build_plan(graph,title=True)
    candidates=[]
    md=Metadata(original)
    try:
        tables=md.game.net.mdtables
        manifest=rows(tables,"Assembly")
        need(len(manifest)==1 and str(manifest[0].Name)=="Assembly-CSharp","original_title_source_identity")
        resolve=type_methods(tables)
        nodes={r["path_id"]:r for r in graph["objects"]}
        for group in plan["roots"]:
            for owner in group["owners"]:
                for row in owner["components"]:
                    if row["type"]!="MonoBehaviour":
                        continue
                    pid=row["path_id"]
                    node=nodes[pid]
                    p=refs(node).get("/m_Script")
                    script=None
                    if p and p.get("target_type")=="MonoScript" and p.get("status")=="resolved_local":
                        identity=linked(p,nodes,{"MonoScript"})
                        script=scripts.get(("level1",identity))
                    elif p and p.get("target_type")=="MonoScript" and p.get("status")=="resolved_external":
                        target=p.get("target_file")
                        if type(target) is str:
                            script=scripts.get((target,p["path_id"]))
                    if script:
                        script=tuple(script)
                    state,methods=resolve(script) if script else ("unbound_script",[])
                    candidates.append({"component_path_id":pid,"owner_path_id":owner["game_object"],
                                       "script":script,"lookup":state,"candidate_methods":methods,
                                       "enabled":node["fields"].get("m_Enabled"),
                                       "owner_active":owner["active_self"]})
        if _native is not None:
            _native.append(bind_native_title(graph,scripts,md,image,plan,candidates))
    finally:
        md.close()
    need(file_sha(original)==image and file_sha(serialized)==level,"original_title_source_changed")
    return {"schema":"cuphead-original-title-source-v1","scene":graph["scene"],
            "assembly_sha256":image,"serialized_sha256":level,"structure":plan,
            "startup_candidates":candidates,"component_kinds":dict(sorted(Counter(
                row["type"] for group in plan["roots"] for owner in group["owners"]
                for row in owner["components"]).items())),
            "covers_unity_callback_dispatch_order":False,"covers_native_scene_activation":False}



def bind_native_title(graph,scripts,metadata,image,plan,candidates):
    """Compile an all-or-nothing structural scene, never partial admission."""
    from .cuphead_boot_prefab_abi import (SAFE_STORAGE_GAPS,SAFE_MANAGED_BASE_TYPES,
                                           SAFE_UI_REFERENCE_FAMILIES)
    from .cuphead_playerinput_layout import playerinput_layout_from_metadata
    from .cuphead_stage_managed_storage import RawStorage, StageStorageError
    from .cuphead_stage_forest_binding import (bind_forest,bind_source_scalars,bind_title_behaviours,bind_title_view_state,
                                               source_direct_reference_contracts)
    from .cuphead_prefab_engine_abi import probe_native_prefab_engine_sizes

    counts=summary(plan)
    need(0 < counts["component_count"] <= 256,"title_native_capacity")
    sizes=probe_native_prefab_engine_sizes()
    unmapped={c["type"] for group in plan["roots"] for owner in group["owners"]
              for c in owner["components"] if c["type"]!="MonoBehaviour" and c["type"] not in sizes}
    ui_candidates=[r for r in candidates if r["lookup"]=="external_assembly" and
                   r["script"][0] in ("UnityEngine.UI","UnityEngine.UI.dll")]
    foreign=sum(x["lookup"]=="external_assembly" for x in candidates)-len(ui_candidates)
    missing=sum(x["lookup"] not in ("game_type_found","external_assembly") for x in candidates)
    if unmapped or foreign or missing:
        from UnityPy.enums import ClassIDType
        labels=",".join(sorted(unmapped & {kind.name for kind in ClassIDType})[:12]) or "none"
        print(f"Original title ABI coverage: unavailable_engine_kinds={len(unmapped)} "
              f"unavailable_engine_classes={labels} linked_ui_instances={len(ui_candidates)} "
              f"unsupported_foreign_instances={foreign} unresolved_script_instances={missing}")
        raise ValueError("title_native_type_coverage")
    layouts=[]
    ui=None
    gaps=Counter()
    families=Counter()
    def mark(scope,exc):
        label=str(exc) if str(exc) in SAFE_STORAGE_GAPS else "other"
        gaps[scope+"_"+label]+=1
        for field in ("base_type","type_name"):
            value=exc.private.get(field)
            if value:
                category=SAFE_MANAGED_BASE_TYPES.get(value) or SAFE_UI_REFERENCE_FAMILIES.get(value) or "other"
                families[scope+"_"+category]+=1
        module=exc.private.get("assembly") or exc.private.get("opaque_module")
        sdk={"UnityEngine":"unity_facade","UnityEngine.CoreModule":"unity_core",
             "UnityEngine.TextRenderingModule":"unity_text","UnityEngine.InputLegacyModule":"unity_input",
             "UnityEngine.VideoModule":"unity_video","UnityEngine.UIModule":"unity_ui_core",
             "UnityEngine.UI":"unity_ui","UnityEngine.EventSystems":"unity_event",
             "Rewired_Core":"rewired","System.Core":"clr_core","mscorlib":"clr"}
        if module:
            families[scope+"_module_"+sdk.get(module,"other")]+=1
        origin=exc.private.get("opaque_origin")
        if origin in ("linked","nested","local_enum","local_struct","local_other"):
            families[scope+"_origin_"+origin]+=1
        if exc.private.get("generic_value") is True:
            families[scope+"_generic_value"]+=1
        origin=exc.private.get("generic_origin")
        arity=exc.private.get("generic_arity")
        if origin in ("linked","local") and type(arity) is int and 1<=arity<=4:
            families[f"{scope}_generic_{origin}_{arity}"]+=1


    if candidates:
        raw=RawStorage(metadata,image)
        canonical=(playerinput_layout_from_metadata(metadata,image),)
        failures=0
        for namespace,name in sorted({x["script"][1:] for x in candidates if x["lookup"]=="game_type_found"}):
            try:
                layouts.append(raw.build(("Assembly-CSharp.dll",namespace,name),canonical))
            except StageStorageError as exc:
                mark("game",exc)
                failures+=1
        ui_failures=0
        if ui_candidates:
            try:
                linked=raw.linked_ui()
            except StageStorageError as exc:
                mark("ui_image",exc)
                ui_failures=len(ui_candidates)
            else:
                proofs=[]
                for namespace,name in sorted({x["script"][1:] for x in ui_candidates}):
                    try:
                        proofs.append(linked.build(("UnityEngine.UI.dll",namespace,name),canonical))
                    except StageStorageError as exc:
                        mark("ui",exc)
                        ui_failures+=1
                ui=(linked.digest,tuple(proofs))
        if failures or ui_failures:
            reasons=",".join(f"{k}:{v}" for k,v in sorted(gaps.items()))
            based=",".join(f"{k}:{v}" for k,v in sorted(families.items())) or "none"
            print(f"Original title ABI coverage: unavailable_game_layouts={failures} "
                  f"unavailable_ui_layouts={ui_failures} blockers={reasons} families={based}")
            raise ValueError("title_native_managed_layout")
    abi=dict(mono_scripts=scripts,managed_capabilities=tuple(r["authoritative_component"] for r in layouts),
             assembly_sha256=image,engine_sizes=sizes,title=True,linked_ui=ui)
    batch=bind_forest(graph,**abi)
    links=source_direct_reference_contracts(graph,batch,layouts,image)
    if links:
        batch=bind_forest(graph,reference_contracts=links,**abi)
    batch=bind_source_scalars(graph,batch,layouts,image)
    batch=bind_title_behaviours(graph,batch)
    return bind_title_view_state(graph,batch)

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("installation",type=Path)
    p.add_argument("private_output",type=Path)
    p.add_argument("--private-native-source",type=Path)
    p.add_argument("--private-world-plan",type=Path)
    p.add_argument("--arm11-cc",default=os.getenv("ARM11_CC"))
    args=p.parse_args(argv)
    try:
        original=read_title_source(args.installation)
        exclusive_write(args.private_output,json.dumps(original,separators=(",",":")).encode("ascii"))
        if args.private_world_plan:
            world=original["structure"]|{"serialized_sha256":original["serialized_sha256"]}
            exclusive_write(args.private_world_plan,json.dumps(world,separators=(",",":")).encode("ascii"))
        counts=summary(original["structure"])
        candidates=original["startup_candidates"]
        bound=sum(x["lookup"]=="game_type_found" for x in candidates)
        print(f"Original title scene source: build_index=1 owners={counts['owner_count']} "
              f"components={counts['component_count']} game_scripts={bound}/{len(candidates)} activation=false")
    except (ValueError,TypeError,KeyError,OSError,AttributeError,IndexError,RuntimeError):
        print("Original title scene source: phase=unverified activation=false")
        return 1
    if args.private_native_source:
        from .cuphead_stage_forest_binding import render_private_forest_source,verify_scene_forest_arm11
        batches=[]
        try:
            reread=read_title_source(args.installation,_native=batches)
            need(reread==original,"original_title_source_changed")
            batch,=batches
            if args.arm11_cc:
                verify_scene_forest_arm11(batch,args.arm11_cc,title=True)
            exclusive_write(args.private_native_source,render_private_forest_source(batch,title=True))
            print(f"Original title materializer: arm11_structure={'passed' if args.arm11_cc else 'not_run'} "
                  f"camera_rows={len(batch.camera_rows)} listener_rows={len(batch.listener_rows)} "
                  f"behaviour_flags={len(batch.behaviour_rows)} activation=false")
        except (ValueError,TypeError,KeyError,OSError,AttributeError,IndexError,RuntimeError) as exc:
            public={"title_native_capacity","title_native_type_coverage","title_native_managed_layout",
                    "original_title_source_changed","title_view_unverified_wrapper","title_behaviour_source_unverified","scene_view_bad_culling_mask",
                    "scene_view_noncanonical_flag","scene_view_not_finite_float",
                    "stage_forest_unverified_script_payload",
                    "stage_forest_incompatible_reference_target","stage_forest_bad_serialized_reference"}
            phase=str(exc) if str(exc) in public else "unverified"
            print(f"Original title materializer: phase={phase} activation=false")
            return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
