"""Privately exercise Enum.GetValues using the game's own Windows Mono runtime.

This runs no game entry point, Unity scene, save code, or native engine methods.
Use the official Mono embedding API, with exact DLL image paths and CLI tokens:
https://www.mono-project.com/docs/advanced/embedding/
"""
import argparse
import ctypes as c
import json
import os
from pathlib import Path
import struct
import subprocess
import sys

from .cuphead_collision_layout import Metadata, rows, table_name, type_name
from .cuphead_levels_values_proof import LEVELS, LEVEL_COUNT, read_i4_constants
from .cuphead_playerdata_layout import signed_mscorlib
from .cuphead_transform_list_proof import at, exact_method


class ProbeError(RuntimeError):
    """Every message is a fixed, non-sensitive stage label."""


def require(ok, label):
    if not ok:
        raise ProbeError(label)


# The installation locator is intentionally closed: never fall back to system Mono.
CANDIDATES = tuple(Path(base, name) for base in (
    "Cuphead_Data/Mono", "Cuphead_Data/Mono/EmbedRuntime",
    "Cuphead_Data/MonoBleedingEdge/EmbedRuntime", "MonoBleedingEdge/EmbedRuntime",
) for name in ("mono.dll", "mono-2.0-bdwgc.dll", "mono-2.0-sgen.dll"))
IMAGE_MACHINE = {"x86": 0x14c, "x64": 0x8664}
SUCCESS = "original_levels_mono_runtime_verified"
FAILURE = "original_levels_mono_runtime_unverified"


def inputs(root):
    root = root.resolve(strict=True)
    managed = root / "Cuphead_Data" / "Managed"
    found = [root / x for x in CANDIDATES if (root / x).is_file()]
    require(len(found)==1, "bundled_mono_missing_or_ambiguous")
    dll = found[0]
    game, clr = managed / "Assembly-CSharp.dll", managed / "mscorlib.dll"
    for f in (dll, game, clr):
        require(f.is_file() and f.relative_to(root)==f.resolve().relative_to(root),
                "bundled_image_not_exact")
    return dll, game, clr


def architecture(dll):
    with dll.open("rb") as f:
        dos = f.read(64)
        require(len(dos)==64 and dos[:2]==b"MZ", "bundled_mono_not_pe")
        pe = struct.unpack_from("<I", dos, 60)[0]
        require(64 <= pe <= 1024*1024, "bundled_mono_bad_pe_offset")
        f.seek(pe)
        head = f.read(6)
        require(len(head)==6 and head[:4]==b"PE\0\0", "bundled_mono_not_pe")
    machine = int.from_bytes(head[4:], "little")
    for name, value in IMAGE_MACHINE.items():
        if machine==value:
            return name
    raise ProbeError("bundled_mono_arch_unsupported")


def metadata(game, clr):
    md = Metadata(game)
    try:
        tables = md.game.net.mdtables
        enum = at(tables,"TypeDef",LEVELS & 0xffffff)
        require(str(at(tables,"Assembly",1).Name)=="Assembly-CSharp" and
                type_name(enum)=="Levels" and table_name(enum.Extends)=="TypeRef",
                "source_levels_wrong_identity")
        _, linked = signed_mscorlib(md,enum.Extends.row,"System.Enum")
        require(md.load(clr).net.mdtables is linked and
                type_name(at(linked,"TypeDef",0x28))=="System.Enum",
                "source_corlib_wrong_identity")
        entry = exact_method(linked,0x28,0x3cb,"GetValues","00011280a41280cc")
        native = exact_method(linked,0x661,0x3e17,"get_enum_info","0002011280cc10119984")
        require(entry.Flags.mdStatic and entry.Rva and native.Flags.mdStatic
                and native.ImplFlags.miInternalCall and not native.Rva,
                "source_mono_enum_boundary_mismatch")
        return read_i4_constants(tables,enum).unsigned_order_words
    finally:
        md.close()


def bind(dll):
    P, S, U, I = c.c_void_p, c.c_char_p, c.c_uint32, c.c_int
    signatures = {
        "mono_set_assemblies_path": (None, S),
        "mono_set_dirs": (None, S, S),
        "mono_jit_init_version": (P, S, S),
        "mono_jit_cleanup": (None, P),
        "mono_get_corlib": (P,),
        "mono_domain_assembly_open": (P, P, S),
        "mono_assembly_get_image": (P, P),
        "mono_image_get_filename": (S, P),
        "mono_get_method": (P, P, U, P),
        "mono_class_get": (P, P, U),
        "mono_class_get_type": (P, P),
        "mono_type_get_object": (P, P, P),
        "mono_runtime_invoke": (P, P, P, c.POINTER(P), c.POINTER(P)),
        "mono_gchandle_new": (U, P, I),
        "mono_gchandle_get_target": (P, U),
        "mono_gchandle_free": (None, U),
        "mono_object_get_class": (P, P),
        "mono_class_get_element_class": (P, P),
        "mono_array_length": (c.c_size_t, P),
        "mono_array_addr_with_size": (P, P, I, c.c_size_t),
    }
    for name, (result, *args) in signatures.items():
        entry = getattr(dll, name, None)
        require(entry is not None, "bundled_mono_missing_embedding_export")
        entry.restype, entry.argtypes = result, args


