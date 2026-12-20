"""Private object export using existing verified compiler/proof entry points.

No handwritten managed behavior, texture data or substitute engine calls are
introduced here. This is orchestration for the caller's local source images.
"""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

from . import cuphead_arm11_aot as aot
from . import cuphead_start_fx_render_arm as render
from . import cuphead_start_fx_resources_arm as fx_resources
from . import cuphead_scene_load_level_arm as load_level
from . import cuphead_level_scene_lookup_arm as scene_lookup
from . import cuphead_scene_loader_static_arm as scene_static
from . import cuphead_scene_name_load_arm as scene_name
from . import cuphead_scene_enum_load_arm as scene_enum
from . import cuphead_scene_loop_begin_arm as scene_loop
from . import cuphead_scene_loader_instance_arm as scene_instance
from . import cuphead_scene_loader_prefab_arm as scene_prefab
from . import cuphead_scene_loader_awake_arm as scene_awake
from . import cuphead_scene_loader_alpha_arm as scene_alpha
from . import cuphead_scene_loader_dirty_arm as scene_dirty
from . import cuphead_canvas_registry_arm as canvas_registry
from . import cuphead_canvas_element_list_arm as canvas_list
from .cuphead_collision_layout import Metadata
from .cuphead_original_boot_scene import file_sha
from .cuphead_stage_index import data_directory

GAME="Assembly-CSharp.dll"
NATIVE=Path(__file__).resolve().with_name("native")


TRANSFORM_INPUTS={
    GAME:(0x06000a11,0x06000a13,0x06000a15,0x06000a17,0x06000a1a),
    "UnityEngine.CoreModule.dll":(0x060008c4,0x060008f2,0x060008f3,0x06000908),
    "mscorlib.dll":(0x060006b3,0x060006b4,0x060006b5),
}


def read_transform_records(methods):
    """Collect the audited slice in one pass; preserve per-assembly ambiguity checks."""
    wanted={(assembly,token) for assembly,tokens in TRANSFORM_INPUTS.items() for token in tokens}
    selected={}
    seen={assembly:set() for assembly in TRANSFORM_INPUTS}
    with methods.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            record=json.loads(line)
            assembly=record.get("assembly")
            if assembly not in seen:
                continue
            token=aot.method_id(record["metadata_token"])
            if token in seen[assembly]:
                raise ValueError("private_transform_ambiguous_method")
            seen[assembly].add(token)
            key=(assembly,token)
            if key in wanted:
                selected[key]=record
    if selected.keys()!=wanted:
        raise ValueError("private_transform_missing_method")
    return [selected[assembly,token] for assembly,tokens in TRANSFORM_INPUTS.items() for token in tokens]


def compile_transform(methods,index,output,cc):
    """Use the original-source transform audit's existing layout contract."""
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    records=read_transform_records(methods)
    types=json.loads(index.read_text(encoding="utf-8"))
    selected={
        "classes":[c for c in types["classes"] if
                   (c["assembly"],c["full_name"]) in
                   (("UnityEngine.CoreModule.dll","UnityEngine.Vector3"),("mscorlib.dll","System.Nullable`1"))],
        "type_references":[r for r in types["type_references"] if r["assembly"]==GAME and
                           r["metadata_token"] in ("0x01000003","0x01000008","0x0100009c")],
    }
    with tempfile.TemporaryDirectory(dir=output.parent) as d:
        tmp=Path(d)
        layout=tmp/"layout.json"
        layout.write_text(json.dumps(dict(
            assembly=GAME, fields={}, ref_types={"0x01000003":"UnityEngine.Transform"},
            external_types={"0x01000003":"UnityEngine.Transform","0x01000008":"UnityEngine.Vector3"},
            value_types={"0x01000008":12},unity_registry=True,
            nullable_float=False,transform_helpers=True)),encoding="utf-8")
        scoped=tmp/"methods.jsonl"
        scoped.write_text("".join(json.dumps(r)+"\n" for r in records),encoding="utf-8")
        scoped_index=tmp/"types.json"
        scoped_index.write_text(json.dumps(selected),encoding="utf-8")
        result=subprocess.run([sys.executable,"-m","tools.cuphead_builder.cuphead_arm11_aot",
                               str(scoped),"--type-index",str(scoped_index),"--layout",str(layout),
                               "--method","0x06000a17","--cc",cc,"--output",str(output)],
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,check=False)
        if result.returncode or not output.is_file():
            # Keep private IL and generated C out of CI logs. Only report a fixed
            # category, never splice stderr or exception text into the log.
            diagnostic=result.stderr.lower()
            if "unused-function" in diagnostic or "unused-variable" in diagnostic:
                category="compiler_unused"
            elif "error:" in diagnostic and "arm11 aot:" in diagnostic:
                category="compiler_error"
            elif "arm11 aot:" in diagnostic:
                category="aot_validation"
            elif "traceback" in diagnostic:
                category="python_error"
            else:
                category="missing_output"
            print("Private transform compiler diagnostic: "+category)
            raise ValueError("private_transform_export_failed")


