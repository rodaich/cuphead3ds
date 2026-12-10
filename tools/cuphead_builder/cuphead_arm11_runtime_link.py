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
SDK_ONLY = {"cuphead_pica_sprite_draw.c", "cuphead_pica_tex_citro3d.c"}
PRIVATE_INPUTS = {"cup_levels_verified_source"}
LIBC_INPUTS = {
    "memcpy", "memmove", "memset", "memcmp",
    "__aeabi_memcpy", "__aeabi_memcpy4", "__aeabi_memcpy8",
    "__aeabi_memmove", "__aeabi_memmove4", "__aeabi_memmove8",
    "__aeabi_memset", "__aeabi_memset4", "__aeabi_memset8",
    "__aeabi_memclr", "__aeabi_memclr4", "__aeabi_memclr8",
}
FLAGS = ("-marm", "-march=armv6k", "-mtune=mpcore", "-mfpu=vfp", "-mfloat-abi=hard")


def sources(directory):
    return tuple(p for p in sorted(directory.glob("*.c"))
                 if p.name not in SDK_ONLY and not p.stem.endswith(("_probe", "_test")))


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


def build(cc, nm, output=None, directory=NATIVE):
    units = sources(directory)
    if not units:
        raise ValueError("no_arm11_runtime_units")
    with tempfile.TemporaryDirectory(prefix="cuphead-arm11-runtime-") as tmp:
        tmp = Path(tmp)
        objects = []
        for unit in units:
            object_file = tmp / (unit.stem + ".o")
            subprocess.run([*cc, *FLAGS, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                            "-ffreestanding", "-ffunction-sections", "-fdata-sections",
                            "-c", str(unit), "-o", str(object_file)], check=True)
            objects.append(str(object_file))
        linked = tmp / "runtime.o"
        subprocess.run([*cc, *FLAGS, "-nostdlib", "-r", *objects, "-o", str(linked)], check=True)
        undefined = undefined_symbols(nm, linked)
        if not undefined <= PRIVATE_INPUTS | LIBC_INPUTS:
            raise ValueError("unresolved_arm11_core_symbols: " + ", ".join(sorted(undefined - PRIVATE_INPUTS - LIBC_INPUTS)))
        if output is not None:
            with Path(output).open("xb") as dest:
                dest.write(linked.read_bytes())
    return len(units), len(undefined & PRIVATE_INPUTS), len(undefined & LIBC_INPUTS)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cc", default=os.environ.get("ARM11_CC", "arm-none-eabi-gcc"))
    p.add_argument("--nm", default=os.environ.get("ARM11_NM", "arm-none-eabi-nm"))
    p.add_argument("--output", type=Path, help="Fresh destination for the core ELF object")
    args = p.parse_args(argv)
    units, private, platform = build(shlex.split(args.cc), shlex.split(args.nm), args.output)
    print(f"ARM11 runtime: {units} C units linked, {private} private and {platform} libc link inputs; not bootable")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
