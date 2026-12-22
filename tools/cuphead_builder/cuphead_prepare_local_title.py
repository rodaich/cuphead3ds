"""Prepare original title resources from an existing Windows installation, offline."""
import argparse
from contextlib import redirect_stdout, redirect_stderr
import io
import json
import os
from pathlib import Path
import shutil
import struct
import sys
from tempfile import TemporaryDirectory

from . import cuphead_deep_scan as scan
from . import cuphead_original_title_source as structure
from . import cuphead_title_preload_sources as preload
from .cuphead_stage_index import data_directory
from .cuphead_original_startup_link import BOOT_PAGE_SD
from .cuphead_original_boot_scene import file_sha
from .cuphead_title_sd import TITLE_SD_RECEIPT, plain_dir

PHASES={"local_input","managed_methods","title_structure","title_preload","local_output",
        "opening_scene","opening_shaders","opening_screen_fx","opening_levels","opening_runtime",
        "startup_settings_modules"}


class LocalTitleError(ValueError):
    pass


def need(ok,phase):
    if not ok:
        raise LocalTitleError(phase)


def local_output_path(value):
    """Accept a relative parent path without following symlinks across ".."."""
    value=Path(value)
    path=value if value.is_absolute() else Path.cwd()/value
    need(path.is_absolute() and path.name not in ("",".."),"local_input")
    parent=path.parent
    if ".." not in parent.parts:
        return plain_dir(parent)/path.name
    current=Path(parent.anchor)
    for part in parent.parts[1:]:
        if part=="..":
            current=current.parent
        else:
            # Check directories before walking back over them. A lexical
            # normpath alone would erase a symlink (or nonexistent segment).
            current=plain_dir(current/part)
    return plain_dir(current)/path.name


SETTINGS_IO_MODULES=("System.Core.dll","UnityEngine.CoreModule.dll","UnityEngine.JSONSerializeModule.dll")


def startup_settings_modules_present(managed):
    """Settings Save/Apply must link the original JSON and callback modules."""
    for name in SETTINGS_IO_MODULES:
        p=managed/name
        if p.is_symlink() or not p.is_file() or not p.stat().st_size:
            return False
    return True


def verify_outputs(directory,names,phase):
    for name in names:
        path=directory/name
        need(path.is_file() and not path.is_symlink() and path.stat().st_size>0,phase)


OPENING_PROGRAMS={
    "receipt":"opening.json","dxbc-index":"dxbc.json","setup-source":"setup.c",
    "camera-forest-source":"camera-forest.c","camera-clone-source":"camera-clone.c",
    "grain-source":"grain.c","pica-source":"opening-vertex.c",
    "fragment-source":"opening-fragment.c","cpu-vertex-source":"opening-cpu-vertex.c",
    "shader-identity-source":"opening-shader-identity.c",
    "blur-source":"blur-source.c","blur-render-binding":"blur-render.c",
    "blur-dxbc-index":"blur-dxbc.json","blur-vertex-source":"blur-vertex.c",
    "blur-fragment-source":"blur-fragment.c","blur-shader-identity-source":"blur-shader-identity.c",
    "blur-draw-bindings":"blur-draw.c",
}


def snapshot_game_methods(source, destination, assembly, digest):
    """Pin an optional cached audit to the actual DLL and one private snapshot."""
    from .cuphead_arm11_aot import method_id

    seen=set()
    with source.open(encoding="utf-8") as stream, destination.open("x",encoding="utf-8") as out:
        for line in stream:
            if not line.strip():
                continue
            row=json.loads(line)
            need(type(row) is dict,"managed_methods")
            if row.get("assembly")!=assembly.name:
                continue
            need(row.get("assembly_sha256")==digest,"managed_methods")
            token=method_id(row["metadata_token"])
            need(token not in seen,"managed_methods")
            seen.add(token)
            out.write(line.rstrip("\r\n")+"\n")
    need(bool(seen) and file_sha(assembly)==digest,"managed_methods")
    return destination


