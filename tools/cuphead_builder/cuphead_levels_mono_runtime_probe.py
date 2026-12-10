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
from .cuphead_levels_private_data import exclusive_write, receipt_record, source_digests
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
ARRAY_METHODS = (
    (0x405, "get_Length", "200008"),
    (0x418, "GetValue", "20011c08"),
    (0x421, "SetValue", "2002011c08"),
)
CURSOR_METHODS = (
    (0x29, 0x416, "GetEnumerator", "2000125c"),
    (0x2b, 0x48a, "get_Current", "20001c"),
    (0x2b, 0x48b, "MoveNext", "200002"),
    (0x17, 0x16f, "get_Current", "20001c"),
    (0x17, 0x170, "MoveNext", "200002"),
)
P, S, U, I = c.c_void_p, c.c_char_p, c.c_uint32, c.c_int
SIGNATURES = {
    "mono_set_assemblies_path": (None, S),
    "mono_set_dirs": (None, S, S),
    "mono_jit_init_version": (P, S, S),
    "mono_jit_init": (P, S),
    "mono_jit_cleanup": (None, P),
    "mono_get_corlib": (P,),
    "mono_domain_assembly_open": (P, P, S),
    "mono_assembly_get_image": (P, P),
    "mono_image_get_filename": (S, P),
    "mono_get_method": (P, P, U, P),
    "mono_class_get_method_from_name": (P, P, S, I),
    "mono_method_get_token": (U, P),
    "mono_class_get": (P, P, U),
    "mono_class_from_name": (P, P, S, S),
    "mono_class_get_type_token": (U, P),
    "mono_class_get_type": (P, P),
    "mono_type_get_object": (P, P, P),
    "mono_runtime_invoke": (P, P, P, c.POINTER(P), c.POINTER(P)),
    "mono_string_new_utf16": (P, P, c.POINTER(c.c_uint16), I),
    "mono_gchandle_new": (U, P, I),
    "mono_gchandle_get_target": (P, U),
    "mono_gchandle_free": (None, U),
    "mono_object_get_class": (P, P),
    "mono_object_unbox": (P, P),
    "mono_object_isinst": (P, P, P),
    "mono_object_get_virtual_method": (P, P, P),
    "mono_class_is_assignable_from": (I, P, P),
    "mono_class_get_nesting_type": (P, P),
    "mono_class_get_element_class": (P, P),
    "mono_array_class_get": (P, P, U),
    "mono_array_length": (c.c_size_t, P),
    "mono_array_addr_with_size": (P, P, I, c.c_size_t),
}
MANDATORY = (
    "mono_get_corlib", "mono_domain_assembly_open", "mono_assembly_get_image",
    "mono_image_get_filename", "mono_class_get_type", "mono_type_get_object",
    "mono_runtime_invoke", "mono_gchandle_new", "mono_gchandle_get_target",
    "mono_object_get_class",
)
# Legacy builds often export only a subset. These labels are fixed code-owned
# alternatives, not DLL-derived strings or paths.
MISSING_LABELS = {"missing_"+name for name in SIGNATURES} | {
    "missing_exact_class_lookup", "missing_exact_method_lookup",
    "missing_exact_array_class_check", "missing_safe_array_access",
    "missing_profile_aware_jit",
}
SAFE_CHILD_LABELS = MISSING_LABELS | {
    "windows_required", "bundled_mono_missing_or_ambiguous", "bundled_mono_arch_unsupported",
    "bundled_mono_python_arch_mismatch", "bundled_mono_loader_failed",
    "mono_domain_start_failed", "mono_corlib_load_failed", "mono_corlib_path_mismatch",
    "mono_game_image_load_failed", "mono_game_image_path_mismatch", "mono_token_lookup_failed",
    "mono_enum_get_values_threw", "mono_enum_array_shape_mismatch", "mono_enum_words_mismatch",
    "mono_enum_not_independent_clone", "mono_enum_first_array_not_preserved",
    "mono_array_managed_access_failed", "metadata_or_native_probe_failed", "mono_source_images_changed",
    "mono_cursor_capability_missing", "mono_cursor_exact_type_mismatch", "mono_cursor_disposable",
    "mono_cursor_method_mismatch", "mono_cursor_current_exception_mismatch",
    "mono_cursor_bool_mismatch", "mono_cursor_bits_mismatch", "mono_cursor_ended_too_soon",
    "mono_cursor_not_stably_done",
}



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


