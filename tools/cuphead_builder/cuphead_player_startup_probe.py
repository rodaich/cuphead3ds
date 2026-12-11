"""Private compile-only probe for the untouched original player startup."""
import argparse
from tools.cuphead_builder.cuphead_chalice_history_proof import prove_chalice_history
from tools.cuphead_builder.cuphead_dice_palace_static_proof import prove_dice_palace_statics
from tools.cuphead_builder.cuphead_triggers_static_proof import prove_triggers_statics
from tools.cuphead_builder.cuphead_dlc_statics_proof import prove_dlc_statics
from tools.cuphead_builder.cuphead_boot_statics_proof import prove_boot_statics
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
import io
import json
from pathlib import Path
import shlex
import struct
import subprocess
import sys
import tempfile

try:
    from . import cuphead_arm11_aot as aot, cuphead_coin_progress_aot as coin
    from .cuphead_stats_level_events_proof import prove as prove_stats_level_events, prove_invincibility_layout, prove_level_action_dispatch, prove_veggies_loss_virtual
    from . import cuphead_level_manager_aot as level_progress
    from .cuphead_collision_layout import Metadata
    from .cuphead_player_find_binding import GAME, ROOT, prove_player_find_binding
    from .cuphead_player_deferred_destroy_proof import OriginalDeferredDestroyError, prove_original_deferred_destroy
    from .cuphead_raycast_compile_probe import dry_slots, safe_frontier
    from .cuphead_playerdata_save_index_proof import SaveIndexProofError, prove_original_playerdata_save_index
    from .cuphead_playerdata_slot_proof import SaveSlotProofError, prove_save_slot
    from .cuphead_playerdata_layout import PlayerDataLayoutError, prove_playerdata_layout, puzzle_layout_receipt
    from .cuphead_playerdata_child_layout import ChildLayoutError, prove_playerdata_child_layouts
    from .cuphead_playerdata_list_proof import CLR, PlayerDataListProofError, prove_playerdata_lists
    from .cuphead_puzzle_random_proof import CORE, PuzzleRandomProofError, prove_original_puzzle_random
    from .cuphead_playerid_format_proof import prove_playerid_format
    from .cuphead_player_object_name_proof import prove_original_controller_object_name
    from .cuphead_player_manager_store_proof import prove_player_manager_store
    from .cuphead_player_death_slot_proof import prove_player_death_slot
    from .cuphead_player_death_event_proof import prove_player_death_field_abi
    from .cuphead_player_mugman_flag_proof import prove_player_mugman_flag
    from .cuphead_player_startdead_proof import prove_player_startdead
    from .cuphead_plane_player_activation_proof import prove_plane_player_activation
    from .cuphead_plane_player_startdead_proof import prove_plane_player_startdead
    from .cuphead_arcade_player_death_proof import prove_arcade_player_death
    from .cuphead_level_player_death_proof import prove_level_player_death
    from .cuphead_ground_center_offset_proof import PHYSICS as CENTER_PHYSICS, prove_ground_center_offset, prove_ground_center_vector3
    from .cuphead_ground_center_component_proof import prove_ground_center_components
    from .cuphead_pause_state_proof import prove_pause_state
    from .cuphead_pause_children_proof import prove_pause_children
    from .cuphead_plane_player_death_proof import prove_plane_player_death
    from .cuphead_player_camera_levelinit_proof import prove as prove_camera_levelinit
    from .cuphead_level_player_sprite_links_proof import prove_level_player_sprite_links
    from .cuphead_player_animation_layout import layout_from_metadata as prove_animation_layout
    from .cuphead_player_startdead_position_proof import prove_player_startdead_position
    from .cuphead_player_death_factory_proof import prove_player_death_factory
    from .cuphead_player_revive_slots_proof import prove_player_revive_slots
    from .cuphead_player_revive_position_proof import prove_player_revive_position
    from .cuphead_player_weapon_levelinit_proof import prove_player_weapon_levelinit_consumer
    from .cuphead_weapon_prefabs_enum_proof import prove_weapon_prefabs_enum
    from .cuphead_weapon_prefabs_dictionary_proof import prove_weapon_prefabs_dictionary
    from .cuphead_player_death_effect_layout import prove_player_revive_event_abi
    from .cuphead_playerinventory_layout import PlayerInventoryLayoutError, enroll_inventory_startup, prove_inventory_startup
    from .cuphead_transform_list_proof import TransformListProofError
    from .cuphead_progress_startup_sites import prove_original_progress_startup
    from .cuphead_level_progress_managers import ProgressManagerError
    from .cuphead_playerdata_dialogue_proof import DialogueProofError, prove_playerdata_dialogue
    from .cuphead_dialoguer_initialize_proof import prove_dialoguer_initialize
