"""Link a private original-startup 3DSX, with no preview or probe fallback."""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import tempfile

from .cuphead_arm11_runtime_link import FLAGS, NATIVE, OPENING_METHOD_INPUTS, PRIVATE_OPENING_INPUTS, PLATFORM_ONLY, sources
from .cuphead_start_fx_sd import SD_RELATIVE as SCREEN_FX_RELATIVE

from .cuphead_title_sd import TITLE_SD_RECEIPT, TITLE_SD_SCHEMA, MAX_BUNDLE_FILE, checked_copy, plain_dir

PLATFORM=Path(__file__).with_name("platform")
EXE="cuphead-original-startup"
SCREEN_FX_SD=Path(SCREEN_FX_RELATIVE)
SCREEN_FX_LIMIT=768<<20  # Same bound as CupStartFxPayload.
BOOT_PAGE_ARCHIVE="boot-pages.bin"
BOOT_PAGE_SD=Path("3ds/cuphead3ds")/BOOT_PAGE_ARCHIVE
PAGE_LIMIT=1<<29
TITLE_PAGE_ARCHIVE="title-pages.bin"
TITLE_PAGE_SD=Path("3ds/cuphead3ds/title")/TITLE_PAGE_ARCHIVE
TITLE_PAGE_EXPORTS=frozenset({"cup_original_title_page_catalog","cup_original_title_page_meshes"})
TITLE_DISPLAY=frozenset({"cup_title_display_3ds_mount","cup_title_display_3ds_unmount",
                         "cup_title_offscreen_3ds_present"})
TITLE_DRAW_EXPORTS=TITLE_DISPLAY | {"cup_title_pica_open_catalog","cup_original_device_boot_draw_title_sprites",
                                  "cup_title_offscreen_3ds_open","cup_title_offscreen_3ds_render"}
TITLE_PROVIDER_REFS=TITLE_PAGE_EXPORTS | TITLE_DISPLAY
OPENING_PRESENT=frozenset({"cup_opening_offscreen_3ds_present_observed_clear"})
OPENING_PRESENT_CORE={"cup_opening_offscreen_3ds_present_before_effect",
                      "cup_opening_offscreen_3ds_present_before_effect_fenced"}
OPENING_RETIRE=frozenset({"cup_opening_draw_3ds_drain","cup_opening_offscreen_3ds_drain"})
BOOT_PAGE_EXPORTS=frozenset({"cup_original_boot_page_catalog","cup_original_boot_page_meshes"})

# Defined symbols and real cross-object references. The managed exports are
# generated from original CIL using production layouts, not the dry probe.
MANAGED=frozenset({"cup_aot_original_startup","cup_aot_0600375b","cup_aot_06004426",
                   "cup_aot_06008658","cup_aot_060012c4","cup_aot_06000d9b","cup_aot_06000d9c",
                   "cup_boot_start_pipeline_bind_original"})
SETTINGS_METHODS=frozenset({"cup_aot_boot_prefab_awake","cup_aot_settings_data_get",
                            "cup_aot_settings_pref_key","cup_aot_settings_pref_has_key",
                            "cup_aot_settings_pref_save","cup_aot_settings_pref_apply"})
SETTINGS_SESSION=frozenset({"cup_boot_settings_session_open","cup_boot_settings_session_get"})
BOOT_MATERIALIZER="cup_u_materialize_scene_forest_with_names"
BOOT_ADMISSION="cup_scene_boot_publish_forest"
CLONE_ADMISSION="cup_u_boot_prefab_admit_clone"
CLONE_STRUCTURE="cup_u_boot_prefab_materialize_structure"
CLONE_RESOURCE="cup_u_bind_boot_prefab_source_resource"
CLONE_BIND="cup_boot_prefab_bind_source_resource"
CLONE_METHODS=frozenset({CLONE_BIND,"cup_boot_prefab_materialize_source_structure","cup_boot_prefab_awake_source_clone"})
BOOT_SCENE=frozenset({"cup_boot_scene_source_info","cup_boot_scene_forest_contract","cup_boot_camera_render_source",
                     "cup_boot_scene_materialize_structure","cup_original_boot_sprites","cup_original_boot_bind_sprites"})
TITLE_SCENE=frozenset({"cup_title_scene_source_info","cup_title_scene_forest_contract",
                      "cup_title_scene_materialize_structure",
                      "cup_original_title_sprites","cup_original_title_bind_sprites",
                      "cup_original_title_preload_catalog","cup_original_title_audio_clip_type"})
CAMERA_METHODS=frozenset({"cup_aot_06000a17"})
CAMERA_INSTANCE="cup_original_opening_camera_bind_instance"
CAMERA_FOREST=frozenset({CAMERA_INSTANCE,"cup_original_opening_camera_forest",
                        "cup_original_opening_camera_prepare","cup_original_opening_grain_source"})
