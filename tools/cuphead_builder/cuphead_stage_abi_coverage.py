"""Count exact ABI evidence for the private original Root Pack forest.

This is an inventory, not a loader. Never substitutes a storage class, treats
a script name as an ABI, publishes the private gap details, or invents order.
"""
import argparse
from collections import Counter
from dataclasses import dataclass, field, replace
import hashlib
import json
from pathlib import Path

try:
    from . import cuphead_original_player_prefab_registry as registry
    from . import cuphead_prefab_binding as bind
    from .cuphead_levels_private_data import exclusive_write
    from .cuphead_prefab_engine_abi import probe_native_prefab_engine_sizes
    from .cuphead_stage_forest_binding import bind_forest, render_private_forest_source, verify_scene_forest_arm11, bind_source_scalars, source_direct_reference_contracts
    from .cuphead_stage_graph import stage_graph
    from .cuphead_stage_index import data_directory
    from .cuphead_stage_world_plan import build_plan, linked, refs, need, WorldPlanError
except ImportError:
    import cuphead_original_player_prefab_registry as registry
    import cuphead_prefab_binding as bind
    from cuphead_levels_private_data import exclusive_write
    from cuphead_prefab_engine_abi import probe_native_prefab_engine_sizes
    from cuphead_stage_forest_binding import bind_forest, render_private_forest_source, verify_scene_forest_arm11, bind_source_scalars, source_direct_reference_contracts
    from cuphead_stage_graph import stage_graph
    from cuphead_stage_index import data_directory
    from cuphead_stage_world_plan import build_plan, linked, refs, need, WorldPlanError


@dataclass(frozen=True)
class StageAbiCoverage:
    owner_count: int
    component_count: int
    root_count: int
    root_without_source_ordinal: int
    covered_native_rows: int
    covered_managed_rows: int
    managed_payload_unverified_rows: int
    script_identity_unverified_rows: int
    missing_native: tuple = field(repr=False)
    missing_managed: tuple = field(repr=False)

    def safe_counts(self):
        native_gap=sum(n for _,n in self.missing_native)
        managed_gap=sum(n for _,n in self.missing_managed)
        return dict(status="original_root_pack_abi_inventory",owner_count=self.owner_count,
                    component_count=self.component_count,root_count=self.root_count,
                    roots_missing_serialized_ordinal=self.root_without_source_ordinal,
                    covered_native_rows=self.covered_native_rows,
                    covered_managed_rows=self.covered_managed_rows,
                    managed_payload_unverified_rows=self.managed_payload_unverified_rows,
                    script_identity_unverified_rows=self.script_identity_unverified_rows,
                    missing_native_rows=native_gap,missing_native_types=len(self.missing_native),
                    missing_managed_rows=managed_gap,missing_managed_types=len(self.missing_managed),
                    all_wrapper_abis_verified=not (native_gap or managed_gap or self.script_identity_unverified_rows),
                    covers_admission=False,covers_component_state=False,covers_query_order=False)


def exact_script_key(node,nodes,serialized_file,mono_scripts):
    ptr=refs(node).get("/m_Script")
    if not isinstance(ptr,dict) or ptr.get("target_type")!="MonoScript":
        return None
    fid,pid=ptr.get("file_id"),ptr.get("path_id")
    if type(fid) is not int or type(pid) is not int or pid==0:
        return None
    if fid==0 and ptr.get("status")=="resolved_local":
        try:
            linked(ptr,nodes,{"MonoScript"})
        except WorldPlanError:
            return None
        namespace=serialized_file
    elif fid>0 and ptr.get("status")=="resolved_external":
        namespace=ptr.get("target_file")
        if (type(namespace) is not str or not namespace or namespace==serialized_file or
                "/" in namespace or chr(92) in namespace):
            return None
    else:
        return None
    v=mono_scripts.get((namespace,pid))
    if not (type(v) is tuple and len(v)==3 and all(type(s) is str for s in v) and v[0] and v[2]):
        return None
    return ("Assembly-CSharp.dll" if v[0]=="Assembly-CSharp" else v[0],v[1],v[2])