except ImportError:
    import cuphead_arm11_aot as aot
    from tools.cuphead_builder.cuphead_stats_level_events_proof import prove as prove_stats_level_events, prove_invincibility_layout, prove_level_action_dispatch, prove_veggies_loss_virtual
    from tools.cuphead_builder import cuphead_coin_progress_aot as coin
    from tools.cuphead_builder import cuphead_level_manager_aot as level_progress
    from cuphead_collision_layout import Metadata
    from cuphead_player_find_binding import GAME, ROOT, prove_player_find_binding
    from cuphead_player_deferred_destroy_proof import OriginalDeferredDestroyError, prove_original_deferred_destroy
    from cuphead_raycast_compile_probe import dry_slots, safe_frontier
    from cuphead_playerdata_save_index_proof import SaveIndexProofError, prove_original_playerdata_save_index
    from cuphead_playerdata_slot_proof import SaveSlotProofError, prove_save_slot
    from cuphead_playerdata_layout import PlayerDataLayoutError, prove_playerdata_layout, puzzle_layout_receipt
    from cuphead_playerdata_child_layout import ChildLayoutError, prove_playerdata_child_layouts
    from cuphead_playerdata_list_proof import CLR, PlayerDataListProofError, prove_playerdata_lists
    from cuphead_puzzle_random_proof import CORE, PuzzleRandomProofError, prove_original_puzzle_random
    from cuphead_playerid_format_proof import prove_playerid_format
    from cuphead_player_object_name_proof import prove_original_controller_object_name
    from cuphead_player_manager_store_proof import prove_player_manager_store
    from cuphead_player_death_slot_proof import prove_player_death_slot
    from cuphead_player_death_event_proof import prove_player_death_field_abi
    from cuphead_player_mugman_flag_proof import prove_player_mugman_flag
    from cuphead_player_startdead_proof import prove_player_startdead
    from cuphead_plane_player_activation_proof import prove_plane_player_activation
    from cuphead_plane_player_startdead_proof import prove_plane_player_startdead
    from cuphead_arcade_player_death_proof import prove_arcade_player_death
    from cuphead_level_player_death_proof import prove_level_player_death
    from cuphead_ground_center_offset_proof import PHYSICS as CENTER_PHYSICS, prove_ground_center_offset, prove_ground_center_vector3
    from cuphead_ground_center_component_proof import prove_ground_center_components
    from cuphead_pause_state_proof import prove_pause_state
    from cuphead_pause_children_proof import prove_pause_children
    from cuphead_plane_player_death_proof import prove_plane_player_death
    from cuphead_player_camera_levelinit_proof import prove as prove_camera_levelinit
    from cuphead_level_player_sprite_links_proof import prove_level_player_sprite_links
    from cuphead_player_animation_layout import layout_from_metadata as prove_animation_layout
    from cuphead_player_startdead_position_proof import prove_player_startdead_position
    from cuphead_player_death_factory_proof import prove_player_death_factory
    from cuphead_player_revive_slots_proof import prove_player_revive_slots
    from cuphead_player_revive_position_proof import prove_player_revive_position
    from cuphead_player_weapon_levelinit_proof import prove_player_weapon_levelinit_consumer
    from cuphead_weapon_prefabs_enum_proof import prove_weapon_prefabs_enum
    from cuphead_weapon_prefabs_dictionary_proof import prove_weapon_prefabs_dictionary
    from cuphead_player_death_effect_layout import prove_player_revive_event_abi
    from cuphead_playerinventory_layout import PlayerInventoryLayoutError, enroll_inventory_startup, prove_inventory_startup
    from cuphead_transform_list_proof import TransformListProofError
    from cuphead_progress_startup_sites import prove_original_progress_startup
    from cuphead_level_progress_managers import ProgressManagerError
    from cuphead_playerdata_dialogue_proof import DialogueProofError, prove_playerdata_dialogue
    from cuphead_dialoguer_initialize_proof import prove_dialoguer_initialize