CAMERA_NATIVE=frozenset({"cup_opening_camera_instance_bind","cup_opening_camera_instantiate"})
# The privately generated render entry belongs to original-methods, not a
# platform fallback. Keep it mandatory even if final section GC could hide it.
RENDER_METHODS=frozenset({"cup_start_fx_render_original"} | OPENING_METHOD_INPUTS)
RENDER_DATA=frozenset(PRIVATE_OPENING_INPUTS)
MATERIAL_RULES=frozenset({"cup_original_opening_material_mips","cup_original_opening_attach_material_mips"})
MATERIAL_ATTACH=frozenset({"cup_opening_fx_views_attach"})
CAMERA_COMPOSE="cup_original_opening_camera_pass_3ds_bind"
CAMERA_MOUNT="cup_original_opening_camera_pass_3ds_mount"
STARTUP_CAMERA_MOUNT="cup_original_opening_startup_mount_3ds"
STARTUP_CAMERA_UNMOUNT="cup_original_opening_startup_unmount_3ds"
EFFECTS_MOUNT="cup_original_opening_effects_3ds_bind"
EFFECT_TARGETS="cup_opening_effect_targets_3ds_bind_live"
RT_BANK_CORE=frozenset({"cup_opening_rt_3ds_open","cup_opening_rt_3ds_close",
                   "cup_opening_rt_bank_3ds_bind_mounted","cup_opening_rt_bank_3ds_resolve","cup_opening_rt_bank_3ds_unbind",
                   "cup_opening_rt_bank_3ds_describe","cup_opening_rt_bank_3ds_set_filter"})
RT_CAMERA=frozenset({"cup_opening_rt_camera_3ds_bind","cup_opening_rt_camera_3ds_describe",
                     "cup_opening_rt_camera_3ds_attest","cup_opening_rt_camera_3ds_resolve",
                     "cup_opening_rt_camera_3ds_effect_renderer"})
RT_BANK=RT_CAMERA | RT_BANK_CORE
BLUR_POOL={"cup_opening_blur_pool_bind","cup_opening_blur_pool_close"}
BLUR_STATE={"cup_opening_blur_state_bind","cup_opening_blur_state_brightness","cup_opening_blur_state_filter"}
ORIGINAL_DRAW_MOUNT="cup_original_opening_draw_3ds_mount"
TARGET_REGISTRATION=frozenset({"cup_opening_targets_3ds_mount","cup_opening_targets_3ds_unmount"})
TARGET_VALIDATION=frozenset({"cup_opening_targets_3ds_read","cup_opening_targets_3ds_reserve","cup_opening_targets_3ds_output",
                             "cup_opening_targets_3ds_plain_destination","cup_opening_scanout_3ds_stage_plain",
                             "cup_opening_copy_identity_rgba"})
CAMERA_ROUTES=frozenset({"cup_opening_draw_3ds_render","cup_opening_draw_3ds_settle",
    "cup_opening_draw_3ds_bind_source","cup_opening_draw_3ds_has_source","cup_opening_target_lease_reserve",
                         "cup_opening_target_lease_matches","cup_opening_target_lease_release"})
OPENING_PIPELINE=frozenset({"cup_opening_pipeline_3ds_open","cup_opening_pipeline_3ds_close","cup_opening_pipeline_3ds_start"})
PRIVATE_PIPELINE_UNIT=PLATFORM/"cuphead_opening_pipeline_3ds.c"
PRIVATE_STARTUP_CAMERA_UNIT=PLATFORM/"cuphead_opening_startup_mount_3ds.c"
PRIVATE_CAMERA_UNIT=PLATFORM/"cuphead_opening_camera_pass_3ds_private.c"
PRIVATE_EFFECTS_UNIT=PLATFORM/"cuphead_opening_effects_3ds.c"
PRIVATE_EFFECT_TARGETS_UNIT=PLATFORM/"cuphead_opening_effect_targets_3ds.c"
CAMERA_ENGINE=frozenset({"cup_boot_camera_reset_original",
                         "cup_boot_renderer_awake_original","cup_boot_renderer_base_awake",
                         "cup_boot_renderer_transform_cached"})
CAMERA_AWAKE="cup_original_opening_renderer_awake"
CAMERA_ASSET="cup_original_opening_bind_camera_asset"
CAMERA_LAYOUT=frozenset({CAMERA_AWAKE,CAMERA_ASSET,"cup_original_opening_renderer_setup_layout","cup_original_opening_renderer_cache_layout"})
BOOT_FRAME_CLOCK="cup_device_boot_clock_3ds_bind"
BOOT_CLOCK_MOUNT={"cup_device_opening_clock_3ds_mount","cup_device_opening_clock_3ds_unmount"}
TITLE_AUDIO_COMPLETION="cup_aot_title_audio_complete"
TITLE_AUDIO_FINISH="cup_title_audio_finish"
TITLE_AUDIO_ITERATOR={"cup_aot_title_audio_iterator_bind","cup_aot_title_audio_iterator_step"}
TITLE_AUDIO_SD={"cup_title_audio_sd_queue_bind","cup_title_audio_sd_iterator_begin","cup_title_audio_sd_queue_pump"}
TITLE_MUSIC_PRELOAD={"cup_title_music_preload_bind","cup_title_music_preload_start",
                     "cup_title_music_preload_await","cup_title_music_preload_tick"}
