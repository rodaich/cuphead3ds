"""Compile the real first game callback without invented object layouts."""
import argparse
import json
from pathlib import Path

from .cuphead_arm11_aot import emit_c,read_methods,Unsupported
from .cuphead_boot_statics_proof import prove_boot_statics
from .cuphead_collision_layout import Metadata
from .cuphead_first_awake_proof import prove_first_awake,AWAKE
from .cuphead_first_start_arm import emit_move_entry
from .cuphead_first_start_proof import (ENUMERATOR_TAG,FACTORY,ITERATOR_TAG,ITERATOR_NAME,
                                      factory_receipt,prove_first_start,prove_iterator_storage)
from .cuphead_original_boot_scene import file_sha
from .cuphead_persistent_awake_proof import prove_persistent_awake
from .cuphead_playerinput_layout import playerinput_layout_from_metadata
from .cuphead_stage_managed_storage import RawStorage,StageStorageError
from .cuphead_raycast_compile_probe import safe_frontier
from .cuphead_startup_prefab_source import OWNER,bound_resource,resource_receipt


def probe(assembly,methods_path,boot_scene,prefab,*,first_awake_source=None,prefab_awake_source=None,prefab_ui_layouts=None,structure_compiler=None,first_start_source=None,require_start_pipeline=False):
    pipeline_verified=False
    game=read_methods(methods_path,"Assembly-CSharp.dll")
    md=Metadata(assembly)
    try:
        digest=file_sha(assembly)
        first=prove_first_awake(md,game,boot_scene,digest)
        boot=prove_boot_statics(md,game)
        proof=dict(original_find_player_controllers_verified=True,
                   controller_type=0x020009d2,call_offset=1,first_awake=first,boot_statics=boot)
        external={}
        fields,object_sizes,bases,layout_refs={},{},{},{}
        layout_status="not requested"
        native_noise=None
        noise_awake=noise_structure=noise_asset_plan=noise_group_source=""
        activation_data=""
        prefab_abi=""
        ui_scalar_source=ui_ref_source=boot_structure_source=behaviour_source=""
        ui_scalar_count=ui_ref_count=behaviour_count=0
        if prefab is not None:
            if not (prefab.get("schema")=="cuphead-startup-prefab-source-v1" and
                    prefab.get("original_assembly_sha256")==digest and
                    prefab.get("owners") and prefab.get("resource_component") and
                    prefab.get("closed_resource_type")==OWNER and
                    prefab.get("resource_key")==bound_resource(md,game)):
                raise ValueError("first_awake_private_prefab_receipt_unverified")
            proof["boot_resource"]=resource_receipt()
            external["0x01000012"]="UnityEngine.GameObject"
            try:
                canonical=playerinput_layout_from_metadata(md,digest)
                raw=RawStorage(md,digest)
                for name in ("CupheadStartScene","Cuphead"):
                    layout=raw.build(("Assembly-CSharp.dll","",name),(canonical,))
                    fields.update(layout["fields"])
                    object_sizes.update(layout["object_sizes"])
                    bases.update(layout["inherited_prefixes"])
                    if name=="Cuphead" and prefab.get("activation_links"):
                        from .cuphead_boot_prefab_fixups import bind_activation_fixups,emit_fixups
                        try:
                            activation_data=emit_fixups(bind_activation_fixups(prefab,layout))
                        except (ValueError,KeyError,TypeError,Unsupported):
                            pass
                        print("Original startup prefab clone fixups:",
                              "authored slots compiled; execution=false" if activation_data else
                              "authored or CLR slots unverified; execution=false")
                    if name=="Cuphead" and prefab.get("noise_prefab"):
                        from .cuphead_boot_noise_source import emit_noise_resume,noise_slot,prove_noise_call
                        try:
                            prove_noise_call(md,game)
                            native_noise=emit_noise_resume(noise_slot(layout))
                        except (ValueError,KeyError,TypeError,Unsupported):
                            noise_status="unverified"
                        else:
                            noise_status="verified"
                        print("Original boot noise slot:",noise_status)
                        from .cuphead_boot_noise_awake import prove as prove_noise_awake,emit as emit_noise_awake
                        try:
                            prove_noise_awake(md,game)
                            noise_awake=emit_noise_awake(game)
                        except (ValueError,KeyError,TypeError,Unsupported) as exc:
                            allowed={"boot_noise_handler_original_awake_unverified","boot_noise_handler_base_unverified",
                                     "boot_noise_handler_static_unverified","boot_noise_pause_member_unverified",
                                     "boot_noise_pause_icall_unverified","boot_noise_audio_query_methodspec",
                                     "boot_noise_audio_query_type","boot_noise_audio_query_overload",
                                     "boot_noise_audio_query_scope","boot_noise_audio_query_wrapper","boot_noise_awake_wrong_core_call"}
                            print("Original boot AudioNoiseHandler Awake:",
                                  f"phase={str(exc) if str(exc) in allowed else 'raw_unverified'} execution=false")
                        else:
                            print("Original boot AudioNoiseHandler Awake:",
                                  "translated original callback; execution=false")
                    layout_refs.update((k,v) for k,v in layout["ref_types"].items() if k.startswith("0x02"))
                layout_status="verified canonical Cuphead and CupheadStartScene payloads"
            except StageStorageError as exc:
                layout_status="canonical payload unverified: "+str(exc)
            except (ValueError,KeyError,OSError):
                layout_status="canonical base payload unverified"
            if noise_awake and structure_compiler:
                from .cuphead_boot_noise_probe_fixture import verify_noise_clone
                from .cuphead_player_template_native import PlayerTemplateNativeError
                try:
                    verify_noise_clone("#define ORIGINAL_NOISE_AWAKE 1\n"+noise_awake,structure_compiler)
                except (ValueError,KeyError,TypeError,OSError,PlayerTemplateNativeError):
                    print("Original boot AudioNoiseHandler callback harness: failed; scene=false")
                else:
                    print("Original boot AudioNoiseHandler callback harness: ARM11 passed; scene=false")
            inventory=(prefab.get("noise_prefab") or {}).get("inventory")
            if (isinstance(inventory,(list,tuple)) and len(inventory)==11 and
                all(type(n) is int and -1<=n<=64 for n in inventory)):
                keys=("components","in_startup","transform","rect","audio","script","listener",
                      "animator","other","parent","children")
                print("Original boot AudioNoiseHandler inventory:",
                      " ".join(f"{k}={n}" for k,n in zip(keys,inventory)))
            noise_structure_status=prefab.get("noise_structure_status")
            allowed_noise_structure={"source_unverified","authored_fields_unverified","captured",
                "noise_leaf_unverified_component_inventory","noise_leaf_unverified_source","noise_leaf_unverified_component_owner",
                "noise_leaf_unverified_root_transform","noise_leaf_unverified_behaviour","noise_leaf_unverified_audio",
                "noise_leaf_source_changed","audio_curve_wrong_layout","audio_curve_wrong_key_layout",
                "audio_source_bad_i32","startup_prefab_required_edge_unverified"}
            noise_source=(prefab.get("noise_prefab") or {}).get("leaf")
            if native_noise and noise_source and noise_structure_status=="captured":
                from .cuphead_boot_noise_structure import native_plan,verify_arm11
                from .cuphead_prefab_engine_abi import probe_native_prefab_engine_sizes
                from .cuphead_player_template_native import PlayerTemplateNativeError
                try:
                    sizes=probe_native_prefab_engine_sizes()
                    canonical=playerinput_layout_from_metadata(md,digest)
                    layout=RawStorage(md,digest).build(("Assembly-CSharp.dll","","AudioNoiseHandler"),(canonical,))
                    proof_noise=layout["authoritative_component"]
                    if proof_noise["typedef_token"]!=0x020003ce or not proof_noise["inherits_verified_engine_monobehaviour"]:
                        raise ValueError("noise_leaf_unverified_managed_type")
                    manager_size=None
                    if noise_source.get("manager") is not None:
                        manager=RawStorage(md,digest).build(("Assembly-CSharp.dll","","AudioManagerComponent"),
                                                            (canonical,))["authoritative_component"]
                        if manager["typedef_token"]!=0x020003c9 or not manager["inherits_verified_engine_monobehaviour"]:
                            raise ValueError("noise_leaf_unverified_manager_type")
                        manager_size=manager["instance_payload_bytes"]
                    candidate=native_plan(noise_source,sizes["GameObject"],sizes["Transform"],
                                          proof_noise["instance_payload_bytes"],manager_size)
                except (ValueError,KeyError,TypeError,OSError,Unsupported):
                    noise_structure_status="layout_unverified"
                else:
                    noise_structure=candidate
                    noise_structure_status="source_emitted"
                    if structure_compiler:
                        try:
                            verify_arm11(noise_structure,structure_compiler)
                        except (ValueError,KeyError,TypeError,OSError,PlayerTemplateNativeError) as exc:
                            known={"private_player_arm11_compile_unavailable","private_player_arm11_compile_failed",
                                   "private_player_arm11_invalid_elf","private_player_arm11_execution_failed"}
                            noise_structure_status=str(exc) if str(exc) in known else "arm11_check_failed"
                        else:
                            noise_structure_status="structure_arm11_passed"
                allowed_noise_structure.add(noise_structure_status)
            safe_noise_status=(noise_structure_status if isinstance(noise_structure_status,str) and
                               noise_structure_status in allowed_noise_structure else "source_unverified")
            noise_receipt=prefab.get("noise_prefab") or {}
            topology=noise_receipt.get("topology_summary")
            if (isinstance(topology,list) and 1<=len(topology)<=16 and all(
                  isinstance(owner,list) and 1<=len(owner)<=48 and
                  all(type(class_id) is int and 0<=class_id<=2147483647 for class_id in owner)
                  for owner in topology) and sum(map(len,topology))<=48):
                print("Original boot AudioNoiseHandler descendants:",
                      f"owners={len(topology)} component_classes="+
                      ";".join(",".join(map(str,owner)) for owner in topology[1:]))
            from .cuphead_boot_noise_structure import NOISE_CHILD_SCRIPT_KINDS
            script_kinds=noise_receipt.get("child_script_categories")
            safe_kinds=set(NOISE_CHILD_SCRIPT_KINDS.values())|{"other","other_game_script"}
            if isinstance(script_kinds,list) and 1<=len(script_kinds)<=48 and all(
                  isinstance(k,str) and k in safe_kinds for k in script_kinds):
                print("Original boot AudioNoiseHandler child script categories:",",".join(script_kinds))
            manager_rows=noise_receipt.get("manager_authored")
            manager_status=noise_receipt.get("manager_status")
            if isinstance(manager_rows,dict):
                from .cuphead_boot_noise_manager import (LISTS,emit_group_plan,emit_source_storage,
                    emit_manager_constructor,emit_sound_group_constructor,prove_manager_constructor,
                    prove_source_storage,prove_sound_group_constructor,verify_managed_schema,
                    verify_manager_constructor,verify_sound_group_constructor)
                try:
                    verify_managed_schema(md,game)
                except (ValueError,KeyError,TypeError,Unsupported):
                    print("Original boot AudioNoiseHandler group manager: managed_schema_unverified execution=false")
                else:
                    print("Original boot AudioNoiseHandler group manager:",
                          " ".join(f"{key}={len(manager_rows[key])}" for key in LISTS)+
                          " authored_verified=true execution=false")
                    if noise_structure:
                        try:
                            noise_group_source=emit_group_plan(noise_source,manager_rows)
                            group_status="source_emitted"
                            if structure_compiler:
                                verify_arm11(noise_structure+noise_group_source,structure_compiler,group_plan=True)
                                group_status="typed_refs_arm11_passed"
                        except (ValueError,KeyError,TypeError,OSError,PlayerTemplateNativeError):
                            noise_group_source=""
                            group_status="native_plan_unverified"
                        print("Original boot AudioNoiseHandler group bindings:",
                              f"phase={group_status} managed_lists=false lifecycle=false")
                        if noise_group_source:
                            try:
                                manager_source_layout=prove_source_storage(md,game,digest)
                                manager_source=emit_source_storage(manager_source_layout)
                                phase="layout_verified"
                                if structure_compiler:
                                    verify_arm11(noise_structure+noise_group_source+manager_source,
                                                 structure_compiler,group_plan=True,source_storage=True)
                                    phase="source_rows_arm11_passed"
                            except (ValueError,KeyError,TypeError,OSError,AttributeError,Unsupported,
                                    PlayerTemplateNativeError) as exc:
                                label=str(exc)
                                safe={"boot_noise_source_decl_unverified","boot_noise_source_ctor_scope_unverified",
                                      "boot_noise_source_object_ctor_unverified","boot_noise_manager_bad_source_storage",
                                      "transform_list_original_body_disagrees_with_audit",
                                      "declared_reference_module_mismatch","linked_reference_identity_mismatch",
                                      "private_player_arm11_compile_failed","private_player_arm11_execution_failed"}
                                phase=label if label in safe else "source_rows_unverified"
                            else:
                                noise_group_source+=manager_source
                            print("Original boot AudioNoiseHandler managed Source:",
                                  f"phase={phase} managed_lists=false lifecycle=false")
                            if phase in ("layout_verified","source_rows_arm11_passed"):
                                from .cuphead_boot_noise_source_init import (prove as prove_source_init,
                                    emit as emit_source_init,verify_nondeferred)
                                try:
                                    prove_source_init(md,game)
                                    source_init=emit_source_init(game)
                                    init_status="original_metadata_verified"
                                    if structure_compiler:
                                        verify_nondeferred(game,manager_source_layout,structure_compiler)
                                        init_status="arm11_controlled_passed"
                                except (ValueError,KeyError,TypeError,AttributeError,Unsupported) as error:
                                    reason=str(error)
                                    init_status=reason if reason in {
                                        "boot_audio_source_init_provider_unverified","boot_audio_source_init_body_unverified",
                                        "transform_list_original_body_disagrees_with_audit",
                                        "transform_list_wrong_original_operand","transform_list_wrong_original_branch",
                                        "private_player_arm11_compile_failed","private_player_arm11_execution_failed"
                                    } else "original_link_unverified"
                                else:
                                    noise_group_source+=source_init
                                print("Original boot AudioNoiseHandler Source.Init:",
                                      f"phase={init_status} live_clip_provider=false deferred=false playback=false")
                                try:
                                    mono_methods=read_methods(methods_path,"mscorlib.dll")
                                    from .cuphead_boot_noise_source_remove import (prove as prove_source_remove,
                                        verify_native as verify_source_remove)
                                    try:
                                        prove_source_remove(md,mono_methods)
                                        remove_status="original_metadata_verified"
                                        if structure_compiler:
                                            verify_source_remove(mono_methods,structure_compiler)
                                            remove_status="arm11_controlled_passed"
                                    except (ValueError,KeyError,TypeError,AttributeError,Unsupported) as error:
                                        reason=str(error)
                                        remove_status=reason if reason in {
                                            "boot_audio_source_remove_mono_unverified",
                                            "transform_list_original_body_disagrees_with_audit",
                                            "transform_list_wrong_original_operand",
                                            "private_player_arm11_compile_failed","private_player_arm11_execution_failed"
                                        } else "original_link_unverified"
                                    print("Original boot AudioNoiseHandler Source.RemoveAt:",
                                          f"phase={remove_status} group_awake=false")
                                    group_bytes=prove_sound_group_constructor(md,game,mono_methods,digest)
                                    ctor=emit_sound_group_constructor(group_bytes,manager_source_layout)
                                    ctor_status="original_translation_emitted"
                                    if structure_compiler:
                                        verify_sound_group_constructor(ctor,group_bytes,manager_source_layout[0],
                                                                       structure_compiler)
                                        ctor_status="original_ctor_arm11_passed"
                                except (ValueError,KeyError,TypeError,OSError,AttributeError,Unsupported,
                                        PlayerTemplateNativeError) as exc:
                                    reasons={"boot_noise_sound_group_layout_unverified",
                                             "boot_noise_sound_group_local_unverified",
                                             "boot_noise_sound_group_base_unverified",
                                             "boot_noise_sound_group_list_layout_unverified",
                                             "private_player_arm11_compile_failed",
                                             "private_player_arm11_execution_failed"}
                                    ctor_status=str(exc) if str(exc) in reasons else "sound_group_ctor_unverified"
                                else:
                                    noise_group_source+=ctor
                                print("Original boot AudioNoiseHandler SoundGroup ctor:",
                                      f"phase={ctor_status} authored_lists=false lifecycle=false")
                                if ctor_status in ("original_translation_emitted","original_ctor_arm11_passed"):
                                    try:
                                        manager_shape=prove_manager_constructor(md,game,digest)
                                        manager_ctor=emit_manager_constructor(manager_shape)
                                        manager_ctor_status="original_translation_emitted"
                                        if structure_compiler:
                                            verify_manager_constructor(manager_ctor,manager_shape,structure_compiler)
                                            manager_ctor_status="original_ctor_arm11_passed"
                                    except (ValueError,KeyError,TypeError,OSError,AttributeError,Unsupported,
                                            PlayerTemplateNativeError) as exc:
                                        reasons={"boot_noise_manager_ctor_layout_unverified",
                                                 "boot_noise_manager_ctor_base_unverified",
                                                 "private_player_arm11_compile_failed",
                                                 "private_player_arm11_execution_failed"}
                                        manager_ctor_status=str(exc) if str(exc) in reasons else "manager_ctor_unverified"
                                    else:
                                        noise_group_source+=manager_ctor
                                    print("Original boot AudioNoiseHandler manager ctor:",
                                          f"phase={manager_ctor_status} authored_lists=false lifecycle=false")
            elif isinstance(manager_status,str):
                labels={"boot_noise_manager_wrong_list","boot_noise_manager_wrong_enum",
                        "boot_noise_manager_wrong_source_shape","boot_noise_manager_wrong_group_shape",
                        "boot_noise_manager_wrong_key","boot_noise_manager_wrong_payload",
                        "boot_noise_manager_wrong_component","boot_noise_manager_wrong_source_reference",
                        "dialoguer_script_schema_byte_extent_unverified"}
                print("Original boot AudioNoiseHandler group manager:",
                      f"phase={manager_status if manager_status in labels else 'unverified'} execution=false")
            audio_rows=noise_receipt.get("audio_proof") or ()
            status=noise_receipt.get("audio_status")
            audio_status=status if status in allowed_noise_structure else "unverified"
            if audio_rows:
                audio_status="source_verified"
                if structure_compiler:
                    from .cuphead_boot_noise_structure import verify_authored_audio
                    from .cuphead_player_template_native import PlayerTemplateNativeError
                    try:
                        verify_authored_audio(audio_rows,structure_compiler)
                    except (ValueError,KeyError,TypeError,OSError,PlayerTemplateNativeError) as exc:
                        allowed={"scalar_arm11_check_failed","curves_arm11_check_failed"}
                        audio_status=str(exc) if str(exc) in allowed else "arm11_check_failed"
                    else:
                        audio_status="scalar_curves_arm11_passed"
            print("Original boot AudioNoiseHandler audio proof:",
                  f"phase={audio_status} rows={len(audio_rows)} playback=false")
            asset_rows=noise_receipt.get("audio_assets") or ()
            if asset_rows:
                def asset_counts(kind):
                    links=[row.get(kind,{}) for row in asset_rows]
                    resolved=sum(link.get("status") in ("resolved_local","resolved_external") and
                                 link.get("identity") is not None for link in links)
                    null=sum(link.get("status")=="explicit_null" and link.get("identity") is None for link in links)
                    return f"{null}/{resolved}/{len(links)-null-resolved}"
                print("Original boot AudioNoiseHandler assets:",
                      f"rows={len(asset_rows)} clip_null_resolved_unknown={asset_counts('clip')} "
                      f"mixer_null_graph_unknown={asset_counts('mixer')} "
                      f"manifest={bool(noise_receipt.get('audio_manifest'))} playback=false")
            clip_decodes=noise_receipt.get("clip_decodes") or {}
            counts=[clip_decodes.get(k) for k in ("distinct","decoded","unverified")]
            if all(type(n) is int and 0<=n<=48 for n in counts) and counts[0]==counts[1]+counts[2]:
                print("Original boot AudioNoiseHandler PCM16:",
                      f"distinct={counts[0]} decoded={counts[1]} unverified={counts[2]} playback=false")
            noise_asset_plan=""
            if noise_source and noise_structure and noise_receipt.get("audio_manifest"):
                from .cuphead_boot_noise_structure import native_audio_asset_plan
                try:
                    noise_asset_plan=native_audio_asset_plan(noise_source,noise_receipt["audio_manifest"])
                except (ValueError,KeyError,TypeError,IndexError):
                    print("Original boot AudioNoiseHandler native asset plan: unverified")
                else:
                    print("Original boot AudioNoiseHandler native asset plan: emitted; audio_service=false")
            safe_links=("authored_null","resolved_source_only","unknown")
            status_counts=[]
            for key in ("clip","mixer"):
                statuses=[row.get("links",{}).get(key,{}).get("status") for row in audio_rows]
                status_counts.append("/".join(str(sum(s==label if label!="unknown" else s not in safe_links[:2]
                                                      for s in statuses)) for label in safe_links))
            print("Original boot AudioNoiseHandler structure:",
                  f"phase={safe_noise_status} owners={len((noise_source or {}).get('spatial',()))} "
                  f"audio={len(audio_rows)} clip_null_resolved_unknown={status_counts[0]} "
                  f"mixer_null_resolved_unknown={status_counts[1]} playback=false lifecycle=false")
            from .cuphead_boot_prefab_abi import prove as prove_abi,emit as emit_abi
            try:
                from UnityPy.enums import ClassIDType
                original_abi=prove_abi(prefab,md,digest,(playerinput_layout_from_metadata(md,digest),))
                counts=original_abi["counts"]
                ui=original_abi["linked_ui"]
                if prefab_ui_layouts is not None:
                    from .cuphead_levels_private_data import exclusive_write
                    receipt={"schema":"cuphead-original-startup-ui-layouts-v1",
                             "game_assembly_sha256":digest,
                             "root_source_sha256":prefab["root_source_sha256"],
                             "game_managed_refusals":original_abi["private_managed_refusals"],**ui}
                    exclusive_write(prefab_ui_layouts,json.dumps(receipt,separators=(",",":")).encode("utf-8"))
                print("Original startup prefab UI layouts:",
                      f"source_rows={ui['source_rows']} verified_rows={ui['verified_rows']} "
                      f"verified_types={len(ui['layouts'])} "
                      f"storage_bound={counts['foreign_ui_bound']} "+
                      ("gaps="+",".join(f"{k}:{v}" for k,v in sorted(ui["layout_gaps"].items()))+" "
                       if ui["layout_gaps"] else "")+
                      ("reference_families="+",".join(f"{k}:{v}" for k,v in sorted(ui["reference_families"].items()))+" "
                       if ui["reference_families"] else "")+"execution=false")
                safe_engine={x.name for x in ClassIDType}
                gaps=",".join(k+":"+str(n) for k,n in sorted(original_abi["engine_missing"].items())
                              if k in safe_engine)
                managed_gaps=",".join(k+":"+str(n) for k,n in sorted(original_abi["managed_missing"].items()))
                if all(r is not None for r in original_abi["components"]):
                    prefab_abi=emit_abi(original_abi)
                print("Original startup prefab component ABI:",
                      " ".join(f"{key}={counts[key]}" for key in (
                          "engine","managed","engine_unmapped","managed_unverified","foreign_script","foreign_ui_bound"))+
                      (f" builtin_gaps={gaps}" if gaps else "")+
                      (f" managed_gaps={managed_gaps}" if managed_gaps else "")+
                      (" managed_families="+",".join(f"{k}:{n}" for k,n in sorted(original_abi["managed_families"].items()))
                       if original_abi["managed_families"] else "")+
                      f" complete={'true' if prefab_abi else 'false'} execution=false")
                from .cuphead_boot_prefab_ui_state import bind as bind_ui,emit as emit_ui
                try:
                    authored=bind_ui(prefab,original_abi)
                    if authored.writes:
                        ui_scalar_source=emit_ui(authored)
                        ui_scalar_count=len(authored.writes)
                except (ValueError,KeyError,TypeError):
                    print("Original startup prefab UI scalars: source unverified; execution=false")
                else:
                    print("Original startup prefab UI scalars:",
                          f"components={authored.captured_component_count} writes={len(authored.writes)} "
                          f"unbound_words={authored.unbound_word_count} execution=false")
                from .cuphead_boot_prefab_ui_state import bind_links,emit_links
                try:
                    links=bind_links(prefab,original_abi)
                    if links[1]:
                        ui_ref_source=emit_links(links)
                        ui_ref_count=len(links[1])
                except (ValueError,KeyError,TypeError,Unsupported):
                    print("Original startup prefab UI refs: source unverified; execution=false")
                else:
                    print("Original startup prefab UI refs:",
                          f"writes={len(links[1])} unbound={links[2]} execution=false")
                if prefab_abi:
                    from .cuphead_boot_prefab_abi import emit_source_structure
                    boot_structure_source=emit_source_structure(prefab,original_abi,
                        scalar_rows=ui_scalar_count,reference_rows=ui_ref_count)
                if boot_structure_source:
                    from .cuphead_boot_prefab_behaviours import bind,emit
                    try:
                        behaviour_bound=bind(prefab,original_abi)
                        behaviour_source=emit(behaviour_bound)
                        behaviour_count=len(behaviour_bound[1])
                    except (ValueError,KeyError,TypeError):
                        pass
                    status=prefab.get("authored_behaviour_status")
                    safe={"verified","spatial_unverified","header_unverified","boot_behaviour_source_capacity",
                          "boot_behaviour_source_path","boot_behaviour_source_type","boot_behaviour_enabled_unverified",
                          "boot_behaviour_source_changed"}
                    print("Original startup prefab Behaviour headers:",
                          f"source_rows={behaviour_count} status={status if isinstance(status,str) and status in safe else 'unverified'} lifecycle=false")
                if boot_structure_source and activation_data and structure_compiler:
                    from .cuphead_boot_prefab_abi import execute_source_structure_arm11
                    from .cuphead_boot_prefab_spatial import emit_spatial,emit_canvas,emit_canvas_view
                    from .cuphead_player_template_native import PlayerTemplateNativeError
                    try:
                        spatial=(emit_spatial(prefab["spatial"]["rows"])+emit_canvas_view(prefab["canvas_view"])+
                                 emit_canvas(prefab["canvas"])).decode("ascii")
                        execute_source_structure_arm11(spatial+activation_data+prefab_abi+
                            ui_scalar_source+ui_ref_source+boot_structure_source+behaviour_source,structure_compiler,
                            owners=original_abi["owner_count"],components=len(original_abi["components"]),
                            scalar_rows=ui_scalar_count,reference_rows=ui_ref_count,behaviour_rows=behaviour_count)
                    except (ValueError,OSError,KeyError,TypeError,PlayerTemplateNativeError):
                        print("Original startup prefab native structure: ARM11 check failed; lifecycle=false")
                    else:
                        print("Original startup prefab native structure:",
                              f"owners={original_abi['owner_count']} components={len(original_abi['components'])} "
                              f"scalars={ui_scalar_count} refs={ui_ref_count} behaviours={behaviour_count} ARM11 passed; lifecycle=false")
                print("Original startup prefab source binding:",
                      "structural entry emitted; execution=false" if boot_structure_source else
                      "awaiting complete component ABI; execution=false")
            except (ValueError,KeyError,TypeError,OSError,Unsupported):
                print("Original startup prefab component ABI: source unverified; execution=false")
        # No synthetic receiver fields or provisional dry-slot ABI.
        refs={**layout_refs,"0x020003ed":"Cuphead","0x020003ee":"CupheadStartScene",
              "0x020009d2":"AbstractPlayerController",**external}
        def lower(root):
            try:
                emit_c(game,[root],ref_types=refs,external_types=external,fields=fields,
                       object_sizes=object_sizes,base_prefixes=bases,arena_ref_writes=True,
                       unity_registry=True,managed_strings=True,player_find_proof=proof)
            except Unsupported as exc:
                return safe_frontier(exc)
            return "original Awake closure translated; execution=false"
        first_result=lower(AWAKE)
        if first_awake_source is not None and prefab is not None:
            from .cuphead_first_awake_arm import bootstrap_key,emit_light_entry
            from .cuphead_levels_private_data import exclusive_write
            try:
                key=bootstrap_key(md,game,boot_scene,digest,prefab)
                exclusive_write(first_awake_source,emit_light_entry(game,key).encode("ascii"))
            except (ValueError,KeyError,TypeError,OSError,Unsupported):
                first_result="original scene Awake light entry source unverified; execution=false"
            else:
                first_result="original scene Awake and Init(true) translated; execution=false"
        prefab_result=None
        if prefab is not None:
            try:
                proof["persistent_awake"]=prove_persistent_awake(md,game)
            except (ValueError,KeyError,OSError):
                prefab_result="original persistence call sites unverified; execution=false"
            else:
                refs["0x02000afc"]="SceneLoader"
                prefab_result=lower(0x06000d96)
            if prefab_awake_source is not None:
                from .cuphead_boot_prefab_awake_arm import prove_prefix,emit_prefix,emit_complete
                from .cuphead_levels_private_data import exclusive_write
                try:
                    from .cuphead_boot_settings_source import raw_layout,emit_native
                    settings=emit_native(game,raw_layout(md,game,digest))
                except (ValueError,KeyError,TypeError,OSError,Unsupported):
                    settings=""
                print("Original boot SettingsData:", "constructor and Awake tail translated; execution=false"
                      if settings else "source unverified; execution=false")
                getter=""
                if settings:
                    from .cuphead_boot_settings_get import emit_getter,verify_raw
                    try:
                        getter=emit_getter(game,verify_raw(md,game))
                    except (ValueError,KeyError,TypeError,OSError,Unsupported,StopIteration) as exc:
                        allowed={"boot_settings_getter_original_body_unverified",
                                 "boot_settings_getter_raw_body_unverified",
                                 "boot_settings_getter_handler_unverified",
                                 "boot_settings_getter_catch_scope_unverified",
                                 "boot_settings_getter_catch_type_unverified"}
                        reason=str(exc) if str(exc) in allowed else "unverified"
                        print("Original boot SettingsData getter:",f"phase={reason} execution=false")
                    else:
                        print("Original boot SettingsData getter:",
                              "control flow translated; real services pending; execution=false")
                settings_io=""
                if settings:
                    from .cuphead_boot_settings_get import emit_io,verify_io
                    try:
                        settings_io=emit_io(verify_io(md,game))
                    except (ValueError,KeyError,TypeError,OSError,Unsupported,StopIteration):
                        pass
                    print("Original boot SettingsData IO:",
                          "original key and Save/Apply order translated; execution=false" if settings_io else
                          "key or source unverified; execution=false")
                try:
                    prove_prefix(md,game)
                    complete=emit_complete(game) if native_noise and settings else ""
                    from .cuphead_boot_prefab_abi import (emit_source_clone_admission,emit_source_clone_awake,
                                                          emit_source_resource_provider)
                    admission=emit_source_clone_admission() if boot_structure_source else ""
                    clone_awake=emit_source_clone_awake() if admission and complete else ""
                    resource=emit_source_resource_provider(prefab["resource_key"]) if clone_awake and behaviour_source else ""
                    exclusive_write(prefab_awake_source,(emit_prefix(game)+(native_noise or "")+noise_awake+noise_structure+noise_asset_plan+noise_group_source+settings+getter+
                        settings_io+complete+activation_data+prefab_abi+ui_scalar_source+ui_ref_source+
                        boot_structure_source+behaviour_source+admission+clone_awake+resource).encode("ascii"))
                    if resource:
                        print("Original startup prefab Resources: private binding emitted; authored restore pending; execution=false")
                except (ValueError,KeyError,TypeError,OSError,Unsupported):
                    prefab_result="original prefab Awake prefix source unverified; execution=false"
                else:
                    prefab_result=("original prefab Awake entry composed; runtime providers pending; execution=false"
                                   if complete else
                                   "original prefab Awake prefix and typed noise continuation translated; execution=false"
                                   if native_noise else
                                   "original prefab Awake prefix translated; noise continuation pending; execution=false")
        start_phase="managed_coroutine"
        try:
            prove_first_start(md,game,boot_scene,digest)
            start_phase="iterator_storage"
            iterator_fields,iterator_sizes=prove_iterator_storage(md,digest,move_fields=True)
            factory_refs={ITERATOR_TAG:ITERATOR_NAME,ENUMERATOR_TAG:"System.Collections.IEnumerator",
                          "0x020003ee":"CupheadStartScene","0x020009d2":"AbstractPlayerController"}
            factory_only={"original_find_player_controllers_verified":True,
                          "controller_type":0x020009d2,"call_offset":1,
                          "first_start_factory":factory_receipt()}
            try:
                factory=emit_c(game,[FACTORY],ref_types=factory_refs,fields=iterator_fields,object_sizes=iterator_sizes,
                       arena_ref_writes=True,unity_registry=True,player_find_proof=factory_only)
            except Unsupported as exc:
                start_status=safe_frontier(exc)
            else:
                start_phase="move_entry"
                entry=emit_move_entry(game,iterator_fields,iterator_sizes)
                start_status="original Start callback, factory and entry translated; execution=false"
                from .cuphead_first_start_fx_arm import prove as prove_fx,emit as emit_fx
                try:
                    prove_fx(md,game)
                    emitted=emit_fx(game)
                    if first_start_source is not None:
                        from .cuphead_stage_forest_binding import exclusive_write
                        from .cuphead_start_title_arm import prove as prove_title,emit as emit_title,verify_arm11 as verify_title
                        title=""
                        try:
                            settings_at=prove_title(md,game,digest)
                            title=emit_title(game,settings_at)
                        except (ValueError,KeyError,TypeError,AttributeError,OSError):
                            print("Original first Start title child: phase=unverified execution=false")
                        else:
                            if structure_compiler:
                                try:
                                    verify_title(title,settings_at,structure_compiler)
                                except (ValueError,KeyError,TypeError,ImportError,OSError):
                                    print("Original first Start title child: arm11=false execution=false")
                                else:
                                    print("Original first Start title child: arm11=true settings=fixture scene=false")
                        from .cuphead_start_fx_initialize_arm import prove as prove_fx_init,emit as emit_fx_init,verify_arm11 as verify_fx_init
                        fx_init=""
                        try:
                            prove_fx_init(md,game,digest)
                            fx_init=emit_fx_init(game)
                        except (ValueError,KeyError,TypeError,AttributeError,OSError):
                            print("Original first Start FX initialize: phase=unverified scene=false")
                        else:
                            if structure_compiler:
                                try:
                                    verify_fx_init(fx_init,structure_compiler)
                                except (ValueError,KeyError,TypeError,ImportError,OSError):
                                    print("Original first Start FX initialize: arm11=false scene=false")
                                else:
                                    print("Original first Start FX initialize: arm11=true services=fixture scene=false")
                        from .cuphead_start_fx_animation_arm import prove as prove_fx_anim,emit as emit_fx_anim,verify_arm11 as verify_fx_anim
                        fx_anim=""
                        if fx_init:
                            try:
                                prove_fx_anim(md,game,digest,initializer_verified=True)
                                fx_anim=emit_fx_anim(game)
                            except (ValueError,KeyError,TypeError,AttributeError,OSError):
                                print("Original first Start FX animation: phase=unverified scene=false")
                            else:
                                if structure_compiler:
                                    try:
                                        verify_fx_anim(fx_anim,structure_compiler)
                                    except (ValueError,KeyError,TypeError,ImportError,OSError):
                                        print("Original first Start FX animation: arm11=false scene=false")
                                    else:
                                        print("Original first Start FX animation: arm11=true clock_rng=fixture scene=false")
                        from .cuphead_start_fonts_arm import prove as prove_fonts,emit as emit_fonts,verify_arm11 as verify_fonts
                        fonts=""
                        try:
                            font_count=prove_fonts(md,game,digest)
                            fonts=emit_fonts(game,font_count)
                        except (ValueError,KeyError,TypeError,AttributeError,OSError):
                            print("Original first Start font waits: phase=unverified scene=false")
                        else:
                            if structure_compiler:
                                try:
                                    verify_fonts(fonts,structure_compiler)
                                except (ValueError,KeyError,TypeError,ImportError,OSError):
                                    print("Original first Start font waits: arm11=false scene=false")
                                else:
                                    print("Original first Start font waits: arm11=true font_handles=fixture scene=false")
                        from .cuphead_start_font_dispatch_arm import prove as prove_font_dispatch,emit as emit_font_dispatch,verify_arm11 as verify_font_dispatch
                        font_dispatch=""
                        if fonts:
                            try:
                                font_routes=prove_font_dispatch(md,game,digest,waits_verified=True)
                                font_dispatch=emit_font_dispatch(font_routes)
                            except (ValueError,KeyError,TypeError,AttributeError,OSError):
                                print("Original first Start font dispatch: phase=unverified scene=false")
                            else:
                                if structure_compiler:
                                    try:
                                        verify_font_dispatch(font_dispatch,structure_compiler)
                                    except (ValueError,KeyError,TypeError,ImportError,OSError):
                                        print("Original first Start font dispatch: arm11=false scene=false")
                                    else:
                                        print("Original first Start font dispatch: arm11=true legacy=20 tmp=30 requests=fixture scene=false")
                        original_start=factory+entry+emitted+title+fx_init+fx_anim+fonts+font_dispatch
                        flow_emitted=bool(title and fx_init and fx_anim and fonts and font_dispatch)
                        if flow_emitted:
                            from .cuphead_boot_start_flow_arm import emit as emit_flow,verify_arm11 as verify_flow
                            original_start+=emit_flow()
                            if structure_compiler:
                                try:
                                    verify_flow(original_start,settings_at,structure_compiler)
                                except (ValueError,KeyError,TypeError,ImportError,OSError):
                                    print("Original first Start flow: arm11=false scene=false")
                                else:
                                    print("Original first Start flow: arm11=true through_pc8=true services=fixture scene=false")
                        if fx_init:
                            from .cuphead_start_fx_render_arm import prove as prove_fx_render,emit as emit_fx_render,verify_arm11 as verify_fx_render
                            try:
                                render_plan=prove_fx_render(md,game,digest,initializer_verified=True)
                                fx_render=emit_fx_render(*render_plan)
                            except (ValueError,KeyError,TypeError,AttributeError,OSError):
                                print("Original first Start FX render commands: phase=unverified scene=false")
                            else:
                                original_start+=fx_render
                                if structure_compiler:
                                    try:
                                        verify_fx_render(fx_render,*render_plan[1:],structure_compiler)
                                    except (ValueError,KeyError,TypeError,ImportError,OSError):
                                        print("Original first Start FX render commands: arm11=false scene=false")
                                    else:
                                        print("Original first Start FX render commands: arm11=true renderer=fixture scene=false")
                        loaded=full_init=preload=""
                        from .cuphead_start_loaded_arm import prove as prove_loaded,emit as emit_loaded,verify_arm11 as verify_loaded
                        try:
                            loaded_owners=prove_loaded(md,game,digest)
                            loaded=emit_loaded(game,loaded_owners)
                        except (ValueError,KeyError,TypeError,AttributeError,OSError):
                            print("Original first Start loaded waits: phase=unverified scene=false")
                        else:
                            original_start+=loaded
                            if structure_compiler:
                                try:
                                    verify_loaded(loaded,loaded_owners,structure_compiler)
                                except (ValueError,KeyError,TypeError,ImportError,OSError):
                                    print("Original first Start loaded waits: arm11=false scene=false")
                                else:
                                    print("Original first Start loaded waits: arm11=true through_pc12=true services=fixture scene=false")
                        from .cuphead_boot_full_init_arm import prove as prove_full_init,emit as emit_full_init,verify_arm11 as verify_full_init
                        try:
                            full_init_layout=prove_full_init(md,game,digest,boot_statics_verified=True)
                            full_init=emit_full_init(game,*full_init_layout)
                        except (ValueError,KeyError,TypeError,AttributeError,OSError):
                            print("Original full Cuphead.Init(false): phase=unverified scene=false")
                        else:
                            original_start+=full_init
                            if structure_compiler:
                                try:
                                    verify_full_init(full_init,*full_init_layout,structure_compiler)
                                except (ValueError,KeyError,TypeError,ImportError,OSError):
                                    print("Original full Cuphead.Init(false): arm11=false scene=false")
                                else:
                                    print("Original full Cuphead.Init(false): arm11=true services=fixture scene=false")
                        from .cuphead_boot_manager_instances import prove as prove_managers,emit as emit_managers,verify_arm11 as verify_managers
                        try:
                            prove_managers(md,game,digest)
                            managers=emit_managers(game)
                        except (ValueError,KeyError,TypeError,AttributeError,OSError):
                            print("Original boot manager instances: phase=unverified interface_init=false")
                        else:
                            original_start+=managers
                            if structure_compiler:
                                try:
                                    verify_managers(managers,structure_compiler)
                                except (ValueError,KeyError,TypeError,ImportError,OSError):
                                    print("Original boot manager instances: arm11=false interface_init=false")
                                else:
                                    print("Original boot manager instances: arm11=true online_and_plm=true interface_init=false")
                            from .cuphead_boot_plm import prove as prove_plm,emit as emit_plm,verify_arm11 as verify_plm
                            try:
                                prove_plm(md,game,digest,managers_verified=True)
                                plm=emit_plm(game)
                            except (ValueError,KeyError,TypeError,AttributeError,OSError):
                                print("Original boot PLM interface: phase=unverified native_events=false")
                            else:
                                original_start+=plm
                                if structure_compiler:
                                    try:
                                        verify_plm(managers+plm,structure_compiler)
                                    except (ValueError,KeyError,TypeError,ImportError,OSError):
                                        print("Original boot PLM interface: arm11=false native_events=false")
                                    else:
                                        print("Original boot PLM interface: arm11=true subscriptions=4 native_events=false")
                        from .cuphead_boot_player_manager import prove as prove_player_awake,emit as emit_player_awake
                        try:
                            prove_player_awake(md,game,read_methods(methods_path,"mscorlib.dll"),digest)
                            player_awake=emit_player_awake(game)
                        except (ValueError,KeyError,TypeError,AttributeError,OSError):
                            print("Original boot PlayerManager Awake: phase=unverified rewired_provider=false")
                        else:
                            original_start+=player_awake
                            print("Original boot PlayerManager Awake: complete_body=true rewired_provider=false")
                        from .cuphead_start_preload_arm import (PreloadProofError,prove as prove_preload,
                                                                emit as emit_preload,verify_arm11 as verify_preload)
                        try:
                            preload=emit_preload(prove_preload(md,game,digest))
                        except PreloadProofError as exc:
                            print(f"Original first Start title scene handoff: phase={exc.phase.value} scene=false")
                        except (ValueError,KeyError,TypeError,AttributeError,OSError):
                            print("Original first Start title scene handoff: phase=emission scene=false")
                        else:
                            original_start+=preload
                            if structure_compiler:
                                try:
                                    verify_preload(preload,structure_compiler)
                                except (ValueError,KeyError,TypeError,ImportError,OSError):
                                    print("Original first Start title scene handoff: arm11=false scene=false")
                                else:
                                    print("Original first Start title scene handoff: arm11=true index=1 mode=0 services=fixture scene=false")
                        if flow_emitted and loaded and full_init and preload:
                            from .cuphead_boot_start_flow_arm import emit_pipeline
                            original_start+=emit_pipeline()
                            if structure_compiler:
                                try:
                                    verify_flow(original_start,settings_at,structure_compiler,full_layout=full_init_layout)
                                except (ValueError,KeyError,TypeError,ImportError,OSError):
                                    print("Original first Start full pipeline: arm11=false scene=false")
                                else:
                                    pipeline_verified=True
                                    print("Original first Start full pipeline: arm11=true scene1_request=true services=fixture scene=false")
                        exclusive_write(first_start_source,original_start.encode("ascii"))
                except (KeyError,ValueError,TypeError,AttributeError,OSError):
                    print("Original first Start FX continuation: phase=unverified execution=false")
                else:
                    print("Original first Start FX continuation: state2_arm11_source=true "
                          "resource_providers_bound=false execution=false")
        except (ValueError,KeyError,OSError,Unsupported) as exc:
            safe={
                "first_start_raw_start","first_start_raw_factory","first_start_raw_ctor","first_start_raw_move",
                "first_start_raw_dependency","first_start_original_body_unverified","first_start_original_call_unverified",
                "first_start_original_edge_unverified",
                "first_start_wrong_engine_ref","first_start_wrong_monoclr_enumerator","first_start_wrong_signature_types",
                "first_start_wrong_engine_overload","first_start_wrong_iterator_type","first_start_iterator_storage_root_unverified",
                "first_start_iterator_fields_unverified","first_start_iterator_layout_unverified","first_start_bad_move_layout",
            }
            label=str(exc) if isinstance(exc,ValueError) and str(exc) in safe else start_phase
            start_status=f"phase={label} original coroutine source bindings unverified; execution=false"
        if require_start_pipeline and not pipeline_verified:
            raise ValueError("startup_managed_slice_pipeline")
        return first_result,prefab_result,layout_status,start_status
    finally:
        md.close()


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original_assembly",type=Path)
    parser.add_argument("managed_methods",type=Path)
    parser.add_argument("boot_scene",type=Path)
    parser.add_argument("--prefab",type=Path)
    parser.add_argument("--private-first-awake-source",type=Path)
    parser.add_argument("--private-first-start-source",type=Path)
    parser.add_argument("--private-prefab-awake-source",type=Path)
    parser.add_argument("--private-prefab-ui-layouts",type=Path)
    parser.add_argument("--structure-arm11-compiler")
    args=parser.parse_args(argv)
    try:
        boot=json.loads(args.boot_scene.read_text(encoding="utf-8"))
        prefab=json.loads(args.prefab.read_text(encoding="utf-8")) if args.prefab else None
        result,prefab_result,layout_status,start_status=probe(args.original_assembly,args.managed_methods,boot,prefab,
            first_awake_source=args.private_first_awake_source,prefab_awake_source=args.private_prefab_awake_source,
            prefab_ui_layouts=args.private_prefab_ui_layouts,structure_compiler=args.structure_arm11_compiler,
            first_start_source=args.private_first_start_source)
    except (ValueError,OSError,KeyError,TypeError):
        print("Original first Awake: source bindings unverified; execution=false")
        return 1
    print("Original first Awake:",result)
    print("Original startup layout:",layout_status)
    print("Original first Start:",start_status)
    if prefab_result is not None:
        print("Original startup prefab Awake:",prefab_result)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