def screen_fx_order_for_source(receipt,source):
    """Reuse a private Windows observation only for the same assembly and bank."""
    from .cuphead_start_fx_order import emit_plan, LIMIT

    phase="opening_screen_fx"
    need(receipt.is_file() and not receipt.is_symlink(),phase)
    with receipt.open("rb") as stream:
        raw=stream.read(LIMIT+1)
    need(0<len(raw)<=LIMIT,phase)
    document=json.loads(raw)
    need(type(document) is dict and set(document)=={
        "source_sha","bundle_sha","ordered_cab_path_ids"
    } and document["source_sha"]==source["source_sha"] and
         document["bundle_sha"]==source["bundle_sha"],phase)
    rows=document["ordered_cab_path_ids"]
    need(type(rows) is list and all(type(row) is list and len(row)==2 and
         type(row[0]) is str and type(row[1]) is int for row in rows),phase)
    order=tuple(map(tuple,rows))
    emit_plan(source,order)  # exact one-to-one membership and typed identities
    return order


def stage_screen_fx(data,bundles,methods,observation,decoder,scratch,private,sd):
    from .cuphead_arm11_aot import read_methods
    from .cuphead_original_boot_scene import file_sha
    from .cuphead_start_fx_bc3 import restore
    from .cuphead_start_fx_order import prepare as inventory
    from .cuphead_start_fx_payload import prepare_payload
    from .cuphead_start_fx_sd import MIP_INDEX_NAME, SD_RELATIVE, stage_opening_sd
    from .cuphead_start_fx_sampler_source import emit_sampler_catalog
    from .cuphead_start_fx_source import GAME

    assembly=data/"Managed"/GAME
    digest=file_sha(assembly)
    inventory(scratch,data,read_methods(methods,GAME),digest,bundle_root=bundles)
    source=json.loads((scratch/"screen-fx-source.private.json").read_text(encoding="ascii"))
    order=screen_fx_order_for_source(observation,source)
    raw,bc3=scratch/"raw-screen-fx.bin",scratch/"restored-screen-fx.bin"
    catalog=prepare_payload(data,source,order,raw,bundle_root=bundles)
    restored,_=restore(raw,source,order,catalog,bc3,decoder)
    need(file_sha(assembly)==digest,"opening_screen_fx")
    staging=scratch/"screen-fx"
    data_path,native=stage_opening_sd(staging,bc3,source,order,catalog,restored)
    data_path.rename(sd/SD_RELATIVE)
    native.rename(private/native.name)
    (staging/MIP_INDEX_NAME).rename(private/MIP_INDEX_NAME)
    # The SDK aggregate owns the file mount callbacks. Compile only its same
    # authenticated portable sampler table into the ARM11 proof object.
    sampler=scratch/"screen-fx-samplers.c"
    sampler.write_text(emit_sampler_catalog(catalog),encoding="ascii")
    return sampler


def observe_levels(root, scratch):
    """Opt-in Windows observation using the exact trusted installation's Mono."""
    from . import cuphead_levels_mono_runtime_probe as probe

    phase="opening_levels"
    need(sys.platform=="win32",phase)
    runtime,_,_=probe.inputs(root)
    need(probe.architecture(runtime)==("x64" if struct.calcsize("P")==8 else "x86"),phase)
    for index,framework in enumerate(("v2.0.50727","v4.0.30319")):
        # A native crash/refusal in one profile must never make its partial
        # receipt eligible for linking, even if it created the file.
        receipt=scratch/f"levels-observed-{index}.json"
        result=probe.main([str(root),"--framework",framework,"--receipt",str(receipt)])
        if result==0:
            verify_outputs(scratch,(receipt.name,),phase)
            return receipt
    raise LocalTitleError(phase)