TITLE_MUSIC_MOUNT={"cup_device_title_music_3ds_mount","cup_device_title_music_3ds_unmount"}
ASSET_LOADER_ORIGINAL={"cup_aot_boot_asset_loader_awake","cup_aot_boot_asset_loader_current",
                       "cup_aot_boot_music_loader_current"}
TITLE_AUDIO_CACHE={"cup_aot_title_audio_cache_initialize","cup_aot_title_audio_cache_add",
                   "cup_aot_title_audio_cache_try_get"}
BOOT_TIME_POLICY={"cup_boot_time_policy_bind","cup_boot_time_policy_sample"}
BOOT_TIME_AUTHORED="cup_original_boot_time_authored"
BOOT_ASSET_DATABASES="cup_original_boot_asset_databases"
BOOT_ASSET_DATABASE_RESTORE="cup_boot_asset_databases_restore"
DEVICE_CORE_PREFAB="cup_device_core_prefab_bind"
TITLE_FRAME_DISPATCH="cup_original_device_boot_update_title"
TITLE_FRAME_METHODS=frozenset({"cup_aot_title_update_original","cup_aot_title_update_read_state",
                               "cup_aot_title_update_screen","cup_aot_title_set_enabled"})
TITLE_AUDIO_OPERATIONS={
    "cup_aot_title_audio_operations_initialize","cup_aot_title_audio_operation_reserve",
    "cup_aot_title_audio_operation_attach","cup_aot_title_audio_operation_subscribe",
    "cup_aot_title_audio_operation_coroutine","cup_aot_title_audio_operation_get",
    "cup_aot_title_audio_operation_handlers","cup_aot_title_audio_operation_next",
    "cup_aot_title_audio_operation_current","cup_aot_title_audio_operation_dispose",
    "cup_aot_title_audio_operation_remove","cup_aot_title_audio_operation_unattached",
}
DEVICE_BOOT=frozenset({"cup_original_device_boot_open","cup_original_device_boot_tick",
                       "cup_original_device_boot_load","cup_original_device_boot_opening_start_scope",TITLE_FRAME_DISPATCH})
TITLE_LOADER=frozenset({"cup_original_title_loader_bind","cup_original_title_loader_step"})
BOOT_SESSION=frozenset({"cup_original_boot_session_open","cup_original_boot_session_step",
                        "cup_original_boot_session_request_title","cup_original_boot_session_publish_title",
                        "cup_original_boot_session_activate_title","cup_original_boot_session_bind_preloads"})
SDK_OWNER=frozenset({"cup_startup_platform_owner_3ds_open","cup_startup_platform_owner_3ds_close"})
SDK_MOUNT=frozenset({"cup_startup_provider_mount_3ds_open","cup_startup_provider_mount_3ds_close",DEVICE_CORE_PREFAB})
SDK_SURFACES=frozenset({"cup_opening_surfaces_3ds_open","cup_opening_surfaces_3ds_close"})
RUNTIME=frozenset({"cup_3ds_rewired_digital_bind","cup_3ds_rewired_digital_step","cup_rt_generation","cup_rt_unbind_arena","cup_scene_destination_start","cup_scene_destination_step",
                   "cup_scene_destination_publish_forest","cup_u_first_awake_read_frame_rate",BOOT_MATERIALIZER,BOOT_ADMISSION,
                   CLONE_ADMISSION,CLONE_STRUCTURE,CLONE_RESOURCE,
                   "cup_title_sprites_bind","cup_boot_sprites_bind","cup_boot_start_pipeline_bind","cup_u_apply_known_transform_local_position"}) | BOOT_SESSION | CAMERA_NATIVE | BOOT_TIME_POLICY
SD_FX_BIND="cup_original_screen_fx_sd_mount"
SD_FX_SCENE="cup_start_fx_file_3ds_mount_scene"
SD_FX_OPEN="cup_start_fx_file_3ds_open"
SD_FX_CLOSE="cup_start_fx_file_3ds_close"
SD_FX_RENDER={"cup_start_fx_file_3ds_payload"}
SUPPORT=frozenset({"cup_levels_verified_source","cup_root_pack_forest_contract",SD_FX_BIND,BOOT_TIME_AUTHORED,BOOT_ASSET_DATABASES}) | BOOT_PAGE_EXPORTS | BOOT_SCENE | TITLE_SCENE | CAMERA_LAYOUT | CAMERA_FOREST | RENDER_DATA
ENTRY_ADAPTER=frozenset({"cup_original_startup_open","cup_original_startup_tick","cup_original_startup_close",
                    "cup_original_loader_step"})