def inventory(graph,*,mono_scripts,proof,engine_sizes,stage_managed_capabilities=()):
    """Separate missing layout, unread identity, and missing authored state."""
    plan=build_plan(graph)
    nodes={n["path_id"]:n for n in graph["objects"]}
    managed=bind.managed_layout_index((proof.player_input,),proof.assembly_sha256)
    bind.register_authoritative_components(proof.capabilities,proof.assembly_sha256,managed)
    bind.register_authoritative_components(stage_managed_capabilities,proof.assembly_sha256,managed)
    need(type(mono_scripts) is dict and type(engine_sizes) is dict and set(engine_sizes)<=set(bind.ENGINE_TAGS)
         and all(bind.size_ok(n) for n in engine_sizes.values()),"stage_abi_invalid_native_catalog")
    missing_native,missing_managed=Counter(),Counter()
    known_native=known_managed=unread_identity=unread_payload=total_components=owner_count=0

    def native(kind):
        nonlocal known_native
        if kind in engine_sizes:
            known_native+=1
        else:
            missing_native[kind]+=1

    for root in plan["roots"]:
        for owner in root["owners"]:
            owner_count+=1
            native("GameObject")
            for component in owner["components"]:
                total_components+=1
                kind=component["type"]
                if kind!="MonoBehaviour":
                    native(kind)
                    continue
                node=nodes[component["path_id"]]
                if node["status"] not in ("decoded","script_generated"):
                    unread_payload+=1
                identity=exact_script_key(node,nodes,plan["serialized_file"],mono_scripts)
                if identity is None:
                    unread_identity+=1
                elif identity in managed:
                    known_managed+=1
                else:
                    missing_managed[identity]+=1
    need(owner_count+total_components==known_native+known_managed+unread_identity+
         sum(missing_native.values())+sum(missing_managed.values()),"stage_abi_partition_unverified")
    return StageAbiCoverage(owner_count,total_components,len(plan["roots"]),
                            sum(g["owners"][0]["root_order"] is None for g in plan["roots"]),
                            known_native,known_managed,unread_payload,unread_identity,
                            tuple(sorted(missing_native.items())),tuple(sorted(missing_managed.items())))


def authenticate_scene_extensions(graph,scripts,dll,proof):
    """Enroll only known raw-layout extensions that actually occur in the scene."""
    scopes=set()
    nodes={row["path_id"]:row for row in graph["objects"]}
    for row in graph["objects"]:
        if row["type"]=="MonoBehaviour":
            scope=exact_script_key(row,nodes,graph["serialized_file"],scripts)
            if scope is not None:
                scopes.add(scope)
    selected=[(token,registry.NESTED_CONFIG[token][0]) for token in registry.EXTENSION_CTORS
              if (registry.ASSEMBLY,"",registry.NESTED_CONFIG[token][0]) in scopes]
    if not selected:
        return proof
    meta=registry.Metadata(dll)
    try:
        extensions=[]
        for token,name in selected:
            try:
                layout=registry.nested_layout(meta,proof.assembly_sha256,token)
            except ValueError:
                continue  # Report genuinely unproven ABI, never a guessed wrapper.
            extensions.append((token,name,layout))
        return replace(proof,extensions=tuple(extensions))
    finally:
        meta.close()


def source_digest(path):
    need(path.is_file() and not path.is_symlink(),"stage_abi_unverified_input")
    with path.open("rb") as fh:
        return hashlib.file_digest(fh,"sha256").hexdigest()