def metadata(game, clr, *, cursor=False):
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
        require(type_name(at(linked,"TypeDef",0x29))=="System.Array",
                "source_array_wrong_identity")
        for rid, name, signature in ARRAY_METHODS:
            mem = exact_method(linked,0x29,rid,name,signature)
            require(not mem.Flags.mdStatic,"source_array_method_wrong_identity")
        if cursor:
            owners = {0x17:"System.Collections.IEnumerator",0x19:"System.IDisposable",0x22:"System.Boolean",
                      0x2b:"SimpleEnumerator",0x67b:"System.InvalidOperationException"}
            for rid,name in owners.items():
                require(type_name(at(linked,"TypeDef",rid))==name,"source_cursor_type_wrong_identity")
            require(any(x.NestedClass.row is at(linked,"TypeDef",0x2b)
                        and x.EnclosingClass.row is at(linked,"TypeDef",0x29)
                        for x in rows(linked,"NestedClass")),"source_cursor_nested_scope_wrong")
            for owner,rid,name,signature in CURSOR_METHODS:
                mem=exact_method(linked,owner,rid,name,signature)
                require(not mem.Flags.mdStatic,"source_cursor_method_wrong_identity")
        return read_i4_constants(tables,enum).unsigned_order_words
    finally:
        md.close()


def available(dll, *names):
    return all(callable(getattr(dll,name,None)) for name in names)


def bind(dll, framework):
    for name, (result, *args) in SIGNATURES.items():
        entry = getattr(dll, name, None)
        if entry is not None:
            entry.restype, entry.argtypes = result, args
    for name in MANDATORY:
        require(available(dll,name), "missing_"+name)
    require(available(dll,"mono_jit_init_version") or
            (framework=="v2.0.50727" and available(dll,"mono_jit_init")),
            "missing_profile_aware_jit")
    require(available(dll,"mono_class_get") or
            available(dll,"mono_class_from_name","mono_class_get_type_token"),
            "missing_exact_class_lookup")
    require(available(dll,"mono_get_method") or
            available(dll,"mono_class_get_method_from_name","mono_method_get_token"),
            "missing_exact_method_lookup")
    require(available(dll,"mono_class_get_element_class") or available(dll,"mono_array_class_get"),
            "missing_exact_array_class_check")
    require(available(dll,"mono_array_length","mono_array_addr_with_size") or
            available(dll,"mono_get_method","mono_object_unbox"),"missing_safe_array_access")


def exact_class(api, image, token, namespace, name):
    if available(api,"mono_class_get"):
        return api.mono_class_get(image,token)
    cls = api.mono_class_from_name(image,namespace,name)
    return cls if cls and api.mono_class_get_type_token(cls)==token else None


def enum_method(api, corlib):
    if available(api,"mono_get_method"):
        return api.mono_get_method(corlib,0x060003cb,None)
    cls = exact_class(api,corlib,0x02000028,b"System",b"Enum")
    method = api.mono_class_get_method_from_name(cls,b"GetValues",1) if cls else None
    return method if method and api.mono_method_get_token(method)==0x060003cb else None