PROVIDER=frozenset({"cup_original_startup_provider_prepare","cup_original_startup_provider_release"})
ROLES={
    "runtime":(RUNTIME | MATERIAL_ATTACH,{"cup_levels_verified_source",BOOT_TIME_AUTHORED} | RENDER_METHODS | RENDER_DATA),
    "original-methods":(MANAGED | SETTINGS_METHODS | CLONE_METHODS | CAMERA_METHODS | RENDER_METHODS | TITLE_FRAME_METHODS | {TITLE_AUDIO_COMPLETION} | TITLE_AUDIO_CACHE | TITLE_AUDIO_OPERATIONS | TITLE_AUDIO_ITERATOR | ASSET_LOADER_ORIGINAL,
                        {CLONE_ADMISSION,CLONE_STRUCTURE,CLONE_RESOURCE,"cup_boot_start_pipeline_bind"}),
    # The generator also emits a standalone structural test entry. The
    # device uses the boot session instead, so that function may be GC'd.
    "original-data":(SUPPORT | MATERIAL_RULES | {"cup_boot_scene_publish"},MATERIAL_ATTACH | {BOOT_MATERIALIZER,BOOT_ADMISSION,"cup_title_sprites_bind","cup_boot_sprites_bind",SD_FX_OPEN,SD_FX_CLOSE,SD_FX_SCENE} | CAMERA_NATIVE | CAMERA_ENGINE),
    "startup-provider":(PROVIDER,
        (MANAGED-{"cup_aot_06000d9b","cup_aot_06000d9c","cup_boot_start_pipeline_bind_original"}) |
        {"cup_scene_destination_start","cup_scene_destination_step","cup_scene_destination_publish_forest",
         DEVICE_CORE_PREFAB,"cup_root_pack_forest_contract","cup_original_title_bind_sprites"} |
        SETTINGS_SESSION | {CAMERA_AWAKE,CAMERA_ASSET,"cup_original_opening_renderer_setup_layout"} | SDK_MOUNT | SDK_SURFACES | OPENING_PIPELINE | BLUR_POOL | {ORIGINAL_DRAW_MOUNT,"cup_3ds_rewired_digital_bind", CAMERA_INSTANCE, TITLE_FRAME_DISPATCH,"cup_title_audio_sd_queue_bind"} | TITLE_MUSIC_MOUNT | BOOT_CLOCK_MOUNT |
        {"cup_aot_title_audio_cache_initialize","cup_aot_boot_asset_loader_current"} |
        {x for x in TITLE_AUDIO_OPERATIONS if x.endswith(("_initialize",))}),
}
SCHEMA="cuphead-original-startup-link-v73"
ARM_EXPORT=re.compile(r"^(?:[0-9a-fA-F]+\s+)?([A-Za-z])\s+([A-Za-z_.$][\w.$@]*)$")
SHA=re.compile(r"[0-9a-f]{64}")


class StartupLinkError(ValueError):
    pass


def need(condition,label):
    if not condition:
        raise StartupLinkError(label)


def invoke(command,label,env=None):
    try:
        result=subprocess.run([str(x) for x in command],capture_output=True,check=False,env=env)
    except OSError:
        raise StartupLinkError(label) from None
    need(result.returncode==0,label)
    return result.stdout


def digest(path):
    with path.open("rb") as source:
        checksum=sha256()
        for chunk in iter(lambda:source.read(1024*1024),b""):
            checksum.update(chunk)
    return checksum.hexdigest()


def arm_elf(path,kind):
    with path.open("rb") as stream:
        h=stream.read(52)
    need(len(h)==52 and h[:7]==b"\x7fELF\x01\x01\x01" and
         struct.unpack_from("<HHI",h,16)==(kind,40,1) and
         (struct.unpack_from("<I",h,36)[0]>>24)==5,
         "startup_wrong_arm_elf_type")
    if kind==2:
        need(struct.unpack_from("<I",h,24)[0]!=0,"startup_missing_elf_entry")


def symbol_sets(data):
    strong,undefined=set(),set()
    for raw in data.decode("ascii","replace").splitlines():
        match=ARM_EXPORT.fullmatch(raw.strip())
        if not match:
            continue
        kind,symbol=match.groups()
        if kind in "TRDBS":
            strong.add(symbol)
        elif kind=="U":
            undefined.add(symbol)
    return strong,undefined