def safe_storage_failure(exc):
    """Expose only fixed parser phases, never exception text or source values."""
    kind={AttributeError:"missing_metadata_attribute",TypeError:"invalid_metadata_shape",
          KeyError:"missing_metadata_key",IndexError:"metadata_index_out_of_range",
          OSError:"metadata_io_unavailable",ValueError:"invalid_metadata_value"}.get(type(exc),"internal_storage_error")
    path=[]
    trace=exc.__traceback__
    scope={"prove_observed_stage_storage":"storage_driver","__init__":"storage_initialization",
           "build":"managed_layout","resolve_reference":"reference_resolution",
           "parent_type_name":"reference_base_type","is_reference":"direct_reference_class",
           "nested_engine_reference":"nested_reference_class","prove_engine_object":"engine_reference_inheritance",
           "resolve_closed_container":"closed_reference_resolution","scoped":"signed_reference_scope",
           "prove_system_core_action":"signed_action_definition","identity":"assembly_identity",
           "field_shape":"field_signature","compare_canonical":"canonical_layout_agreement"}
    while trace is not None:
        frame=trace.tb_frame
        module=frame.f_globals.get("__name__","").rsplit(".",1)[-1]
        if module in ("cuphead_stage_managed_storage","cuphead_collision_layout"):
            marker=scope.get(frame.f_code.co_name)
            if marker and (not path or marker!=path[-1]):
                path.append(marker)
        trace=trace.tb_next
    return kind,(path[-1] if path else "unclassified_source")


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("installation",type=Path)
    output=p.add_mutually_exclusive_group()
    output.add_argument("--private-gaps",type=Path)
    output.add_argument("--private-structure-c",type=Path,
                        help="Generate a private ARM32 structure unit only if every source wrapper ABI is proven")
    p.add_argument("--verify-scene-managed-layouts",action="store_true")
    p.add_argument("--verify-structure-cc",help="Run the verified generated structure on a private ARM11 fixture")
    args=p.parse_args(argv)
    phase="source"
    try:
        data=data_directory(args.installation)
        managed=data/"Managed"
        need(managed.is_dir() and not managed.is_symlink(),"stage_abi_wrong_managed_directory")
        dll=managed/registry.ASSEMBLY
        scene=data/"level12"
        original=source_digest(dll)
        serialized=source_digest(scene)
        phase="managed_catalog"
        proof=registry.compose_player_registry(dll,original)
        phase="native_catalog"
        native=probe_native_prefab_engine_sizes()
        phase="scene_graph"
        scripts={}
        graph=stage_graph(args.installation,"12",generate_script_fields=True,private_scene_scripts=scripts)
        phase="scene_extensions"
        proof=authenticate_scene_extensions(graph,scripts,dll,proof)
        stage_storage=None
        if args.verify_scene_managed_layouts or args.private_structure_c or args.verify_structure_cc:
            phase="managed_scene_storage"
            try:
                from .cuphead_stage_managed_storage import prove_observed_stage_storage
            except ImportError:
                from cuphead_stage_managed_storage import prove_observed_stage_storage
            stage_storage=prove_observed_stage_storage(graph,scripts,dll,proof)
        need(original==source_digest(dll) and serialized==source_digest(scene),"stage_abi_source_changed")
        phase="inventory"
        out=inventory(graph,mono_scripts=scripts,proof=proof,engine_sizes=native,
                      stage_managed_capabilities=stage_storage.capabilities if stage_storage else ())
        if args.private_gaps:
            phase="private_output"
            exclusive_write(args.private_gaps,json.dumps({"missing_managed":out.missing_managed,
                "missing_native":out.missing_native,
                "unverified_stage_layouts":stage_storage.refusals if stage_storage else (),
                "private_stage_layout_refusal_details":stage_storage.private_refusal_details if stage_storage else ()},
                sort_keys=True).encode("utf-8"))
        complete=out.safe_counts()["all_wrapper_abis_verified"]
        structure_result="waiting_for_layouts" if args.verify_structure_cc else None
        reference_fixup_count=scalar_write_count=None
        level_event_slots=None
        if args.private_structure_c or (args.verify_structure_cc and complete):
            phase="private_structure_requires_complete_wrapper_abis"
            need(complete,"stage_abi_unproven_structure")
            phase="private_structure_binding"
            binding=dict(mono_scripts=scripts,managed_capabilities=(*proof.capabilities,*stage_storage.capabilities),
                         assembly_sha256=original,engine_sizes=native,player_input_layout=proof.player_input)
            batch=bind_forest(graph,**binding)
            contracts=source_direct_reference_contracts(graph,batch,stage_storage.layouts,original)
            if contracts:
                batch=bind_forest(graph,**binding,reference_contracts=contracts)
            reference_fixup_count=len(batch.fixups)
            batch=bind_source_scalars(graph,batch,stage_storage.layouts,original)
            scalar_write_count=len(batch.scalar_writes)
            try:
                from .cuphead_stats_level_events_proof import StatsLevelEventsError, prove_veggies_event_slots
            except ImportError:
                from tools.cuphead_builder.cuphead_stats_level_events_proof import StatsLevelEventsError, prove_veggies_event_slots
            exact_veggies=[layout for layout in stage_storage.layouts
                           if layout["authoritative_component"]["typedef_token"]==0x020002ed]
            level_event_slots=0
            if len(exact_veggies)==1:
                try:
                    prove_veggies_event_slots(exact_veggies[0],original)
                    level_event_slots=2
                except StatsLevelEventsError:
                    pass  # Do not invent offsets or fail unrelated verified layouts.
            if args.verify_structure_cc:
                try:
                    verify_scene_forest_arm11(batch,args.verify_structure_cc)
                except Exception:
                    structure_result="native_structure_unverified"
                else:
                    structure_result="arm11_structure_and_names_verified"
            if args.private_structure_c:
                phase="private_structure_output"
                exclusive_write(args.private_structure_c,render_private_forest_source(batch))
    except Exception as exc:
        report=dict(status="original_root_pack_abi_inventory_unverified",stage=phase)
        if phase=="managed_scene_storage":
            report["storage_error_category"],report["storage_error_phase"]=safe_storage_failure(exc)
        print(json.dumps(report))
        return 1
    result=out.safe_counts()
    if stage_storage:
        result.update(stage_storage.safe_counts())
    if reference_fixup_count is not None:
        result["native_direct_serialized_reference_fixups"]=reference_fixup_count
    if level_event_slots is not None:
        result["verified_native_level_event_slots"]=level_event_slots
    if scalar_write_count is not None:
        result["native_authored_scalar_writes"]=scalar_write_count
    if structure_result is not None:
        result["native_structure_materialization"]=structure_result
    print(json.dumps(result,sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