def compile_renderer(installation,methods,output,cc):
    """Bind the existing authenticated provider, never create a substitute."""
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    asm=data_directory(installation)/"Managed"/GAME
    image=file_sha(asm)
    metadata=Metadata(asm)
    try:
        params=render.prove(metadata,aot.read_methods(methods,GAME),image)
    finally:
        metadata.close()
    source=render.emit(*params)
    render.verify_arm11(source,params[1],params[2],cc)
    if file_sha(asm)!=image:
        raise ValueError("private_renderer_source_changed")
    aot.compile_object(source,output,[*shlex.split(cc),"-I"+str(NATIVE)])


def compile_scene_load_level(installation,methods,output,cc):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    asm=data_directory(installation)/"Managed"/GAME
    image=file_sha(asm)
    metadata=Metadata(asm)
    try:
        records=aot.read_methods(methods,GAME)
        source=load_level.emit(load_level.prove(metadata,records[load_level.ENTRY]))
    finally:
        metadata.close()
    load_level.verify_arm11(source,cc)
    if file_sha(asm)!=image:
        raise ValueError("private_scene_load_level_source_changed")
    aot.compile_object(source,output,shlex.split(cc))


def compile_level_scene_lookup(installation,methods,output,cc):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    asm=data_directory(installation)/"Managed"/GAME
    image=file_sha(asm)
    metadata=Metadata(asm)
    try:
        record=aot.read_methods(methods,GAME)[scene_lookup.ENTRY]
        lookup=scene_lookup.prove(metadata,record,image)
        source=scene_lookup.emit(lookup)
    finally:
        metadata.close()
    scene_lookup.verify_arm11(source,lookup,cc)
    if file_sha(asm)!=image:
        raise ValueError("private_level_scene_lookup_source_changed")
    aot.compile_object(source,output,[*shlex.split(cc),"-I"+str(NATIVE)])


def compile_scene_loader_static(installation,methods,output,cc):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    asm=data_directory(installation)/"Managed"/GAME
    image=file_sha(asm)
    metadata=Metadata(asm)
    try:
        proof=scene_static.prove(metadata,aot.read_methods(methods,GAME),image)
        source=scene_static.emit(proof)
    finally:
        metadata.close()
    scene_static.verify_arm11(source,cc)
    if file_sha(asm)!=image:
        raise ValueError("private_scene_loader_static_source_changed")
    aot.compile_object(source,output,[*shlex.split(cc),"-I"+str(NATIVE)])


def compile_scene_name_load(installation,methods,output,cc):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    asm=data_directory(installation)/"Managed"/GAME
    image=file_sha(asm)
    metadata=Metadata(asm)
    try:
        records=aot.read_methods(methods,GAME)
        source=scene_name.emit(scene_name.prove(metadata,records,image))
        pipeline=(scene_static.emit(scene_static.prove(metadata,records,image))
                  + scene_lookup.emit(scene_lookup.prove(metadata,records[scene_lookup.ENTRY],image))
                  + load_level.emit(load_level.prove(metadata,records[load_level.ENTRY])))
    finally:
        metadata.close()
    scene_name.verify_arm11(source,cc,pipeline=pipeline)
    if file_sha(asm)!=image:
        raise ValueError("private_scene_name_load_source_changed")
    aot.compile_object(source,output,[*shlex.split(cc),"-I"+str(NATIVE)])


def compile_scene_enum_load(installation,methods,output,cc):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    asm=data_directory(installation)/"Managed"/GAME
    image=file_sha(asm)
    metadata=Metadata(asm)
    try:
        records=aot.read_methods(methods,GAME)
        source=scene_enum.emit(scene_enum.prove(metadata,records,image))
        pipeline=(scene_static.emit(scene_static.prove(metadata,records,image))
                  + scene_lookup.emit(scene_lookup.prove(metadata,records[scene_lookup.ENTRY],image))
                  + load_level.emit(load_level.prove(metadata,records[load_level.ENTRY]))
                  + scene_name.emit(scene_name.prove(metadata,records,image)))
    finally:
        metadata.close()
    scene_enum.verify_arm11(source,cc,pipeline=pipeline)
    if file_sha(asm)!=image:
        raise ValueError("private_scene_enum_load_source_changed")
    aot.compile_object(source,output,[*shlex.split(cc),"-I"+str(NATIVE)])