def check_cursor(api, corlib, array, enum, words, pin):
    """Observe actual cursor behavior on a live exact original Levels[] clone."""
    require(available(api,"mono_object_unbox") and
            (available(api,"mono_object_isinst") or available(api,"mono_class_is_assignable_from")),
            "mono_cursor_capability_missing")
    # Using the exact image and MethodDef tokens avoids acting on method names
    # alone. Older players without mono_get_method can prove the same tokens.
    array_class=exact_class(api,corlib,0x02000029,b"System",b"Array")
    disposable=exact_class(api,corlib,0x02000019,b"System",b"IDisposable")
    boolean=exact_class(api,corlib,0x02000022,b"System",b"Boolean")
    invalid=exact_class(api,corlib,0x0200067b,b"System",b"InvalidOperationException")
    iface=exact_class(api,corlib,0x02000017,b"System.Collections",b"IEnumerator")
    require(all((array_class,disposable,boolean,invalid,iface)),"mono_cursor_exact_type_mismatch")

    def method(cls,rid,name):
        token=0x06000000|rid
        if available(api,"mono_get_method"):
            mem=api.mono_get_method(corlib,token,None)
        else:
            mem=api.mono_class_get_method_from_name(cls,name,0)
            if mem and api.mono_method_get_token(mem)!=token:
                mem=None
        require(mem,"mono_cursor_method_mismatch")
        return mem

    def invoke(mem,args):
        exc=P()
        obj=api.mono_runtime_invoke(mem,args,None,c.byref(exc))
        return obj,exc.value

    obj,exc=invoke(method(array_class,0x416,b"GetEnumerator"),array)
    require(obj and not exc,"mono_cursor_method_mismatch")
    cursor=pin(obj)
    live=lambda: api.mono_gchandle_get_target(cursor)
    cls=api.mono_object_get_class(live())
    if available(api,"mono_class_get"):
        require(cls and cls==api.mono_class_get(corlib,0x0200002b),"mono_cursor_exact_type_mismatch")
    else:
        require(cls and available(api,"mono_class_get_nesting_type") and
                api.mono_class_get_type_token(cls)==0x0200002b and
                api.mono_class_get_nesting_type(cls)==array_class,"mono_cursor_exact_type_mismatch")
    if available(api,"mono_object_isinst"):
        require(api.mono_object_isinst(live(),iface)==live(),"mono_cursor_exact_type_mismatch")
        require(not api.mono_object_isinst(live(),disposable),"mono_cursor_disposable")
    else:
        # This exact non-proxy corelib object's CLI isinst relation is the
        # runtime class assignability relation; no foreign type substitution.
        require(api.mono_class_is_assignable_from(iface,cls),"mono_cursor_exact_type_mismatch")
        require(not api.mono_class_is_assignable_from(disposable,cls),"mono_cursor_disposable")
    current=method(cls,0x48a,b"get_Current")
    move=method(cls,0x48b,b"MoveNext")
    if available(api,"mono_object_get_virtual_method"):
        require(api.mono_object_get_virtual_method(live(),method(iface,0x16f,b"get_Current"))==current
                and api.mono_object_get_virtual_method(live(),method(iface,0x170,b"MoveNext"))==move,
                "mono_cursor_method_mismatch")

    def assert_invalid_current():
        _,exc=invoke(current,live())
        require(exc and api.mono_object_get_class(exc)==invalid,
                "mono_cursor_current_exception_mismatch")

    def advance():
        obj,exc=invoke(move,live())
        require(obj and not exc and api.mono_object_get_class(obj)==boolean,"mono_cursor_bool_mismatch")
        addr=api.mono_object_unbox(obj)
        require(addr,"mono_cursor_bool_mismatch")
        bit=c.c_uint8.from_address(addr).value
        require(bit in (0,1),"mono_cursor_bool_mismatch")
        return bool(bit)

    assert_invalid_current()
    for word in words:
        require(advance(),"mono_cursor_ended_too_soon")
        boxed,exc=invoke(current,live())
        require(boxed and not exc and api.mono_object_get_class(boxed)==enum,"mono_cursor_exact_type_mismatch")
        addr=api.mono_object_unbox(boxed)
        require(addr and c.c_uint32.from_address(addr).value==word,"mono_cursor_bits_mismatch")
    for _ in range(3):
        require(not advance(),"mono_cursor_not_stably_done")
        assert_invalid_current()