def validate_roles(units,nm,*,title_pages=False):
    seen=set()
    for role,(defs,refs) in ROLES.items():
        if title_pages and role=="original-data":
            defs=defs | TITLE_PAGE_EXPORTS
        if title_pages and role=="startup-provider":
            refs=refs | TITLE_PROVIDER_REFS
        found,needed=symbol_sets(invoke((nm,"-g",units[role]),"startup_symbol_inspection_failed"))
        need(defs<=found and refs<=needed and "main" not in found and not (seen & found),
             "startup_"+role.replace("-","_")+"_incomplete")
        need(not (found & ENTRY_ADAPTER),"startup_entry_adapter_shadowed")
        need(not (found & (SDK_OWNER | SDK_MOUNT | SDK_SURFACES | {BOOT_FRAME_CLOCK} | BOOT_CLOCK_MOUNT | TITLE_MUSIC_MOUNT | TITLE_DRAW_EXPORTS | OPENING_PRESENT | OPENING_PRESENT_CORE | RT_BANK | OPENING_PIPELINE | OPENING_RETIRE | {CAMERA_MOUNT,STARTUP_CAMERA_MOUNT,STARTUP_CAMERA_UNMOUNT})),"startup_sdk_mount_shadowed")
        seen.update(found)


def document(path,label,maximum,*,expected=None):
    need(path.is_file() and not path.is_symlink(),label)
    try:
        with path.open("rb") as source:
            data=source.read(maximum+1)
        need(len(data)<=maximum and (expected is None or sha256(data).hexdigest()==expected),label)
        entry=json.loads(data)
    except (OSError,UnicodeError,ValueError) as exc:
        if isinstance(exc,StartupLinkError):
            raise
        raise StartupLinkError(label) from None
    return entry


def load_inputs(directory,assembly):
    entry=document(directory/"original-startup.json","startup_missing_or_invalid_private_manifest",8192)
    return validate_inputs(directory,assembly,entry)


def validate_inputs(directory,assembly,entry):
    need(isinstance(entry,dict) and set(entry)=={"schema","assembly_sha256","boot_scene_sha256","opening_page_archive_sha256","title_page_archive_sha256","opening_screen_fx_sha256","title_sd_sha256","objects"} and
         entry["schema"]==SCHEMA and isinstance(entry["assembly_sha256"],str) and
         SHA.fullmatch(entry["assembly_sha256"]) and isinstance(entry["objects"],dict) and
         set(entry["objects"])==set(ROLES),"startup_invalid_private_manifest")
    need(assembly.is_file() and not assembly.is_symlink() and digest(assembly)==entry["assembly_sha256"],
         "startup_wrong_original_assembly")
    boot_file=directory/"boot-scene.json"
    boot=document(boot_file,"startup_missing_or_invalid_boot_scene_plan",4*1024*1024)
    need(isinstance(entry["boot_scene_sha256"],str) and SHA.fullmatch(entry["boot_scene_sha256"]) and
         digest(boot_file)==entry["boot_scene_sha256"] and isinstance(boot,dict) and
         boot.get("schema")=="cuphead-original-boot-scene-v1" and
         boot.get("original_assembly_sha256")==entry["assembly_sha256"] and
         isinstance(boot.get("scene"),dict) and boot["scene"].get("build_index")==0 and
         boot["scene"].get("serialized_level")=="level0",
         "startup_unverified_original_boot_scene_plan")
    fx=entry["opening_screen_fx_sha256"]
    need(isinstance(fx,str) and SHA.fullmatch(fx),"startup_invalid_opening_screen_fx_receipt")
    stage_screen_fx(directory/SCREEN_FX_SD.name,fx)
    archives={"screen_fx":fx}
    for scope,name in (("opening",BOOT_PAGE_ARCHIVE),("title",TITLE_PAGE_ARCHIVE)):
        checksum=entry[f"{scope}_page_archive_sha256"]
        path=directory/name
        if checksum is None:
            need(not path.exists() and not path.is_symlink(),f"startup_unlisted_{scope}_page_archive")
        else:
            need(isinstance(checksum,str) and SHA.fullmatch(checksum),
                 f"startup_invalid_{scope}_page_archive_receipt")
            stage_page_archive(path,checksum,scope=scope)
        archives[scope]=checksum
    title_sd=load_title_sd(directory,entry["assembly_sha256"],entry["title_sd_sha256"])
    archives["title_sd"]=title_sd
    archives["title_sd_sha256"]=entry["title_sd_sha256"]
    paths={}
    for role,expected in entry["objects"].items():
        candidate=directory/(role+".o")
        need(isinstance(expected,str) and SHA.fullmatch(expected) and
             candidate.is_file() and not candidate.is_symlink() and digest(candidate)==expected,
             "startup_wrong_"+role.replace("-","_")+"_object")
        arm_elf(candidate,1)
        paths[role]=candidate
    return paths,archives