def compile_scene_loop_begin(installation,methods,output,cc):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    asm=data_directory(installation)/"Managed"/GAME
    image=file_sha(asm)
    metadata=Metadata(asm)
    try:
        records=aot.read_methods(methods,GAME)
        source=scene_loop.emit(scene_loop.prove(metadata,records,image))
        pipeline=(scene_static.emit(scene_static.prove(metadata,records,image))
                  + scene_name.emit(scene_name.prove(metadata,records,image)))
    finally:
        metadata.close()
    scene_loop.verify_arm11(source,cc,pipeline=pipeline)
    if file_sha(asm)!=image:
        raise ValueError("private_scene_loop_begin_source_changed")
    aot.compile_object(source,output,[*shlex.split(cc),"-I"+str(NATIVE)])


def compile_scene_loader_instance(installation,methods,output,cc):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    asm=data_directory(installation)/"Managed"/GAME
    image=file_sha(asm)
    metadata=Metadata(asm)
    try:
        key=scene_instance.prove(metadata,aot.read_methods(methods,GAME),image)
    finally:
        metadata.close()
    scene_instance.prove_prefab(installation,key)
    source=scene_instance.emit(key)
    scene_instance.verify_arm11(source,cc)
    if file_sha(asm)!=image:
        raise ValueError("private_scene_loader_instance_source_changed")
    aot.compile_object(source,output,[*shlex.split(cc),"-I"+str(NATIVE)])


def compile_scene_loader_prefab(installation,methods,output,cc):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    asm=data_directory(installation)/"Managed"/GAME
    image=file_sha(asm)
    metadata=Metadata(asm)
    try:
        plan=scene_prefab.plan(installation,metadata,aot.read_methods(methods,GAME),image)
        source=scene_prefab.emit(plan)
    finally:
        metadata.close()
    scene_prefab.verify_arm11(source,cc)
    if file_sha(asm)!=image:
        raise ValueError("private_scene_loader_prefab_source_changed")
    aot.compile_object(source,output,[*shlex.split(cc),"-I"+str(NATIVE)])


def compile_scene_loader_awake(installation,methods,output,cc):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    asm=data_directory(installation)/"Managed"/GAME
    image=file_sha(asm)
    metadata=Metadata(asm)
    try:
        records=aot.read_methods(methods,GAME)
        key=scene_awake.prove(metadata,records,image)
        statics=scene_static.emit(scene_static.prove(metadata,records,image))
        structure=scene_prefab.emit(scene_prefab.plan(installation,metadata,records,image))
    finally:
        metadata.close()
    scene_awake.verify_arm11(structure,key,cc,statics=statics)
    if file_sha(asm)!=image:
        raise ValueError("private_scene_loader_awake_source_changed")
    aot.compile_object(scene_awake.emit(),output,[*shlex.split(cc),"-I"+str(NATIVE)])


def compile_scene_loader_alpha(installation,methods,output,cc):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    asm=data_directory(installation)/"Managed"/GAME
    image=file_sha(asm)
    metadata=Metadata(asm)
    try:
        records=aot.read_methods(methods,GAME)
        key=scene_awake.prove(metadata,records,image)
        statics=scene_static.emit(scene_static.prove(metadata,records,image))
        source=scene_alpha.emit(scene_alpha.prove(metadata,records,image))
        structure=scene_prefab.emit(scene_prefab.plan(installation,metadata,records,image))
    finally:
        metadata.close()
    scene_alpha.verify_words(source,cc)
    scene_awake.verify_arm11(structure,key,cc,statics=statics,alpha=source)
    if file_sha(asm)!=image:
        raise ValueError("private_scene_loader_alpha_source_changed")
    aot.compile_object(source,output,[*shlex.split(cc),"-I"+str(NATIVE)])


def compile_scene_loader_dirty(installation,methods,output,cc):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    asm=data_directory(installation)/"Managed"/GAME
    image=file_sha(asm)
    metadata=Metadata(asm)
    try:
        records=aot.read_methods(methods,GAME)
        key=scene_awake.prove(metadata,records,image)
        statics=scene_static.emit(scene_static.prove(metadata,records,image))
        source=scene_dirty.emit(scene_dirty.prove(metadata,records,image))
        alpha=scene_alpha.emit(scene_alpha.prove(metadata,records,image))
        structure=scene_prefab.emit(scene_prefab.plan(installation,metadata,records,image))
    finally:
        metadata.close()
    scene_dirty.verify_arm11(source,cc)
    scene_awake.verify_arm11(structure,key,cc,statics=statics,alpha=alpha,dirty=source)
    if file_sha(asm)!=image:
        raise ValueError("private_scene_loader_dirty_source_changed")
    aot.compile_object(source,output,[*shlex.split(cc),"-I"+str(NATIVE)])