def checked_calls(api, game_image, corlib, domain, words, *, cursor=False):
    get_values = enum_method(api,corlib)
    enum = exact_class(api,game_image,LEVELS,b"",b"Levels")
    require(get_values and enum, "mono_token_lookup_failed")
    to_reflect = api.mono_class_get_type(enum)
    require(to_reflect, "mono_enum_type_lookup_failed")
    reflection_type = api.mono_type_get_object(domain,to_reflect)
    require(reflection_type, "mono_enum_reflection_failed")
    expected_array_class = (None if available(api,"mono_class_get_element_class")
                            else api.mono_array_class_get(enum,1))
    storage_api = available(api,"mono_array_length","mono_array_addr_with_size")
    if not storage_api:
        array_methods = [api.mono_get_method(corlib,0x06000000|rid,None) for rid,_,_ in ARRAY_METHODS]
        require(all(array_methods),"mono_token_lookup_failed")
        length_method, value_method, set_method = array_methods

    def invoke(method,obj,args,*,failure="mono_array_managed_access_failed"):
        exception = c.c_void_p()
        raw = api.mono_runtime_invoke(method,obj,args,c.byref(exception))
        require(not exception.value,failure)
        return raw

    def bits(boxed):
        address = api.mono_object_unbox(boxed) if boxed else None
        require(address,"mono_array_managed_access_failed")
        return c.c_uint32.from_address(address).value

    def boxed_at(array,i):
        index = I(i)
        args = (P * 1)(c.addressof(index))
        boxed = invoke(value_method,array,args)
        require(boxed and api.mono_object_get_class(boxed)==enum,
                "mono_enum_array_shape_mismatch")
        return boxed

    handles = []
    def pin(obj):
        h = api.mono_gchandle_new(obj,1)
        require(h != 0, "mono_pin_failed")
        handles.append(h)
        return h

    try:
        reflection = pin(reflection_type)

        def call():
            args = (P * 1)(api.mono_gchandle_get_target(reflection))
            result = invoke(get_values,None,args,failure="mono_enum_get_values_threw")
            require(result,"mono_enum_get_values_threw")
            return pin(result)

        def read(handle):
            a = api.mono_gchandle_get_target(handle)
            cls = api.mono_object_get_class(a)
            require(cls and ((cls==expected_array_class) if expected_array_class else
                             (available(api,"mono_class_get_element_class") and
                              api.mono_class_get_element_class(cls)==enum)),
                    "mono_enum_array_shape_mismatch")
            n = api.mono_array_length(a) if storage_api else bits(invoke(length_method,a,None))
            require(n==LEVEL_COUNT,"mono_enum_array_shape_mismatch")
            if storage_api:
                addresses = tuple(api.mono_array_addr_with_size(a,4,i) for i in range(n))
                require(all(addresses), "mono_enum_array_storage_failed")
                values = tuple(c.c_uint32.from_address(x).value for x in addresses)
            else:
                addresses = None
                values = tuple(bits(boxed_at(a,i)) for i in range(n))
            return a, addresses, values

        h1 = call()
        a1, addr, v1 = read(h1)
        require(v1==words, "mono_enum_words_mismatch")
        if storage_api:
            replacement = words[0] ^ 0xffffffff
            # Write only to a pinned scalar in process-private memory.
            c.c_uint32.from_address(addr[0]).value = replacement
        else:
            # Signed corlib Array methods use the runtime's own boxed enum
            # representation. No presumed object layout or raw slot writes.
            other = next((i for i,x in enumerate(words) if x!=words[0]),None)
            require(other is not None,"mono_array_managed_access_failed")
            replacement = words[other]
            boxed = pin(boxed_at(a1,other))
            index = I(0)
            args = (P * 2)(api.mono_gchandle_get_target(boxed),c.addressof(index))
            invoke(set_method,a1,args)
        h2 = call()
        a2, _, v2 = read(h2)
        require(a1!=a2 and v2==words, "mono_enum_not_independent_clone")
        require(read(h1)[2] == (replacement, *words[1:]),
                "mono_enum_first_array_not_preserved")
        if cursor:
            check_cursor(api,corlib,a2,enum,words,pin)
    finally:
        if available(api,"mono_gchandle_free"):
            for h in reversed(handles):
                api.mono_gchandle_free(h)