def prepare(installation,output,*,bundle_root=None,methods=None,arm11_cc=None,
            prepare_opening=False,picasso=None,screen_fx_order=None,crunch_decoder=None,
            link_opening_core=False,arm11_nm="arm-none-eabi-nm",levels_receipt=None,
            link_startup_methods=False,observe_original_levels=False):
    """Write private native source and SD data, but no runnable package."""
    phase="local_input"
    created=False
    opening_pages=False
    opening_runtime=None
    try:
        need(not prepare_opening or (arm11_cc and picasso),phase)
        need(not link_opening_core or (prepare_opening and arm11_nm),phase)
        need((levels_receipt is None and not link_startup_methods and not observe_original_levels) or
             link_opening_core,phase)
        need(not observe_original_levels or levels_receipt is None,phase)
        need((screen_fx_order is None and crunch_decoder is None) or
             (prepare_opening and screen_fx_order is not None and crunch_decoder is not None),phase)
        data=plain_dir(data_directory(Path(installation)))
        managed=plain_dir(data/"Managed")
        assembly=managed/"Assembly-CSharp.dll"
        need(assembly.is_file() and not assembly.is_symlink() and assembly.stat().st_size>0,phase)
        image=file_sha(assembly)
        if link_startup_methods:
            phase="startup_settings_modules"
            need(startup_settings_modules_present(managed),phase)
            phase="local_input"
        bundles=plain_dir(bundle_root if bundle_root is not None else data/"StreamingAssets"/"AssetBundles")
        output=local_output_path(output)
        need(not output.is_relative_to(data.parent) and not output.is_relative_to(bundles),phase)
        if methods is not None:
            methods=Path(methods).absolute()
            need(methods.is_file() and not methods.is_symlink() and methods.stat().st_size>0,phase)
        phase="local_output"
        output.mkdir(mode=0o700)
        created=True
        private=output/"private"
        private.mkdir(mode=0o700)
        title=output/"sd"/"3ds"/"cuphead3ds"/"title"
        title.parent.mkdir(mode=0o700,parents=True)
        with TemporaryDirectory(prefix=".local-title-",dir=output) as scratch:
            scratch=Path(scratch)
            if observe_original_levels:
                phase="opening_levels"
                levels_receipt=observe_levels(data.parent,scratch)
            if methods is None:
                phase="managed_methods"
                # Title/scene-0 proofs read game CIL only. Their separate
                # metadata resolvers still use original referenced DLLs in place.
                result=scan.scan_managed_assemblies(managed,scratch,assembly_filename=assembly.name)
                need(result["dnfile_available"] and result["dncil_available"] and
                     result["methods_with_il"]>0 and len(result["assemblies"])==1 and
                     result["assemblies"][0]["sha256"]==image,phase)
                methods=scratch/result["il_dump"]
            else:
                phase="managed_methods"
                methods=snapshot_game_methods(methods,scratch/"original-game-methods.jsonl",assembly,image)
            phase="title_structure"
            pages=private/"pages"
            options=[str(data),str(private/"title-source.json"),
                     "--private-native-source",str(private/"title-source.c"),
                     "--private-sprite-native-source",str(private/"title-sprites.c"),
                     "--private-page-dir",str(pages),"--bundle-root",str(bundles)]
            if arm11_cc:
                options.extend(("--arm11-cc",arm11_cc))
            need(structure.main(options)==0,phase)
            phase="title_preload"
            music=private/"music"
            need(preload.main([str(data),str(methods),
                "--private-source",str(private/"title-preload-names.c"),
                "--private-routes",str(private/"title-bundle-routes.json"),
                "--private-bundle-catalog",str(private/"title-bundle-catalog.c"),
                "--private-audio-clip-type",str(private/"title-audio-clip-type.json"),
                "--private-music-pcm",str(music),
                "--private-sd-title",str(title),"--private-sd-pages",str(pages),
                "--private-sd-inventory",str(private/TITLE_SD_RECEIPT),
                "--bundle-root",str(bundles)])==0,phase)
            need(all((title/name).is_dir() for name in ("music","bundles")) and
                 (title/"title-pages.bin").is_file() and (private/TITLE_SD_RECEIPT).is_file(),phase)
            # The SD copy was checked. Keep only the private music link inputs
            # and receipt, not a second copy of the decoded track payloads.
            for payload in music.glob("music-*.pcm16"):
                payload.unlink()
            if prepare_opening:
                from . import cuphead_original_boot_scene as opening
                from . import cuphead_start_fx_shader_source as shaders

                phase="opening_scene"
                generated=private/"opening"
                generated.mkdir(mode=0o700)
                boot_pages=generated/"pages"
                need(opening.main([str(data),"--private-output",str(generated/"boot-scene.json"),
                    "--private-native-source",str(generated/"boot-scene.c"),
                    "--private-sprite-native-source",str(generated/"boot-sprites.c"),
                    "--private-page-dir",str(boot_pages),"--bundle-root",str(bundles),
                    "--arm11-cc",arm11_cc])==0,phase)
                verify_outputs(generated,("boot-scene.json","boot-scene.c","boot-sprites.c"),phase)
                verify_outputs(boot_pages,("boot-textures.json","boot-page-catalog.c"),phase)
                layout=json.loads((boot_pages/"boot-textures.json").read_text(encoding="utf-8"))
                need(layout.get("build_index")==0 and type(layout.get("texture_dimensions")) is list and
                     type(layout.get("texture_links")) is list,phase)
                if not layout["texture_links"]:
                    verify_outputs(boot_pages,("boot-page-meshes.c",),phase)
                opening_pages=bool(layout["texture_dimensions"])
                if opening_pages:
                    verify_outputs(boot_pages,(BOOT_PAGE_SD.name,),phase)
                else:
                    need(not (boot_pages/BOOT_PAGE_SD.name).exists(),phase)

                phase="opening_shaders"
                options=[str(data),str(methods),"--arm11-cc",arm11_cc,"--picasso",picasso]
                for option,name in OPENING_PROGRAMS.items():
                    options.extend(("--private-"+option,str(generated/name)))
                need(shaders.main(options)==0,phase)
                verify_outputs(generated,OPENING_PROGRAMS.values(),phase)

                screen_fx_native=None
                if screen_fx_order is not None:
                    phase="opening_screen_fx"
                    screen_fx_native=stage_screen_fx(data,bundles,methods,Path(screen_fx_order),
                                                     crunch_decoder,scratch,generated,output/"sd")
                if link_opening_core:
                    from . import cuphead_local_opening_link as link
                    from . import cuphead_title_update as title_update
                    from . import cuphead_title_audio_clip_type as clip_type
                    from . import cuphead_title_audio_completion as audio_complete
                    from . import cuphead_title_audio_cache as audio_cache
                    from . import cuphead_title_audio_operations as audio_operations
                    from . import cuphead_title_audio_iterator as audio_iterator
                    from . import cuphead_boot_asset_loader as asset_loader
                    from . import cuphead_boot_asset_databases as asset_databases
                    from . import cuphead_stage_timing as stage_timing
                    phase="opening_runtime"
                    programs=tuple(generated/name for name in OPENING_PROGRAMS.values() if name.endswith(".c"))
                    track_units=tuple(sorted(music.glob("music-[0-9][0-9][0-9][0-9].c")))
                    need(0<len(track_units)<=64 and tuple(x.name for x in track_units)==
                         tuple(f"music-{i:04}.c" for i in range(len(track_units))),phase)
                    title_update_unit=generated/"title-update.c"
                    with title_update_unit.open("x",encoding="ascii") as out:
                        out.write(title_update.source(assembly))
                    clock_unit=generated/"boot-time.c"
                    with clock_unit.open("x",encoding="ascii") as out:
                        out.write(stage_timing.opening_time_source(data))
                    clip_unit=generated/"title-clip-type.c"
                    with clip_unit.open("x",encoding="ascii") as out:
                        out.write(clip_type.emit_native(json.loads((private/"title-audio-clip-type.json").read_text(encoding="ascii"))))
                    completion_unit=generated/"title-clip-completion.c"
                    with completion_unit.open("x",encoding="ascii") as out:
                        out.write(audio_complete.source(assembly))
                    cache_unit=generated/"title-clip-cache.c"
                    with cache_unit.open("x",encoding="ascii") as out:
                        out.write(audio_cache.source(assembly))
                    operations_unit=generated/"title-clip-operations.c"
                    with operations_unit.open("x",encoding="ascii") as out:
                        out.write(audio_operations.source(assembly))
                    iterator_unit=generated/"title-clip-iterator.c"
                    with iterator_unit.open("x",encoding="ascii") as out:
                        out.write(audio_iterator.source(assembly))
                    loader_unit=generated/"boot-asset-loader.c"
                    with loader_unit.open("x",encoding="ascii") as out:
                        out.write(asset_loader.source(assembly))
                    databases_unit=generated/"boot-asset-databases.c"
                    with databases_unit.open("x",encoding="ascii") as out:
                        out.write(asset_databases.source(data))
                    scene_units=(generated/"boot-scene.c",generated/"boot-sprites.c",title_update_unit,clock_unit,clip_unit,completion_unit,cache_unit,operations_unit,iterator_unit,loader_unit,databases_unit,
                                 boot_pages/"boot-page-catalog.c",private/"title-source.c",
                                 private/"title-sprites.c",private/"title-preload-names.c",
                                 private/"title-bundle-catalog.c",pages/"title-page-catalog.c",
                                 music/"music-catalog.c",*track_units)
                    empty_opening=not layout["texture_links"]
                    if empty_opening:
                        scene_units=(*scene_units,boot_pages/"boot-page-meshes.c")
                    opening_runtime=link.build(data,methods,programs,generated,arm11_cc,arm11_nm,
                        screen_fx_source=screen_fx_native,
                        levels_receipt=Path(levels_receipt) if levels_receipt is not None else None,
                        include_startup_methods=link_startup_methods,scene_sources=scene_units,
                        opening_empty_meshes=empty_opening)
                    verify_outputs(generated,(link.OUTPUT,),phase)
                phase="local_output"
                # Same filesystem, freshly generated original bytes. Keep a
                # single copy of the page payload at the native runtime path.
                if opening_pages:
                    (boot_pages/BOOT_PAGE_SD.name).rename(output/"sd"/BOOT_PAGE_SD)
        phase="managed_methods"
        need(file_sha(assembly)==image,phase)
        phase="local_output"
        receipt={"schema":"cuphead-local-title-prep-v1","sd_relative":"sd/3ds/cuphead3ds/title",
                 "private_native_source":True,"opening_prepared":bool(prepare_opening),
                 "opening_pages_staged":opening_pages,
                 "opening_screen_fx_staged":screen_fx_order is not None,
                 "startup_linked":False,"azahar_boot_verified":False}
        if opening_runtime is not None:
            receipt["opening_core_relocatable"]=opening_runtime
        with (output/"status.json").open("x",encoding="ascii") as out:
            json.dump(receipt,out,sort_keys=True)
            out.write("\n")
        return receipt
    except BaseException as exc:
        if created:
            shutil.rmtree(output)
        if not isinstance(exc,Exception):
            raise
        raise LocalTitleError(phase) from None


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installation",type=Path,help="local original Cuphead directory")
    parser.add_argument("--output",type=Path,required=True,help="fresh private output outside the game and bundle directories")
    parser.add_argument("--bundle-root",type=Path,help="optional separately extracted original AssetBundles directory")
    parser.add_argument("--managed-methods",type=Path,help="optional existing private CIL audit of this same installation")
    parser.add_argument("--arm11-cc",help="optional ARM cross compiler for source-structure validation")
    parser.add_argument("--prepare-opening",action="store_true",help="also prepare original scene 0 and its effect shaders")
    parser.add_argument("--picasso",help="devkitPro picasso binary for --prepare-opening")
    parser.add_argument("--screen-fx-order",type=Path,help="private original Windows Screen-FX order receipt")
    parser.add_argument("--crunch-decoder",type=Path,help="local repository Unity Crunch CLI executable")
    parser.add_argument("--link-opening-core",action="store_true",
                        help="also build a private relocatable opening core, not a 3DS executable")
    parser.add_argument("--link-startup-methods",action="store_true",
                        help="include the verified original Awake/Start and prefab methods in --link-opening-core")
    parser.add_argument("--arm11-nm",default=os.environ.get("ARM11_NM","arm-none-eabi-nm"),
                        help="ARM symbol tool for --link-opening-core")
    levels=parser.add_mutually_exclusive_group()
    levels.add_argument("--levels-receipt",type=Path,
                        help="optional exact original Mono receipt for --link-opening-core")
    levels.add_argument("--observe-original-levels",action="store_true",
                        help="Windows only: explicitly allow the bundled Mono from your trusted official "
                             "installation to run the isolated Levels enum probe for --link-opening-core")
    args=parser.parse_args(argv)
    try:
        with redirect_stdout(io.StringIO()),redirect_stderr(io.StringIO()):
            receipt=prepare(args.installation,args.output,bundle_root=args.bundle_root,
                    methods=args.managed_methods,arm11_cc=args.arm11_cc,
                    prepare_opening=args.prepare_opening,picasso=args.picasso,
                    screen_fx_order=args.screen_fx_order,crunch_decoder=args.crunch_decoder,
                    link_opening_core=args.link_opening_core,arm11_nm=args.arm11_nm,
                    link_startup_methods=args.link_startup_methods,
                    levels_receipt=args.levels_receipt,observe_original_levels=args.observe_original_levels)
    except LocalTitleError as exc:
        print(f"Original Cuphead local title: phase={exc if str(exc) in PHASES else 'unverified'} prepared=false")
        return 1
    opening="true" if receipt["opening_prepared"] else "false"
    print(f"Original Cuphead local title: prepared=true opening_prepared={opening} "
          "startup_linked=false azahar_boot_verified=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
