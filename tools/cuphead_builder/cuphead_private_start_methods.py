"""Export the verified original startup-methods slice as a private ARM relocatable."""
import argparse
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile

from . import cuphead_arm11_aot as aot
from . import cuphead_arm11_runtime_link as core
from . import cuphead_boot_awake_probe as awake
from . import cuphead_deep_scan as audit
from . import cuphead_original_boot_scene as scene
from . import cuphead_private_object_bind as elf
from . import cuphead_startup_prefab_source as prefab
from .cuphead_levels_private_data import exclusive_write
from .cuphead_original_startup_link import CLONE_METHODS, SETTINGS_METHODS
from .cuphead_prepare_local_title import local_output_path,snapshot_game_methods,startup_settings_modules_present
from .cuphead_stage_index import data_directory
from .cuphead_title_sd import plain_dir

GAME="Assembly-CSharp.dll"
CORLIB="mscorlib.dll"
UNITS=("awake","start","prefab-awake","prefab-spatial")
REQUIRED=CLONE_METHODS | SETTINGS_METHODS | {
    "cup_aot_06000d9b","cup_aot_06000d9c","cup_aot_player_manager_awake",
    "cup_boot_start_pipeline_bind_original","cup_start_fx_render_original",
    "cup_boot_prefab_spatial","cup_boot_prefab_canvas_view_count",
}


def require(value,reason):
    if not value:
        raise ValueError(reason)


def inspect(obj,nm):
    elf.arm_object(obj)
    defs,weak=elf.definitions(nm,obj)
    pending=core.undefined_symbols(nm,obj)
    require(REQUIRED<=defs and not weak and "main" not in defs and
            "cup_original_startup_provider_prepare" not in defs and not (defs & pending),
            "startup_managed_slice_incomplete")
    return len(defs),len(pending)


def scan(managed,name,directory):
    directory.mkdir(mode=0o700)
    r=audit.scan_managed_assemblies(managed,directory,assembly_filename=name)
    asm=r["assemblies"]
    require(r["dnfile_available"] and r["dncil_available"] and r["methods_with_il"]>0 and
            len(asm)==1 and asm[0]["sha256"]==scene.file_sha(managed/name),
            "startup_managed_slice_audit")
    return directory/r["il_dump"]


def build(installation,output,compiler,nm,*,methods=None):
    data=plain_dir(data_directory(installation))
    managed=plain_dir(data/"Managed")
    originals=tuple(sorted(managed.glob("*.dll")))
    require({GAME,CORLIB} <= {p.name for p in originals} and
            all(p.is_file() and not p.is_symlink() for p in originals),
            "startup_managed_slice_originals")
    require(startup_settings_modules_present(managed),"startup_managed_slice_settings_modules")
    images=tuple(scene.file_sha(p) for p in originals)
    output=local_output_path(output)
    directory=output.parent
    require(not output.exists() and not output.is_symlink() and not output.is_relative_to(data.parent),
            "startup_managed_slice_output")
    cc,nm=shlex.split(compiler),shlex.split(nm)
    require(cc and nm,"startup_managed_slice_toolchain")
    with tempfile.TemporaryDirectory(prefix=".startup-managed-",dir=directory) as temp:
        tmp=Path(temp)
        if methods is None:
            game=scan(managed,GAME,tmp/"game")
        else:
            game=snapshot_game_methods(Path(methods).absolute(),tmp/"game.jsonl",
                                       managed/GAME,scene.file_sha(managed/GAME))
        mono=scan(managed,CORLIB,tmp/"corlib")
        il=tmp/"methods.jsonl"
        with il.open("xb") as stream:
            for path in (game,mono):
                with path.open("rb") as f:
                    shutil.copyfileobj(f,stream,1<<20)
        boot=scene.plan(data)
        prefab_doc=tmp/"prefab.json"
        # Reuse the proof path that emits the authored spatial/layout companion.
        with redirect_stdout(io.StringIO()):
            require(prefab.main([str(data),str(il),"--private-output",str(prefab_doc),
                    "--private-spatial-source",str(tmp/"prefab-spatial.c")])==0,
                    "startup_managed_slice_prefab")

        with redirect_stdout(io.StringIO()):
            awake.probe(managed/GAME,il,boot,json.loads(prefab_doc.read_text(encoding="utf-8")),
                first_awake_source=tmp/"awake.c",first_start_source=tmp/"start.c",
                prefab_awake_source=tmp/"prefab-awake.c",structure_compiler=compiler,
                require_start_pipeline=True)
        objects=[]
        for unit in UNITS:
            src=tmp/(unit+".c")
            require(src.is_file() and src.stat().st_size>0,"startup_managed_slice_source")
            obj=tmp/(unit+".o")
            aot.compile_object(src.read_text(encoding="ascii"),obj,[*cc,"-I"+str(core.NATIVE)],quiet=True)
            elf.arm_object(obj)
            objects.append(obj)
        bound=tmp/"original-start-methods.o"
        subprocess.run([*cc,*core.FLAGS,"-nostdlib","-r",*map(str,objects),"-o",str(bound)],
                       check=True,capture_output=True)
        result=inspect(bound,nm)
        require(tuple(sorted(managed.glob("*.dll")))==originals and
                tuple(scene.file_sha(p) for p in originals)==images,
                "startup_managed_slice_source_changed")
        exclusive_write(output,bound.read_bytes())
    return result


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("installation",type=Path)
    p.add_argument("--private-output",type=Path,required=True)
    p.add_argument("--managed-methods",type=Path)
    p.add_argument("--cc",default=os.environ.get("ARM11_CC","arm-none-eabi-gcc"))
    p.add_argument("--nm",default=os.environ.get("ARM11_NM","arm-none-eabi-nm"))
    a=p.parse_args(argv)
    try:
        defined,imports=build(a.installation,a.private_output,a.cc,a.nm,methods=a.managed_methods)
    except (ValueError,OSError,KeyError,TypeError,ImportError,subprocess.SubprocessError) as exc:
        message=str(exc)
        print("Original startup methods: "+(message if message.startswith("startup_managed_slice_")
              else "source_or_toolchain_refused")+"; executable=false")
        return 1
    print(f"Original startup methods: linked=true strong={defined} unresolved={imports}; executable=false")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