def enroll_map_startup(proof, fields, refs, object_sizes, provisional_fields=None):
    """Enroll only MapDataManager; other constructors need their own runtime."""
    owner = aot.MAP_PROGRESS_OWNER
    layout = proof["layouts"]
    map_fields = {key: val for key, val in layout["fields"].items() if val["owner_token"] == owner}
    # Check the whole update before changing any of the caller's tables.
    updates = ((fields, map_fields), (refs, {owner: "MapDataManager"}),
               (object_sizes, {owner: layout["object_sizes"][owner]}))
    provisional_fields = provisional_fields or {}
    shape_keys = ("owner", "owner_token", "symbol", "signature_hex")
    def conflict(table, key, val):
        if key not in table or table[key] == val:
            return False
        old = provisional_fields.get(key)
        # Only the unchanged provisional rows from this invocation's original
        # metadata index are eligible for replacement. Never accept a different
        # identity, scope, signature, or competing authoritative layout.
        return not (table is fields and old is not None and table[key] == old
                    and all(old.get(k) == val.get(k) for k in shape_keys))
    if any(conflict(table, key, val) for table, changed in updates for key, val in changed.items()):
        raise ProgressManagerError("progress_startup_map_layout_conflict")
    for table, changed in updates:
        table.update(changed)


def enroll_camera_layout(layout,fields,refs,sizes,prefixes):
    """Bind local layout without promoting storage-only TypeRefs into the AOT ABI."""
    local={tok:name for tok,name in layout["ref_types"].items() if tok.startswith("0x02")}
    aot.require(local.get("0x02000ac3")=="PlayerCameraController" and
                all(refs.get(tok,name)==name for tok,name in local.items()),
                "camera startup has conflicting local types")
    fields.update(layout["fields"])
    refs.update(local)
    sizes.update(layout["object_sizes"])
    prefixes.update(layout["inherited_prefixes"])


def safe_compiler_site(exc):
    """Coordinates of the trusted compiler source, not those of the game."""
    trace=exc.__traceback__
    line=None
    while trace is not None:
        frame=trace.tb_frame
        if frame.f_globals is vars(aot) and frame.f_code is not aot.require.__code__:
            line=trace.tb_lineno
        trace=trace.tb_next
    return f"; compiler source line {line}" if type(line) is int and 0<line<=100_000 else ""


