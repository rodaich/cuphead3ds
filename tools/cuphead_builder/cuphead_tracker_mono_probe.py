"""Measure the original release tracker under Cuphead's bundled Windows Mono.

Only a fixed Unity SDK value type is observed. No Unity methods, graphics,
scene, or game entry point are invoked. No original files are exported.
"""
import argparse
import ctypes as c
from pathlib import Path

from .cuphead_collision_layout import Metadata,identity,rows,table_name,type_name
from .cuphead_levels_mono_runtime_probe import (
    ProbeError,architecture,available,exact_class,inputs,require,run_child,
)
from .cuphead_original_boot_scene import file_sha

CORE="UnityEngine.CoreModule"
NAME="DrivenRectTransformTracker"
FULL="UnityEngine."+NAME
MONO_PUBLIC_KEY_TOKEN=bytes.fromhex("b77a5c561934e089")


def metadata(game,core,corlib):
    """Authenticate the original fieldless release TypeDef and its CLR base."""
    md=Metadata(game)
    try:
        expected=[r for r in rows(md.game.net.mdtables,"AssemblyRef") if str(r.Name)==CORE]
        table=md.load(core).net.mdtables
        actual=list(rows(table,"Assembly"))
        require(len(expected)==len(actual)==1 and identity(expected[0])==identity(actual[0]),
                "tracker_core_identity_unverified")
        matches=[(i,r) for i,r in enumerate(rows(table,"TypeDef"),1) if type_name(r)==FULL]
        require(len(matches)==1,"tracker_typedef_unverified")
        rid,tracker=matches[0]
        parent=tracker.Extends
        require(tracker.Flags.tdSequentialLayout and not tracker.Flags.tdExplicitLayout and
                not tracker.Flags.tdAutoLayout and not any(not f.row.Flags.fdStatic for f in tracker.FieldList)
                and not any(r.Owner.row is tracker for r in rows(table,"GenericParam")) and
                not any(r.NestedClass.row is tracker for r in rows(table,"NestedClass")) and
                table_name(parent)=="TypeRef" and parent.row is not None and
                any(r is parent.row for r in rows(table,"TypeRef")) and type_name(parent.row)=="System.ValueType",
                "tracker_fieldless_type_unverified")
        scope=parent.row.ResolutionScope
        signed=list(rows(md.load(corlib).net.mdtables,"Assembly"))
        require(table_name(scope)=="AssemblyRef" and scope.row is not None and len(signed)==1 and
                identity(signed[0])==identity(scope.row) and
                identity(signed[0])[0]=="mscorlib" and identity(signed[0])[-1]==MONO_PUBLIC_KEY_TOKEN,
                "tracker_signed_corlib_unverified")
        declared=[r for r in rows(table,"ClassLayout") if r.Parent.row is tracker]
        require(len(declared)<=1,"tracker_layout_metadata_ambiguous")
        layout=None if not declared else (declared[0].ClassSize,declared[0].PackingSize)
        return 0x02000000|rid,layout
    finally:
        md.close()


def observe(api,domain,core,token):
    require(available(api,"mono_class_value_size"),"tracker_mono_value_size_export_unavailable")
    size_of=api.mono_class_value_size
    size_of.restype=c.c_int32
    size_of.argtypes=[c.c_void_p,c.POINTER(c.c_uint32)]
    assembly=api.mono_domain_assembly_open(domain,str(core).encode("utf-8"))
    image=api.mono_assembly_get_image(assembly) if assembly else None
    loaded=api.mono_image_get_filename(image) if image else None
    require(loaded and Path(loaded.decode("utf-8")).samefile(core),"tracker_mono_image_mismatch")
    cls=exact_class(api,image,token,b"UnityEngine",NAME.encode("ascii"))
    require(cls,"tracker_mono_type_unverified")
    alignment=c.c_uint32(0)
    size=size_of(cls,c.byref(alignment))
    require(0<=size<=64 and alignment.value in (1,2,4,8,16),"tracker_mono_value_size_invalid")
    return size,alignment.value


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("--framework",choices=("v2.0.50727","v4.0.30319"),default="v2.0.50727")
    args=p.parse_args(argv)
    try:
        dll,game,clr=inputs(args.root)
        core=game.with_name(CORE+".dll")
        require(core.is_file() and not core.is_symlink() and core.resolve().parent==game.parent,
                "tracker_core_missing")
        inputs_before=[file_sha(p) for p in (dll,game,clr,core)]
        token,layout=metadata(game,core,clr)
        size,align=run_child(args.root,args.framework,
                             scoped_observer=lambda api,_clr,domain:observe(api,domain,core,token))
        require(inputs_before==[file_sha(p) for p in (dll,game,clr,core)],"tracker_source_images_changed")
        # This is the SDK image fingerprint and two native dimensions, not
        # DLL bytes, proprietary script field records, or archive location.
        declared="none" if layout is None else ("one" if layout[0]==1 else "other")
        print(f"Original release tracker Mono: size={size} align={align} arch={architecture(dll)} "
              f"declared={declared} core_sha256={inputs_before[-1]}")
    except ProbeError as err:
        safe={"tracker_core_missing","tracker_typedef_unverified","tracker_fieldless_type_unverified",
              "tracker_core_identity_unverified","tracker_signed_corlib_unverified","tracker_layout_metadata_ambiguous",
              "tracker_mono_value_size_export_unavailable","tracker_mono_image_mismatch","tracker_mono_type_unverified",
              "tracker_mono_value_size_invalid","tracker_source_images_changed"}
        print("Original release tracker Mono: "+(str(err) if str(err) in safe else "bundled_mono_preflight_unverified"))
        return 1
    except Exception:
        print("Original release tracker Mono: observation_unverified")
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
