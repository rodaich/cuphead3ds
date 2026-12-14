"""Build the shared ARM11 CPU runtime as one relocatable input, not a game.

No original data is read. Link the output with private generated units and
the 3DS adapters/entry point; the portable object alone cannot boot.
"""
import argparse
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

NATIVE = Path(__file__).resolve().parent / "native"
PLATFORM_ONLY = {"cuphead_pica_sprite_draw.c", "cuphead_pica_tex_citro3d.c",
                 "cuphead_pica_page_archive.c", "cuphead_start_fx_payload_stdio.c", "cuphead_ndsp_pcm16_3ds.c",
                 "cuphead_stage_pcm_file_3ds.c","cuphead_hid_3ds.c",
                 "cuphead_opening_vertex_gpu.c", "cuphead_opening_submit_gpu.c",  # Citro3D SDK adapters, not portable CPU code
                 # SDK stdio adapter and the session that binds it to generated CIL.
                 "cuphead_settings_pref_store.c", "cuphead_boot_settings_session.c"}
PRIVATE_LEVELS_INPUTS = {"cup_levels_verified_source"}
# Resolved by the authenticated original-methods unit at final startup link,
# not by the optional levels-data specialization below.
PRIVATE_METHOD_INPUTS = {"cup_aot_06000a17"}
# These four declared tables are generated separately from the installation.
# The relocatable CPU core may report them as unresolved, not invent values.
PRIVATE_OPENING_INPUTS = {
    "cup_original_opening_material_keys",
    "cup_original_opening_material_passes",
    "cup_original_opening_named",
    "cup_original_opening_vertex_specs",
}
PRIVATE_INPUTS = PRIVATE_LEVELS_INPUTS | PRIVATE_METHOD_INPUTS | PRIVATE_OPENING_INPUTS
LIBC_INPUTS = {
    "memcpy", "memmove", "memset", "memcmp",
    "__aeabi_memcpy", "__aeabi_memcpy4", "__aeabi_memcpy8",
    "__aeabi_memmove", "__aeabi_memmove4", "__aeabi_memmove8",
    "__aeabi_memset", "__aeabi_memset4", "__aeabi_memset8",
    "__aeabi_memclr", "__aeabi_memclr4", "__aeabi_memclr8",
}
# The portable sampler uses standard floating-point math. Resolve these only
# at the final SDK link with libm; never allow arbitrary missing symbols.
LIBM_INPUTS = {"floorf", "fabsf"}
SYSTEM_INPUTS = LIBC_INPUTS | LIBM_INPUTS
FLAGS = ("-marm", "-march=armv6k", "-mtune=mpcore", "-mfpu=vfp", "-mfloat-abi=hard")


def sources(directory):
    return tuple(p for p in sorted(directory.glob("*.c"))
                 if p.name not in PLATFORM_ONLY and not p.stem.endswith(("_probe", "_test")))


def undefined_symbols(tool, object_file):
    r = subprocess.run([*tool, "-u", str(object_file)], check=True,
                       capture_output=True, text=True)
    result = set()
    for line in r.stdout.splitlines():
        match = re.fullmatch(r"\s*[Uw]\s+([A-Za-z_]\w*)\s*", line)
        if not match:
            raise ValueError("unexpected_arm11_symbol_listing")
        result.add(match[1])
    return result


def build(cc, nm, output=None, directory=NATIVE, *, specialize=None):
    units = sources(directory)
    if not units:
        raise ValueError("no_arm11_runtime_units")
    with tempfile.TemporaryDirectory(prefix="cuphead-arm11-runtime-") as tmp:
        tmp = Path(tmp)
        if specialize is not None:
            from .cuphead_levels_private_data import generate
            original,receipt=specialize
            levels_unit=tmp/"private_levels.c"
            generate(original,receipt,levels_unit)
            units=(*units,levels_unit)
        objects = []
        for unit in units:
            object_file = tmp / (unit.stem + ".o")
            subprocess.run([*cc, *FLAGS, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                            "-ffreestanding", "-ffunction-sections", "-fdata-sections",
                            "-fno-unwind-tables", "-fno-asynchronous-unwind-tables",
                            "-I", str(NATIVE), "-c", str(unit), "-o", str(object_file)], check=True)
            objects.append(str(object_file))
        linked = tmp / "runtime.o"
        # ARMv6 division and other compiler-generated helpers come from libgcc.
        # Resolve them now rather than loosening the undefined-symbol contract.
        subprocess.run([*cc, *FLAGS, "-nostdlib", "-r", *objects, "-lgcc", "-o", str(linked)], check=True)
        undefined = undefined_symbols(nm, linked)
        if not undefined <= PRIVATE_INPUTS | SYSTEM_INPUTS:
            raise ValueError("unresolved_arm11_core_symbols: " + ", ".join(sorted(undefined - PRIVATE_INPUTS - SYSTEM_INPUTS)))
        if specialize is not None and undefined & PRIVATE_LEVELS_INPUTS:
            raise ValueError("private_arm11_input_not_linked")
        if output is not None:
            # A specialized object includes original data, even though
            # the complete game still cannot boot with this object alone.
            with os.fdopen(os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as dest:
                dest.write(linked.read_bytes())
    return len(units), len(undefined & PRIVATE_INPUTS), len(undefined & SYSTEM_INPUTS)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cc", default=os.environ.get("ARM11_CC", "arm-none-eabi-gcc"))
    p.add_argument("--nm", default=os.environ.get("ARM11_NM", "arm-none-eabi-nm"))
    p.add_argument("--output", type=Path, help="Fresh destination for the core ELF object")
    p.add_argument("--installation",type=Path,help="Exact original Cuphead installation")
    p.add_argument("--private-levels-receipt",type=Path,help="Private matching original Mono runtime receipt")
    args = p.parse_args(argv)
    if (args.installation is None)!=(args.private_levels_receipt is None):
        p.error("--installation and --private-levels-receipt must be provided together")
    specialize=None if args.installation is None else (args.installation,args.private_levels_receipt)
    units, private, platform = build(shlex.split(args.cc), shlex.split(args.nm), args.output,
                                     specialize=specialize)
    print(f"ARM11 runtime: {units} C units linked, {private} private and {platform} libc/libm link inputs; not bootable")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