def run_child(root, framework, *, cursor=False, scoped_observer=None):
    require(os.name=="nt", "windows_required")
    dll, game, clr = inputs(root)
    require(architecture(dll)==("x64" if c.sizeof(c.c_void_p)==8 else "x86"),
            "bundled_mono_python_arch_mismatch")
    words = metadata(game,clr,cursor=cursor)
    with os.add_dll_directory(str(dll.parent)):
        try:
            api = c.CDLL(str(dll),winmode=0x1100)  # DLL_LOAD_DIR | DEFAULT_DIRS
        except OSError:
            raise ProbeError("bundled_mono_loader_failed") from None
        bind(api,framework)
        managed = str(game.parent).encode("utf-8")
        if available(api,"mono_set_dirs"):
            api.mono_set_dirs(managed,managed)
        if available(api,"mono_set_assemblies_path"):
            api.mono_set_assemblies_path(managed)
        else:
            # Legacy assembly.c also accepts MONO_PATH at initialization.
            # The loaded corlib and game images are still verified below.
            os.environ["MONO_PATH"] = str(game.parent)
        if available(api,"mono_jit_init_version"):
            domain = api.mono_jit_init_version(b"CupheadLevelsProof",framework.encode("ascii"))
        else:
            domain = api.mono_jit_init(b"CupheadLevelsProof")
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
            checked_calls(api,image,corlib,domain,words,cursor=cursor)
            if scoped_observer is not None:
                return scoped_observer(api,corlib,domain)
        finally:
            if available(api,"mono_jit_cleanup"):
                api.mono_jit_cleanup(domain)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--framework",choices=("v2.0.50727","v4.0.30319"), default="v2.0.50727")
    parser.add_argument("--architecture", action="store_true")
    parser.add_argument("--receipt",type=Path,help="write a fresh private receipt after exact runtime checks")
    parser.add_argument("--cursor-receipt",type=Path,help="additionally verify the live cursor and write a separate private receipt")
    parser.add_argument("--child",action="store_true",help=argparse.SUPPRESS)
    arg = parser.parse_args(argv)
    try:
        if arg.architecture:
            # This prints only the architecture, for selecting the Windows host.
            print(architecture(inputs(arg.root)[0]))
            return 0
        if arg.child:
            if arg.receipt or arg.cursor_receipt:
                digests=source_digests(arg.root)
                _, game, clr=inputs(arg.root)
                words=metadata(game,clr,cursor=bool(arg.cursor_receipt))
            run_child(arg.root,arg.framework,cursor=bool(arg.cursor_receipt))
            if arg.receipt or arg.cursor_receipt:
                require(source_digests(arg.root)==digests,"mono_source_images_changed")
                record=receipt_record(digests,words,arg.framework)
                if arg.receipt:
                    exclusive_write(arg.receipt,(json.dumps(record,sort_keys=True)+"\n").encode("ascii"))
                if arg.cursor_receipt:
                    cursor_record={
                        "schema":"cuphead_levels_cursor_same_images_receipt_v1",
                        "source_sha256":record["source_sha256"],
                        "ordered_data_sha256":record["ordered_data_sha256"],
                        "count":record["count"],
                        "exact_current_box_type":True,
                        "exact_current_unboxed_bits":True,
                        "implements_idisposable":False,
                    }
                    exclusive_write(arg.cursor_receipt,(json.dumps(cursor_record,sort_keys=True)+"\n").encode("ascii"))
        else:
            # Run privately; do not emit native crash/assertion output or paths.
            env = {k:v for k,v in os.environ.items()
                   if not k.upper().startswith(("MONO_","CUPHEAD_INSTALLATION_URL","CUPHEAD_ASSETBUNDLE_URL"))}
            cmd=[sys.executable,"-m","tools.cuphead_builder.cuphead_levels_mono_runtime_probe",str(arg.root),
                 "--framework",arg.framework,"--child"]
            if arg.receipt:
                cmd.extend(("--receipt",str(arg.receipt)))
            if arg.cursor_receipt:
                cmd.extend(("--cursor-receipt",str(arg.cursor_receipt)))
            result = subprocess.run(cmd,env=env,capture_output=True,timeout=60,check=False)
            label = result.stdout.decode("ascii","ignore").strip()
            allowed = label.removeprefix(FAILURE+":")
            require(result.returncode==0 and label==SUCCESS,
                    allowed if label.startswith(FAILURE+":") and allowed in SAFE_CHILD_LABELS
                    else "mono_child_unverified_or_crashed")
    except ProbeError as exc:
        print(f"{FAILURE}:{exc}")
        return 1
    except Exception:
        print(f"{FAILURE}:metadata_or_native_probe_failed")
        return 1
    if arg.child:
        print(SUCCESS)
    elif arg.cursor_receipt:
        print(json.dumps({"status":"original_levels_mono_cursor_verified","verified_current_values":LEVEL_COUNT,
                          "exact_current_box_type":True,"stable_done":True,"implements_idisposable":False}))
    else:
        print(json.dumps({"status":SUCCESS,"verified_values":LEVEL_COUNT,"unsigned_order":True,
                          "exact_enum_array_type":True,"independent_clones":True}))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