def probe(folder,dll,compiler,private_original=None):
    index=json.loads((folder/"CUPHEAD-MANAGED-TYPE-INDEX.json").read_text(encoding="utf-8"))
    methods=aot.read_methods(folder/"CUPHEAD-MANAGED-METHODS.jsonl",GAME)
    binding=prove_player_find_binding(dll,folder,verify_arrays=True)
    try:
        binding["save_index"]=prove_original_playerdata_save_index(dll,folder)
    except SaveIndexProofError:
        # Independent raw test reports the reason; never bind a default index.
        pass
    try:
        cleanup=prove_original_deferred_destroy(dll,folder)
    except OriginalDeferredDestroyError:
        # The independent original fixture reports the failure. Keep this
        # compile-only probe useful without substituting an immediate destroy.
        cleanup=None
    object_sizes={}
    weapon_rejection=None

    map_progress=None
    dialogue_progress=None
    md=Metadata(dll)
    try:
        fields,refs,prefixes=dry_slots(index,md.game.net.mdtables)
        if "level_current" in binding:
            try:
                binding["stats_level_events"]=prove_stats_level_events(md,methods)
            except (ValueError,KeyError,OSError):
                pass  # The separate linked original check reports refusals; never emit an unproved delegate.
        try:
            binding["stats_invincibility"]=prove_invincibility_layout(md,methods)
        except (ValueError,KeyError,OSError):
            pass  # Leave the original static accesses unsupported if provenance is missing.
        if {"stats_level_events","stats_invincibility"}<=binding.keys():
            try:
                prove_level_action_dispatch(md,methods)
                binding["veggies_stats_loss"]=prove_veggies_loss_virtual(md,methods)
            except (ValueError,KeyError,OSError):
                pass  # No virtual dispatch outside the proved original Root Pack type.
        try:
            binding["stats_chalice_history"]=prove_chalice_history(md,methods)
        except (ValueError,KeyError,OSError):
            pass  # Never substitute serialized or cold default character state.
        try:
            binding["dice_palace_statics"]=prove_dice_palace_statics(md,methods)
        except (ValueError,KeyError,OSError):
            pass  # The linked proof check tracks any refusal; no guessed class state.
        try:
            binding["triggers_statics"]=prove_triggers_statics(md,methods)
        except (ValueError,KeyError,OSError):
            pass  # Preserve original thresholds and lack of class-init authority.
        try:
            binding["dlc_statics"]=prove_dlc_statics(md,methods)
        except (ValueError,KeyError,OSError):
            pass  # No invented achievement key or platform fallback.
        try:
            binding["boot_statics"]=prove_boot_statics(md,methods)
        except (ValueError,KeyError,OSError):
            pass  # No counterfeit boot instance or progression flags.
        provisional_map_fields={k: dict(f) for k,f in fields.items() if f["owner_token"]==aot.MAP_PROGRESS_OWNER}
        if "save_index" in binding:
            try:
                binding["save_slot"] = prove_save_slot(md,md.game.net.mdtables,methods)
            except SaveSlotProofError:
                pass  # Separate private CI test identifies the refusal.
        if "save_slot" in binding:
            try:
                layout=prove_playerdata_layout(md,md.game.net.mdtables,methods)
                binding["puzzle_layout"]=puzzle_layout_receipt(layout)
                # Only raw-proven layouts below may be allocated in this dry probe.
                fields.update(layout["fields"])
                object_sizes.update(layout["object_sizes"])
                mono=aot.read_methods(folder/"CUPHEAD-MANAGED-METHODS.jsonl",CLR)
                try:
                    binding["playerdata_lists"]=prove_playerdata_lists(md,md.game.net.mdtables,methods,mono)
                except PlayerDataListProofError:
                    pass  # Never bind a collection by name or unchecked audit metadata.
                if "playerdata_lists" in binding:
                    try:
                        core=aot.read_methods(folder/"CUPHEAD-MANAGED-METHODS.jsonl",CORE)
                        binding["puzzle_random"]=prove_original_puzzle_random(md,methods,core)
                    except (PuzzleRandomProofError, TransformListProofError, ValueError, KeyError, OSError):
                        pass  # No provider bound from a refused native range proof.
                try:
                    inventory=prove_inventory_startup(md,methods,mono)
                except (PlayerInventoryLayoutError,TransformListProofError,PlayerDataLayoutError,PlayerDataListProofError):
                    pass  # The raw fixture reports the refusal; this leaves native allocation unbound.
                else:
                    enroll_inventory_startup(inventory,fields,refs,object_sizes)
                    binding["inventory"]=inventory
                try:
                    child_layouts=prove_playerdata_child_layouts(md,md.game.net.mdtables)
                except ChildLayoutError:
                    pass  # Separate private CI test reports a raw refusal.
                else:
                    fields.update(child_layouts["fields"])
                    object_sizes.update(child_layouts["object_sizes"])
                try:
                    progress=prove_original_progress_startup(md,methods,mono)
                    enroll_map_startup(progress,fields,refs,object_sizes,provisional_map_fields)
                except (ProgressManagerError, PlayerInventoryLayoutError, TransformListProofError,
                        PlayerDataLayoutError, PlayerDataListProofError):
                    pass  # The dedicated raw fixture reports why the Map binding was refused.
                else:
                    map_progress=progress
                if private_original is not None:
                    try:
                        dialogue_progress=prove_playerdata_dialogue(md,methods,mono)
                    except (DialogueProofError,TransformListProofError):
                        pass  # Keep earlier frontier; dedicated private fixture verifies rejection.
                    if dialogue_progress is not None:
                        try:
                            binding["dialoguer_initialize"]=prove_dialoguer_initialize(md,methods,mono)
                        except (ValueError,KeyError,OSError):
                            pass  # No substituted constructor, data source, or delegate routes.

            except PlayerDataLayoutError:
                pass  # Keep precise previous frontier; report from independent raw check.
        if dialogue_progress is not None and "factory_levelinit" in binding:
            try:
                binding["playerid_names"]=prove_playerid_format(md,methods,mono)
                binding["player_object_name"]=prove_original_controller_object_name(md,methods)
            except (ValueError,KeyError,OSError):
                pass  # Do not guess the serialized PlayerId names or numeric CLR behavior.
        if "player_object_name" in binding:
            try:
                binding["player_manager_store"]=prove_player_manager_store(md,methods,mono)
            except (ValueError,KeyError,OSError):
                pass  # Do not fabricate the authored players map or silently use defaults.
            try:
                binding["player_death_slot"]=prove_player_death_slot(md,methods)
            except (ValueError,KeyError,OSError):
                pass  # Do not dispatch OnDeath to an unverified receiver.
            if "player_death_slot" in binding:
                try:
                    binding["player_death_field"]=prove_player_death_field_abi(md,methods,mono)
                except (ValueError,KeyError,OSError):
                    pass  # Do not install from a nonauthoritative field offset.

            try:
                binding["player_mugman_flag"]=prove_player_mugman_flag(md,methods)
            except (ValueError,KeyError,OSError):
                pass  # No character selection slot if raw field/writer identity disagrees.
            try:
                binding["player_startdead"]=prove_player_startdead(md,methods)
            except (ValueError,KeyError,OSError):
                pass  # A different owner or Unity method must not change the live GameObject.
            try:
                binding["plane_player_activation"]=prove_plane_player_activation(md,methods)
            except (ValueError,KeyError,OSError):
                pass  # No unlinked owner change or activation.
            core_methods=aot.read_methods(folder/"CUPHEAD-MANAGED-METHODS.jsonl",CORE)
            if "player_startdead" in binding:
                try:
                    binding["player_startdead_position"]=prove_player_startdead_position(md,methods,core_methods)
                except (ValueError,KeyError,OSError):
                    pass  # No unproved world-space position or conversion.
                try:
                    binding["player_death_factory"]=prove_player_death_factory(md,methods,core_methods)
                except (ValueError,KeyError,OSError):
                    pass  # Do not substitute the prototype or skip original Init.
                try:
                    binding["player_revive_slots"]=prove_player_revive_slots(md,methods)
                except (ValueError,KeyError,OSError):
                    pass  # Never dispatch a revive callback by declaration name alone.
                try:
                    binding["player_revive_position"]=prove_player_revive_position(md,methods,core_methods)
                except (ValueError,KeyError,OSError):
                    pass  # Never synthesize a Unity transform write without the exact boundary.

                if "player_revive_slots" in binding:
                    try:
                        binding["player_revive_field"]=prove_player_revive_event_abi(md,methods,mono)
                    except (ValueError,KeyError,OSError):
                        pass  # Keep an unproven managed backing slot out of native code.



            if all(k in binding for k in ("player_startdead","player_startdead_position","player_revive_slots")):
                try:
                    binding["plane_player_startdead"]=prove_plane_player_startdead(md,methods)
                except (ValueError,KeyError,OSError):
                    pass  # Never infer a plane-specific field, position, or event receiver.
                try:
                    binding["arcade_player_death"]=prove_arcade_player_death(md,methods)
                except (ValueError,KeyError,OSError):
                    pass  # The arcade event must use its authored prefab, flags, and exact receiver.
                try:
                    binding["level_player_death"]=prove_level_player_death(md,methods)
                except (ValueError,KeyError,OSError):
                    pass  # No guessed ground center, collider geometry, or altered resurrection coordinates.
            if "level_player_death" in binding:
                try:
                    physics=aot.read_methods(folder/"CUPHEAD-MANAGED-METHODS.jsonl",CENTER_PHYSICS+".dll")
                    binding["ground_center_offset"]=prove_ground_center_offset(md,methods,physics)
                    binding["ground_center_vector3"]=prove_ground_center_vector3(md,core_methods)
                except (ValueError,KeyError,OSError):
                    binding.pop("ground_center_offset",None)
                    # Keep the preceding frontier rather than fabricate the original center.
                if "ground_center_offset" in binding:
                    try:
                        cache=prove_ground_center_components(md,methods,core_methods)
                        fields.update(cache["fields"])
                        binding["ground_center_components"]=cache
                    except (ValueError,KeyError,OSError):
                        pass  # No unscoped GetComponent specialization or guessed cache payload.
                try:
                    binding["pause_state"]=prove_pause_state(md,methods,mono)
                except (ValueError,KeyError,OSError):
                    pass  # No assumed pause state or replacement for the original Unpause.
            if "pause_state" in binding:
                try:
                    binding["pause_children"]=prove_pause_children(md,methods,mono)
                except (ValueError,KeyError,OSError):
                    pass  # No fabricated paused-object collection or early state publication.
            if "pause_state" in binding and "player_revive_slots" in binding:
                try:
                    binding["plane_player_death"]=prove_plane_player_death(md,methods)
                except (ValueError,KeyError,OSError):
                    pass  # Keep separate from StartDead; no guessed factory or pause behavior.
            try:
                camera_proof,camera_layout=prove_camera_levelinit(md,methods,core_methods)
            except (ValueError,KeyError,OSError):
                pass  # A dedicated raw test reports the refusal; no synthesized camera slot.
            else:
                enroll_camera_layout(camera_layout,fields,refs,object_sizes,prefixes)
                binding["camera_levelinit"]=camera_proof
            try:
                sprite_proof=prove_level_player_sprite_links(md,methods,core_methods)
                shape=prove_animation_layout(md,sha256(bytes(md.game.__data__)).hexdigest())
                wanted=("0x04004437","0x04004438","0x04004439","0x04004452","0x0400445b")
                fields.update({name:shape["fields"][name] for name in wanted})
                binding["player_sprite_links"]=sprite_proof
            except (ValueError,KeyError,OSError):
                pass  # No unproved lookup/instance material alias.
            try:
                binding["player_weapon_levelinit"]=prove_player_weapon_levelinit_consumer(md,methods,core_methods)
            except (ValueError,KeyError,OSError) as exc:
                # Fixed labels only. Never surface parser/source value text.
                known={"weapon_levelinit_wrong_original_static_scope","weapon_levelinit_original_local_or_cctor_unverified",
                     "weapon_levelinit_original_il_fingerprint_unverified","weapon_levelinit_cursed_branch_or_slot_flow_unverified",
                     "weapon_levelinit_cctor_initialization_order_unverified","weapon_levelinit_original_array_element_unverified",
                     "weapon_levelinit_signed_mono_image_unverified","weapon_levelinit_static_alias_or_writer_unverified",
                     "weapon_levelinit_unlinked_rng","transform_list_original_body_disagrees_with_audit",
                     "transform_list_wrong_original_method"}
                reason=str(exc)
                weapon_rejection=reason if reason in known else "weapon_levelinit_consumer_unverified"

            try:
                binding["weapon_prefabs_enum"]=prove_weapon_prefabs_enum(md,methods,mono)
            except (ValueError,KeyError,OSError):
                pass  # Don't invent the typed Mono enumeration or its ordering.
            try:
                binding["weapon_prefabs_dictionary"]=prove_weapon_prefabs_dictionary(md,methods,mono)
            except (ValueError,KeyError,OSError):
                pass  # No original clone storage without the closed dictionary proof.





    finally:
        md.close()
    allowed=aot.EXTERNAL_SCOPES
    external={r["metadata_token"]:r["full_name"] for r in index["type_references"]
              if r["assembly"]==GAME and r["full_name"] in allowed
              and r.get("scope_assembly")==allowed[r["full_name"]]}
    aot.check_external_types(external,index,GAME)
    refs.update({tok:name for tok,name in external.items() if name in aot.EXTERNAL_REF_NAMES})
    widths={"UnityEngine.Vector2":8,"UnityEngine.Vector3":12,"UnityEngine.Quaternion":16}
    values={tok:widths[name] for tok,name in external.items() if name in widths}
    vec2=aot.audit_vector2_math(index,external,values)
    camera=aot.audit_camera_values(index,external,values)
    enums=aot.enums_from_type_index(index,GAME)
    aot.check_value_types(values,index,GAME,enums,fields,external,camera)
    coin_binding=level_binding=None
    if private_original is not None:
        if map_progress is None:
            return "verified map layout could not be enrolled; full startup was not executed"
        methods_path=folder/"CUPHEAD-MANAGED-METHODS.jsonl"
        enum_receipt=private_original/"runtime-receipt.json"
        prepared_coin=coin.prepare_coin_startup(private_original,methods_path,enum_receipt,
                                                private_original/"cursor-receipt.json",expected_game=dll)
        prepared_level=level_progress.prepare_level_startup(private_original,methods_path,enum_receipt,
                                                            expected_game=dll)
        coin_binding=coin.enroll_coin_startup(prepared_coin,fields,refs,object_sizes)
        level_binding=level_progress.enroll_level_startup(prepared_level,fields,refs,object_sizes)
        with tempfile.TemporaryDirectory(prefix="cuphead-startup-progress-") as tmp:
            level_progress.compile_progress_startup_objects(prepared_coin,prepared_level,Path(tmp),compiler)
    try:
        code=aot.emit_c(methods,[ROOT],fields=fields,enum32=enums,ref_types=refs,base_prefixes=prefixes,
                        unity_registry=True,arena_ref_writes=True,external_types=external,object_sizes=object_sizes,
                        value_types=values,vector2_math=vec2,camera_values=camera,player_find_proof=binding,
                        deferred_destroy_proof=cleanup,map_progress_proof=map_progress,coin_progress_binding=coin_binding,
                        level_progress_binding=level_binding,managed_strings=dialogue_progress is not None or "dlc_statics" in binding,
                        dialogue_progress_proof=dialogue_progress)
    except aot.Unsupported as exc:
        summary=safe_frontier(exc)
        if "reason " not in summary:
            summary+=safe_compiler_site(exc)
        return summary+("; proof "+weapon_rejection if weapon_rejection and "method 0x06003e6d" in summary else "")
    with tempfile.TemporaryDirectory(prefix="cuphead-startup-dry-") as tmp:
        obj=Path(tmp)/"startup.o"
        subprocess.run([sys.executable,"-c",
                        "import sys; from tools.cuphead_builder.cuphead_arm11_aot import compile_object;"
                        "compile_object(sys.stdin.read(),sys.argv[1],sys.argv[2:])",str(obj),*compiler],
                       input=code,text=True,capture_output=True,check=True)
        header=obj.read_bytes()[:20]
        aot.require(len(header)==20 and header[:6]==b"\x7fELF\x01\x01"
                    and struct.unpack_from("<HH",header,16)==(1,40),"expected EM_ARM relocatable")
    return "EM_ARM relocatable emitted; startup, actor creation and gameplay were not executed"


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("canonical_audit",type=Path)
    parser.add_argument("original_game_assembly",type=Path)
    parser.add_argument("--cc",required=True)
    parser.add_argument("--private-original",type=Path,help="Opt in to same-image private Mono startup receipts")
    args=parser.parse_args()
    try:
        with redirect_stderr(io.StringIO()), redirect_stdout(io.StringIO()):
            result=probe(args.canonical_audit,args.original_game_assembly,shlex.split(args.cc),args.private_original)
    except Exception:
        print("Original CreatePlayers probe failed metadata, layout, or compiler preparation")
        return 2
    label="Original CreatePlayers (private progression link):" if args.private_original else "Original CreatePlayers:"
    print(label,result)
    return 0


if __name__=="__main__":
    raise SystemExit(main())