def checked_calls(api, game_image, corlib, domain, words):
    get_values = api.mono_get_method(corlib, 0x060003cb, None)
    enum = api.mono_class_get(game_image,LEVELS)
    require(get_values and enum, "mono_token_lookup_failed")
    to_reflect = api.mono_class_get_type(enum)
    require(to_reflect, "mono_enum_type_lookup_failed")
    reflection_type = api.mono_type_get_object(domain,to_reflect)
    require(reflection_type, "mono_enum_reflection_failed")
    handles = []

    def pin(obj):
        h = api.mono_gchandle_new(obj,1)
        require(h != 0, "mono_pin_failed")
        handles.append(h)
        return h

    try:
        reflection = pin(reflection_type)

        def call():
            args = (c.c_void_p * 1)(api.mono_gchandle_get_target(reflection))
            exception = c.c_void_p()
            result = api.mono_runtime_invoke(get_values,None,args,c.byref(exception))
            require(not exception.value and result, "mono_enum_get_values_threw")
            return pin(result)

        def read(handle):
            a = api.mono_gchandle_get_target(handle)
            cls = api.mono_object_get_class(a)
            require(cls and api.mono_class_get_element_class(cls)==enum
                    and api.mono_array_length(a)==LEVEL_COUNT,
                    "mono_enum_array_shape_mismatch")
            addresses = tuple(api.mono_array_addr_with_size(a,4,i) for i in range(LEVEL_COUNT))
            require(all(addresses), "mono_enum_array_storage_failed")
            return a, addresses, tuple(c.c_uint32.from_address(x).value for x in addresses)

        h1 = call()
        a1, addr, v1 = read(h1)
        require(v1==words, "mono_enum_words_mismatch")
        # Scalar-only write in the private process, never touching an assembly.
        c.c_uint32.from_address(addr[0]).value ^= 0xffffffff
        h2 = call()
        a2, _, v2 = read(h2)
        require(a1!=a2 and v2==words, "mono_enum_not_independent_clone")
        require(read(h1)[2] == ((words[0] ^ 0xffffffff), *words[1:]),
                "mono_enum_first_array_not_preserved")
    finally:
        for h in reversed(handles):
            api.mono_gchandle_free(h)


def run_child(root, framework):
    require(os.name=="nt", "windows_required")
    dll, game, clr = inputs(root)
    require(architecture(dll)==("x64" if c.sizeof(c.c_void_p)==8 else "x86"),
            "bundled_mono_python_arch_mismatch")
    words = metadata(game,clr)
    with os.add_dll_directory(str(dll.parent)):
        try:
            api = c.CDLL(str(dll),winmode=0x1100)  # DLL_LOAD_DIR | DEFAULT_DIRS
        except OSError:
            raise ProbeError("bundled_mono_loader_failed") from None
        bind(api)
        managed = str(game.parent).encode("utf-8")
        api.mono_set_dirs(managed,managed)
        api.mono_set_assemblies_path(managed)
        domain = api.mono_jit_init_version(b"CupheadLevelsProof",framework.encode("ascii"))
        require(domain, "mono_domain_start_failed")
        try:
            corlib = api.mono_get_corlib()
            require(corlib, "mono_corlib_load_failed")
            loaded = api.mono_image_get_filename(corlib)
            require(loaded and Path(loaded.decode("utf-8")).samefile(clr), "mono_corlib_path_mismatch")
            assembly = api.mono_domain_assembly_open(domain,str(game).encode("utf-8"))
            require(assembly, "mono_game_image_load_failed")
            image = api.mono_assembly_get_image(assembly)
            loaded = api.mono_image_get_filename(image) if image else None
            require(loaded and Path(loaded.decode("utf-8")).samefile(game), "mono_game_image_path_mismatch")
            checked_calls(api,image,corlib,domain,words)
        finally:
            api.mono_jit_cleanup(domain)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--framework",choices=("v2.0.50727","v4.0.30319"), default="v2.0.50727")
    parser.add_argument("--architecture", action="store_true")
    parser.add_argument("--child",action="store_true",help=argparse.SUPPRESS)
    arg = parser.parse_args(argv)
    try:
        if arg.architecture:
            # This prints only the architecture, for selecting the Windows host.
            print(architecture(inputs(arg.root)[0]))
            return 0
        if arg.child:
            run_child(arg.root,arg.framework)
        else:
            # Run privately; do not emit native crash/assertion output or paths.
            env = {k:v for k,v in os.environ.items()
                   if not k.upper().startswith(("MONO_","CUPHEAD_INSTALLATION_URL","CUPHEAD_ASSETBUNDLE_URL"))}
            result = subprocess.run([sys.executable,"-m","tools.cuphead_builder.cuphead_levels_mono_runtime_probe",str(arg.root),
                                     "--framework",arg.framework,"--child"],
                                    env=env,capture_output=True,timeout=60,check=False)
            checked = {SUCCESS, *(f"{FAILURE}:{x}" for x in (
                "windows_required","bundled_mono_missing_or_ambiguous","bundled_mono_arch_unsupported",
                "bundled_mono_python_arch_mismatch","bundled_mono_loader_failed",
                "bundled_mono_missing_embedding_export","mono_domain_start_failed",
                "mono_corlib_load_failed","mono_corlib_path_mismatch","mono_game_image_load_failed",
                "mono_game_image_path_mismatch","mono_token_lookup_failed","mono_enum_get_values_threw",
                "mono_enum_array_shape_mismatch","mono_enum_words_mismatch","mono_enum_not_independent_clone",
            ))}
            label = result.stdout.decode("ascii","ignore").strip()
            require(result.returncode==0 and label==SUCCESS,
                    label.removeprefix(FAILURE+":") if label in checked and label!=SUCCESS
                    else "mono_child_unverified_or_crashed")
    except ProbeError as exc:
        print(f"{FAILURE}:{exc}")
        return 1
    except Exception:
        print(f"{FAILURE}:metadata_or_native_probe_failed")
        return 1
    if arg.child:
        print(SUCCESS)
    else:
        print(json.dumps({"status":SUCCESS,"verified_values":LEVEL_COUNT,"unsigned_order":True,
                          "exact_enum_array_type":True,"independent_clones":True}))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
