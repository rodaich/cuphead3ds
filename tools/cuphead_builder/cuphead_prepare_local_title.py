"""Prepare original title resources from an existing Windows installation, offline."""
import argparse
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from . import cuphead_deep_scan as scan
from . import cuphead_original_title_source as structure
from . import cuphead_title_preload_sources as preload
from .cuphead_stage_index import data_directory
from .cuphead_original_startup_link import BOOT_PAGE_SD
from .cuphead_title_sd import plain_dir

PHASES={"local_input","managed_methods","title_structure","title_preload","local_output",
        "opening_scene","opening_shaders"}


class LocalTitleError(ValueError):
    pass


def need(ok,phase):
    if not ok:
        raise LocalTitleError(phase)


def verify_outputs(directory,names,phase):
    for name in names:
        path=directory/name
        need(path.is_file() and not path.is_symlink() and path.stat().st_size>0,phase)


OPENING_PROGRAMS={
    "receipt":"opening.json","dxbc-index":"dxbc.json","setup-source":"setup.c",
    "camera-forest-source":"camera-forest.c","camera-clone-source":"camera-clone.c",
    "grain-source":"grain.c","pica-source":"opening-vertex.c",
    "fragment-source":"opening-fragment.c","cpu-vertex-source":"opening-cpu-vertex.c",
}


def prepare(installation,output,*,bundle_root=None,methods=None,arm11_cc=None,
            prepare_opening=False,picasso=None):
    """Write private native source and SD data, but no runnable package."""
    phase="local_input"
    created=False
    opening_pages=False
    try:
        need(not prepare_opening or (arm11_cc and picasso),phase)
        data=plain_dir(data_directory(Path(installation)))
        managed=plain_dir(data/"Managed")
        assembly=managed/"Assembly-CSharp.dll"
        need(assembly.is_file() and not assembly.is_symlink() and assembly.stat().st_size>0,phase)
        bundles=plain_dir(bundle_root if bundle_root is not None else data/"StreamingAssets"/"AssetBundles")
        output=Path(output).absolute()
        plain_dir(output.parent)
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
            if methods is None:
                phase="managed_methods"
                result=scan.scan_managed_assemblies(managed,scratch)
                need(result["dnfile_available"] and result["dncil_available"] and
                     result["methods_with_il"]>0,phase)
                methods=scratch/result["il_dump"]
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
                "--bundle-root",str(bundles)])==0,phase)
            need(all((title/name).is_dir() for name in ("music","bundles")) and
                 (title/"title-pages.bin").is_file(),phase)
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
                need(layout.get("build_index")==0 and type(layout.get("texture_dimensions")) is list,phase)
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

                phase="local_output"
                # Same filesystem, freshly generated original bytes. Keep a
                # single copy of the page payload at the native runtime path.
                if opening_pages:
                    (boot_pages/BOOT_PAGE_SD.name).rename(output/"sd"/BOOT_PAGE_SD)
        phase="local_output"
        receipt={"schema":"cuphead-local-title-prep-v1","sd_relative":"sd/3ds/cuphead3ds/title",
                 "private_native_source":True,"opening_prepared":bool(prepare_opening),
                 "opening_pages_staged":opening_pages,
                 "startup_linked":False,"azahar_boot_verified":False}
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
    args=parser.parse_args(argv)
    try:
        with redirect_stdout(io.StringIO()),redirect_stderr(io.StringIO()):
            receipt=prepare(args.installation,args.output,bundle_root=args.bundle_root,
                    methods=args.managed_methods,arm11_cc=args.arm11_cc,
                    prepare_opening=args.prepare_opening,picasso=args.picasso)
    except LocalTitleError as exc:
        print(f"Original Cuphead local title: phase={exc if str(exc) in PHASES else 'unverified'} prepared=false")
        return 1
    opening="true" if receipt["opening_prepared"] else "false"
    print(f"Original Cuphead local title: prepared=true opening_prepared={opening} "
          "startup_linked=false azahar_boot_verified=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