def compile_canvas_registry(installation,methods,output,cc):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    asm=data_directory(installation)/"Managed"/GAME
    image=file_sha(asm)
    metadata=Metadata(asm)
    try:
        source=canvas_registry.emit(canvas_registry.prove(metadata,aot.read_methods(methods,GAME),image))
    finally:
        metadata.close()
    canvas_registry.verify_arm11(source,cc)
    if file_sha(asm)!=image:
        raise ValueError("private_canvas_registry_source_changed")
    aot.compile_object(source,output,[*shlex.split(cc),"-I"+str(NATIVE)])


def compile_canvas_element_list(installation,methods,output,cc):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    asm=data_directory(installation)/"Managed"/GAME
    image=file_sha(asm)
    metadata=Metadata(asm)
    try:
        proof=canvas_list.prove(metadata,aot.read_methods(methods,GAME),image)
        source=canvas_list.emit(proof)
    finally:
        metadata.close()
    canvas_list.verify_arm11(source,cc)
    canvas_registry.verify_arm11(canvas_registry.emit(proof),cc,list_source=source)
    if file_sha(asm)!=image:
        raise ValueError("private_canvas_element_list_source_changed")
    aot.compile_object(source,output,[*shlex.split(cc),"-I"+str(NATIVE)])


def compile_opening_resources(installation,methods,output,cc,*,include_initializer=True):
    if output.exists() or output.is_symlink():
        raise FileExistsError(output)
    asm=data_directory(installation)/"Managed"/GAME
    image=file_sha(asm)
    metadata=Metadata(asm)
    try:
        records=aot.read_methods(methods,GAME)
        key=fx_resources.prove(metadata,records,image)
        camera=fx_resources.source_camera(installation,key,metadata,image)
        initializer=fx_resources.init.emit(records)
    finally:
        metadata.close()
    source=fx_resources.emit()
    fx_resources.verify_arm11(source,initializer,cc,camera=camera)
    if file_sha(asm)!=image:
        raise ValueError("private_opening_resources_source_changed")
    aot.compile_object(source+(initializer if include_initializer else ""),output,
                       [*shlex.split(cc),"-I"+str(NATIVE)],quiet=True)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind",choices=("transform","renderer","scene-load-level","level-scene-lookup","scene-loader-static","scene-name-load","scene-enum-load","scene-loop-begin","scene-loader-instance","scene-loader-prefab","scene-loader-awake","scene-loader-alpha","scene-loader-dirty","canvas-registry","canvas-element-list","opening-resources"))
    p.add_argument("--installation",type=Path,required=True)
    p.add_argument("--methods",type=Path,required=True)
    p.add_argument("--type-index",type=Path)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--cc",default="arm-none-eabi-gcc")
    a=p.parse_args(argv)
    if a.kind=="transform" and a.type_index is None:
        p.error("transform requires --type-index")
    try:
        if a.kind=="transform":
            compile_transform(a.methods,a.type_index,a.output,a.cc)
        elif a.kind=="renderer":
            compile_renderer(a.installation,a.methods,a.output,a.cc)
        elif a.kind=="scene-load-level":
            compile_scene_load_level(a.installation,a.methods,a.output,a.cc)
        elif a.kind=="level-scene-lookup":
            compile_level_scene_lookup(a.installation,a.methods,a.output,a.cc)
        elif a.kind=="scene-loader-static":
            compile_scene_loader_static(a.installation,a.methods,a.output,a.cc)
        elif a.kind=="scene-name-load":
            compile_scene_name_load(a.installation,a.methods,a.output,a.cc)
        elif a.kind=="scene-enum-load":
            compile_scene_enum_load(a.installation,a.methods,a.output,a.cc)
        elif a.kind=="scene-loop-begin":
            compile_scene_loop_begin(a.installation,a.methods,a.output,a.cc)
        elif a.kind=="scene-loader-instance":
            compile_scene_loader_instance(a.installation,a.methods,a.output,a.cc)
        elif a.kind=="scene-loader-prefab":
            compile_scene_loader_prefab(a.installation,a.methods,a.output,a.cc)
        elif a.kind=="scene-loader-awake":
            compile_scene_loader_awake(a.installation,a.methods,a.output,a.cc)
        elif a.kind=="scene-loader-alpha":
            compile_scene_loader_alpha(a.installation,a.methods,a.output,a.cc)
        elif a.kind=="scene-loader-dirty":
            compile_scene_loader_dirty(a.installation,a.methods,a.output,a.cc)
        elif a.kind=="canvas-registry":
            compile_canvas_registry(a.installation,a.methods,a.output,a.cc)
        elif a.kind=="canvas-element-list":
            compile_canvas_element_list(a.installation,a.methods,a.output,a.cc)
        else:
            compile_opening_resources(a.installation,a.methods,a.output,a.cc)
    except (Exception,SystemExit):
        # Object inputs and generated code are private; CI emits only the phase.
        print("Private existing object export: kind="+a.kind+" status=failed")
        return 1
    print("Private existing object export: kind="+a.kind+" status=compiled")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
