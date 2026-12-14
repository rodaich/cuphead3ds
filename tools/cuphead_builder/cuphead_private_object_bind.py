"""Resolve an explicit set of private ARM ELF object imports.

This is a generic linker validation step. It does not generate game code,
assets, or substitute providers; it only accepts already-produced objects.
"""
import argparse
import os
from pathlib import Path
import re
import shlex
import struct
import subprocess
import tempfile

from . import cuphead_arm11_runtime_link as core


def arm_object(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError("private_input_missing_or_symlink")
    with path.open("rb") as f:
        h=f.read(52)
    if (len(h)!=52 or h[:7]!=b"\x7fELF\x01\x01\x01" or
        struct.unpack_from("<HHI",h,16)!=(1,40,1) or
        struct.unpack_from("<I",h,36)[0]>>24!=5):
        raise ValueError("private_input_not_arm_relocatable")


def definitions(nm,path):
    r=subprocess.run([*nm,"-g","--defined-only",str(path)],check=True,
                     capture_output=True,text=True)
    strong,weak=set(),set()
    for row in r.stdout.splitlines():
        m=re.fullmatch(r"\s*[0-9a-fA-F]+\s+([A-Za-z?])\s+([A-Za-z_.$][\w.$@]*)\s*",row)
        if not m:
            raise ValueError("private_undefined_symbol_listing_format")
        kind,name=m.groups()
        if kind in "WVwv":
            weak.add(name)
        elif kind in "TRDBSACG":
            strong.add(name)
        else:
            raise ValueError("private_unsupported_symbol_binding")
    return strong,weak


def bind(cc,nm,base,inputs,*,required=(),strict=False,output=None,
         allowed=core.PRIVATE_INPUTS,system=core.SYSTEM_INPUTS):
    required=set(required)
    allowed=set(allowed)
    if not required<=allowed or not inputs:
        raise ValueError("private_invalid_required_set")
    if output is not None and (output.exists() or output.is_symlink()):
        raise FileExistsError(output)
    arm_object(base)
    before=core.undefined_symbols(nm,base)
    if not before<=allowed|system:
        raise ValueError("private_core_has_unexpected_imports")
    missing=before&allowed
    seen,weak=definitions(nm,base)
    supplied=set()
    for path in inputs:
        arm_object(path)
        strong,local_weak=definitions(nm,path)
        if (strong|local_weak)&(seen|weak):
            raise ValueError("private_duplicate_definition")
        if local_weak&allowed or strong&allowed-missing:
            raise ValueError("private_invalid_provider_definition")
        matched=strong&missing
        if not matched:
            raise ValueError("private_input_resolves_no_expected_import")
        supplied|=matched
        seen|=strong
        weak|=local_weak
    if not required<=supplied or (strict and supplied!=missing):
        raise ValueError("private_required_imports_missing")
    with tempfile.TemporaryDirectory(prefix="arm-private-bind-") as d:
        out=Path(d)/"bound.o"
        subprocess.run([*cc,*core.FLAGS,"-nostdlib","-r",str(base),
                        *map(str,inputs),"-lgcc","-o",str(out)],
                       check=True,capture_output=True)
        arm_object(out)
        after=core.undefined_symbols(nm,out)
        if not after<=allowed|system or after&allowed!=missing-supplied:
            raise ValueError("private_link_unexpected_imports")
        linked,_=definitions(nm,out)
        if not supplied<=linked:
            raise ValueError("private_link_missing_definitions")
        if output is not None:
            with os.fdopen(os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as dest:
                with out.open("rb") as src:
                    while chunk:=src.read(1024*1024):
                        dest.write(chunk)
    return supplied,after&allowed,after&system


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--core",type=Path,required=True)
    parser.add_argument("--object",type=Path,action="append",required=True)
    parser.add_argument("--require",action="append",default=[])
    parser.add_argument("--strict",action="store_true")
    parser.add_argument("--output",type=Path)
    parser.add_argument("--cc",default=os.environ.get("ARM11_CC","arm-none-eabi-gcc"))
    parser.add_argument("--nm",default=os.environ.get("ARM11_NM","arm-none-eabi-nm"))
    a=parser.parse_args(argv)
    try:
        resolved,pending,system=bind(shlex.split(a.cc),shlex.split(a.nm),a.core,a.object,
                                     required=a.require,strict=a.strict,output=a.output)
    except (ValueError,OSError,subprocess.CalledProcessError) as e:
        # Don't print private paths, compiler diagnostics or generated contents.
        print("Private object bind failed:",str(e) if isinstance(e,ValueError) else type(e).__name__)
        return 1
    print(f"Private object bind: resolved={len(resolved)} pending={len(pending)} system={len(system)}")
    print("Remaining private imports:",", ".join(sorted(pending)) or "none")
    print("Relocatable link only; no executable or emulator boot verified.")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