def load_title_sd(directory,assembly_sha,expected):
    label="startup_invalid_title_sd_inventory"
    receipt=directory/TITLE_SD_RECEIPT
    need(isinstance(expected,str) and SHA.fullmatch(expected),label)
    data=document(receipt,label,2<<20,expected=expected)
    need(isinstance(data,dict) and set(data)=={"schema","assembly_sha256","files"} and
         data["schema"]==TITLE_SD_SCHEMA and data["assembly_sha256"]==assembly_sha and
         isinstance(data["files"],dict) and 3<=len(data["files"])<=4160,label)
    files={}
    seen=set()
    tracks=[]
    banks=set()
    bundle_bytes=pcm_bytes=0
    for key,value in data["files"].items():
        parts=key.split("/")
        need(len(parts)==2 and key.lower() not in seen and type(value) is list and len(value)==2,label)
        seen.add(key.lower())
        folder,name=parts
        if folder=="bundles":
            match=re.fullmatch(r"(atlas|music)_[A-Za-z0-9_]{1,314}",name)
            need(match,label)
            banks.add(match[1])
            limit=MAX_BUNDLE_FILE
        else:
            match=re.fullmatch(r"music-([0-9]{4})\.pcm16",name)
            need(folder=="music" and match,label)
            tracks.append(int(match[1]))
            limit=64<<20
        size,sha=value
        need(type(size) is int and 0<size<=limit and isinstance(sha,str) and SHA.fullmatch(sha),label)
        if folder=="bundles":
            bundle_bytes+=size
        else:
            pcm_bytes+=size
        files[Path(folder)/name]=(size,sha,limit)
    need(banks=={"atlas","music"} and 0<len(tracks)<=64 and
         sorted(tracks)==list(range(len(tracks))) and bundle_bytes<=2<<30 and pcm_bytes<=256<<20,label)
    return files


def stage_title_assets(directory,files,output):
    try:
        root=plain_dir(directory/"title")
        for name in ("bundles","music"):
            plain_dir(root/name)
            (output/name).mkdir(mode=0o700,parents=True)
        created=[]
        for path,(size,sha,limit) in files.items():
            checked_copy(root/path,output/path,size,sha,limit,created)
    except (ValueError,OSError):
        raise StartupLinkError("startup_wrong_title_sd_asset") from None
    return {TITLE_PAGE_SD.parent/path:output/path for path in files}

def stage_boot_page_archive(path,expected,destination=None):
    return stage_page_archive(path,expected,destination,scope="opening")


def stage_page_archive(path,expected,destination=None,*,scope):
    """Check private packed bytes again when copying; never trust a filename."""
    need(scope in ("opening","title"),"startup_invalid_page_scope")
    stage_checked(path,expected,destination,PAGE_LIMIT,f"{scope}_page_archive")


def stage_screen_fx(path,expected,destination=None):
    stage_checked(path,expected,destination,SCREEN_FX_LIMIT,"opening_screen_fx")


def stage_checked(path,expected,destination,limit,label):
    need(path.is_file() and not path.is_symlink(),f"startup_missing_{label}")
    state=sha256()
    count=0
    def read(source,dest):
        nonlocal count
        size=os.fstat(source.fileno()).st_size
        need(0<size<=limit,f"startup_invalid_{label}_size")
        for chunk in iter(lambda:source.read(1024*1024),b""):
            count+=len(chunk)
            need(count<=size,f"startup_invalid_{label}_size")
            state.update(chunk)
            if dest is not None:
                dest.write(chunk)
        need(count==size,f"startup_invalid_{label}_size")
        need(state.hexdigest()==expected,f"startup_wrong_{label}")
    with path.open("rb") as source:
        if destination is None:
            read(source,None)
        else:
            fd=os.open(destination,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
            try:
                with os.fdopen(fd,"wb") as dest:
                    read(source,dest)
            except BaseException:
                destination.unlink(missing_ok=True)
                raise


LINK_REQUIRED={"cup_boot_camera_render_source",CAMERA_COMPOSE,CAMERA_MOUNT,STARTUP_CAMERA_MOUNT,STARTUP_CAMERA_UNMOUNT,EFFECTS_MOUNT,EFFECT_TARGETS,ORIGINAL_DRAW_MOUNT} | TARGET_REGISTRATION | TARGET_VALIDATION | CAMERA_ROUTES | OPENING_PRESENT | OPENING_PRESENT_CORE | RT_BANK | OPENING_PIPELINE | OPENING_RETIRE | MATERIAL_RULES | MATERIAL_ATTACH | {"cup_opening_fx_material_owner_render"} | MANAGED | SETTINGS_METHODS | SETTINGS_SESSION | CLONE_METHODS | RUNTIME | SUPPORT | PROVIDER | ENTRY_ADAPTER | SDK_MOUNT | SDK_SURFACES | BLUR_POOL | BLUR_STATE | TITLE_LOADER | DEVICE_BOOT | {BOOT_FRAME_CLOCK} | BOOT_CLOCK_MOUNT | TITLE_FRAME_METHODS | {TITLE_AUDIO_COMPLETION,TITLE_AUDIO_FINISH} | TITLE_AUDIO_CACHE | TITLE_AUDIO_OPERATIONS | TITLE_AUDIO_ITERATOR | ASSET_LOADER_ORIGINAL | TITLE_AUDIO_SD | TITLE_MUSIC_PRELOAD | TITLE_MUSIC_MOUNT | {BOOT_ASSET_DATABASE_RESTORE,DEVICE_CORE_PREFAB} | CAMERA_METHODS | CAMERA_ENGINE | RENDER_METHODS | SD_FX_RENDER | {SD_FX_SCENE,SD_FX_OPEN,SD_FX_CLOSE,"main","aptMainLoop","cup_3ds_hid_poll"}


def check_link(elf,link_map,nm,*,title_pages=False):
    arm_elf(elf,2)
    strong,undefined=symbol_sets(invoke((nm,"-g",elf),"startup_symbol_inspection_failed"))
    required=LINK_REQUIRED | (TITLE_PAGE_EXPORTS | TITLE_DRAW_EXPORTS if title_pages else set())
    need(required<=strong and not undefined,"startup_original_exports_not_linked")
    script=link_map.read_text(encoding="utf-8",errors="replace")
    for symbol in required:
        need(re.search(r"(?m)^\s*0x[0-9a-fA-F]+\s+"+re.escape(symbol)+r"(?:\s|$)",script),
             "startup_original_symbol_missing_from_link_map")


def sdk_units(*, private=False):
    """The portable core owns all other native translation units.

    Include SDK-only adapters exactly once, plus the device entry and loader
    glue. Never compile test providers into a production package.
    """
    platform = tuple(PLATFORM / name for name in (
        "cuphead_original_startup_3ds.c", "cuphead_original_title_loader.c",
        "cuphead_original_startup_adapter_3ds.c", "cuphead_startup_platform_owner_3ds.c", "cuphead_start_fx_file_3ds.c",
        "cuphead_original_device_boot.c", "cuphead_device_boot_clock_3ds.c", "cuphead_title_pica_session.c", "cuphead_title_bundle_file.c", "cuphead_title_bundle_request.c", "cuphead_title_music_pcm.c",
        "cuphead_title_music_play_3ds.c", "cuphead_title_audio_clip_bank.c",
        "cuphead_title_audio_finish.c", "cuphead_title_audio_sd_queue.c", "cuphead_title_music_preload.c",
        "cuphead_device_title_music_3ds.c", "cuphead_boot_asset_databases.c", "cuphead_device_core_prefab.c",
        "cuphead_opening_scanout_3ds.c", "cuphead_opening_offscreen_3ds.c", "cuphead_opening_surfaces_3ds.c", "cuphead_title_offscreen_3ds.c",
        "cuphead_opening_camera_pass_3ds.c", "cuphead_opening_rt_state_3ds.c", "cuphead_opening_draw_3ds.c", "cuphead_opening_pages_3ds.c"))
    if private:
        platform += (PRIVATE_PIPELINE_UNIT, PRIVATE_STARTUP_CAMERA_UNIT, PRIVATE_CAMERA_UNIT, PRIVATE_EFFECTS_UNIT, PRIVATE_EFFECT_TARGETS_UNIT, PLATFORM/"cuphead_opening_targets_3ds.c")
    units = platform + tuple(NATIVE / name for name in sorted(PLATFORM_ONLY))
    need(len({p.stem for p in units}) == len(units), "startup_duplicate_sdk_unit")
    need(not (set(units) & set(sources(NATIVE))), "startup_duplicate_core_unit")
    need(all(p.is_file() for p in units), "startup_missing_sdk_unit")
    return units


def compile_sdk_units(cc, arch, ctrulib, portlibs, tmp, env, *, diagnostic=False, test_entry=False):
    objs=[]
    # Compile the complete production platform set on the actual SDK even
    # when the original game inputs are unavailable. The emulator control
    # must not link the generated-data-dependent units or real adapter.
    excluded = {PRIVATE_PIPELINE_UNIT, PRIVATE_STARTUP_CAMERA_UNIT, PRIVATE_CAMERA_UNIT, PRIVATE_EFFECTS_UNIT, PRIVATE_EFFECT_TARGETS_UNIT, PLATFORM/"cuphead_opening_targets_3ds.c",
                PLATFORM/"cuphead_original_startup_adapter_3ds.c", PLATFORM/"cuphead_opening_rt_state_3ds.c"} if diagnostic and test_entry else set()
    for unit in sdk_units(private=True):
        obj=tmp/(unit.stem+".o")
        command=(cc,*arch,"-D__3DS__","-O2","-std=gnu11","-Wall","-Wextra","-Werror",
                 "-mword-relocations","-ffunction-sections","-fdata-sections",
                 "-I",NATIVE,"-I",PLATFORM,"-isystem",ctrulib/"include",
                 "-isystem",portlibs/"include","-c",unit,"-o",obj)
        if diagnostic:
            subprocess.run(command,check=True,env=env)
        else:
            invoke(command,"startup_platform_compile_failed",env)
        if unit not in excluded:
            objs.append(obj)
    return objs


def build(directory,assembly,output,devkitpro):
    need(not output.exists() and not output.is_symlink(),"startup_output_already_exists")
    inputs,archives=load_inputs(directory,assembly)
    title_pages=archives["title"] is not None
    binroot=devkitpro/"devkitARM/bin"
    cc,nm=(binroot/x for x in ("arm-none-eabi-gcc","arm-none-eabi-nm"))
    converter=devkitpro/"tools/bin/3dsxtool"
    ctrulib=devkitpro/"libctru"
    portlibs=devkitpro/"portlibs/3ds"
    need(all(x.is_file() and os.access(x,os.X_OK) for x in (cc,nm,converter)) and
         (ctrulib/"lib/libctru.a").is_file(),"startup_devkitarm_or_libctru_missing")
    validate_roles(inputs,nm,title_pages=title_pages)
    env={**os.environ,"DEVKITPRO":str(devkitpro),"DEVKITARM":str(devkitpro/"devkitARM")}
    arch=(*FLAGS,"-mtp=soft")
    with tempfile.TemporaryDirectory(prefix="cuphead-private-startup-") as temporary:
        tmp=Path(temporary)
        objs=compile_sdk_units(cc,arch,ctrulib,portlibs,tmp,env)
        elf,link_map,image=(tmp/(EXE+x) for x in (".elf",".map",".3dsx"))
        invoke((cc,*arch,"-specs=3dsx.specs",f"-Wl,-Map,{link_map},--gc-sections",
                *objs,*inputs.values(),"-L",portlibs/"lib","-L",ctrulib/"lib",
                "-Wl,--start-group","-lcitro2d","-lcitro3d","-lctru","-lm","-Wl,--end-group","-o",elf),
               "startup_original_link_failed",env)
        check_link(elf,link_map,nm,title_pages=title_pages)
        invoke((converter,elf,image),"startup_3dsx_conversion_failed",env)
        with image.open("rb") as source:
            need(source.read(4)==b"3DSX" and os.fstat(source.fileno()).st_size>32,
                 "startup_invalid_3dsx")
        fx_staged=tmp/SCREEN_FX_SD.name
        stage_screen_fx(directory/SCREEN_FX_SD.name,archives["screen_fx"],fx_staged)
        staged_pages={SCREEN_FX_SD:fx_staged}
        for scope,sd_path in (("opening",BOOT_PAGE_SD),("title",TITLE_PAGE_SD)):
            if archives[scope] is not None:
                source=directory/sd_path.name
                archive_stage=tmp/source.name
                stage_page_archive(source,archives[scope],archive_stage,scope=scope)
                staged_pages[sd_path]=archive_stage
        staged_pages.update(stage_title_assets(directory,archives["title_sd"],tmp/"title-sd"))
        receipt=tmp/(EXE+".json")
        receipt.write_text(json.dumps({"schema":SCHEMA,"assembly_sha256":digest(assembly),
                                       "elf_sha256":digest(elf),"3dsx_sha256":digest(image),
                                       "opening_page_archive_sha256":archives["opening"],
                                       "opening_screen_fx_sha256":archives["screen_fx"],
                                       "title_page_archive_sha256":archives["title"],
                                       "title_sd_sha256":archives["title_sd_sha256"],
                                       "title_sd_files":len(archives["title_sd"]),
                                       "link_verified":True,"azahar_boot_verified":False},indent=2)+"\n",
                           encoding="ascii")
        # No files are exposed until after link and package checks. Only an
        # explicitly named fresh private directory may receive original code.
        output.mkdir(mode=0o700)
        files={output/src.name:src for src in (elf,link_map,image,receipt)}
        for path,stage in staged_pages.items():
            sd_file=output/"sd"/path
            sd_file.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            files[sd_file]=stage
        for dst,src in files.items():
            with os.fdopen(os.open(dst,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as dest:
                with src.open("rb") as source:
                    for chunk in iter(lambda:source.read(1024*1024),b""):
                        dest.write(chunk)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-inputs",type=Path,required=True)
    parser.add_argument("--original-assembly",type=Path,required=True)
    parser.add_argument("--private-output",type=Path,required=True)
    parser.add_argument("--devkitpro",type=Path,default=Path(os.environ.get("DEVKITPRO","/opt/devkitpro")))
    args=parser.parse_args(argv)
    try:
        build(args.private_inputs,args.original_assembly,args.private_output,args.devkitpro)
    except StartupLinkError as exc:
        print(f"Original Cuphead startup: {exc}; no validated build")
        return 1
    except OSError:
        print("Original Cuphead startup: startup_local_io_failed; no validated build")
        return 1
    print("Original Cuphead startup: internal 3DSX linked; emulator boot not verified")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
