#!/usr/bin/env python3
"""Compile and execute selected original Cuphead constructors directly from its DLL.

This is an ARM11 instruction test of the original CIL, not a game launch.
Nothing extracted from the game is published or kept after the run.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import shlex
import shutil
import struct
import subprocess
import tempfile

try:
    from .cuphead_arm11_aot import (check_prefixes, compile_object, emit_c, local_class_token, read_methods)
    from .cuphead_deep_scan import scan_managed_assemblies
except ImportError:
    from cuphead_arm11_aot import (check_prefixes, compile_object, emit_c, local_class_token, read_methods)
    from cuphead_deep_scan import scan_managed_assemblies

ASSEMBLY = "Assembly-CSharp.dll"
CHECKS = {
    "jumpManager": ("JumpManager", "timeSinceDownJump", 1000.0),
    "dashManager": ("DashManager", "timeSinceGroundDash", 0.1),
    "hitManager": ("HitManager", None, 0.0),
}


def plan(index, methods):
    classes = {x["metadata_token"]: x for x in index["classes"] if x["assembly"] == ASSEMBLY}
    parents = [x for x in classes.values() if x["full_name"] == "LevelPlayerMotor"]
    if len(parents) != 1:
        raise ValueError("original assembly must contain a unique LevelPlayerMotor")
    fields = {x["name"]: x for x in parents[0]["field_metadata"]}
    bindings, types, sizes, cases = {}, {}, {}, []
    for name, (expected_class, test_field, expected_value) in CHECKS.items():
        blob = bytes.fromhex(fields[name]["signature_hex"])
        if blob[:2] != b"\x06\x12":
            raise ValueError(f"{name} does not have a local class signature")
        type_id = local_class_token(blob)
        info = classes[type_id]
        if info["full_name"] != expected_class or info["base_type"] != "System.Object":
            raise ValueError(f"unexpected original {name} TypeDef or base")
        constructors = [tok for tok, m in methods.items()
                        if m.get("declaring_type_token") == type_id and m["name"] == ".ctor"
                        and m["signature_hex"] == "200001"]
        if len(constructors) != 1:
            raise ValueError(f"{expected_class} must have a unique parameterless constructor")
        types[type_id], sizes[type_id] = expected_class, 8
        if test_field is not None:
            field = next((f for f in info["field_metadata"] if f["name"] == test_field), {})
            if field.get("signature_hex") != "060c":
                raise ValueError(f"expected an original binary32 {expected_class}.{test_field}")
            bindings[field["metadata_token"]] = {
                "owner": expected_class, "owner_token": type_id, "symbol": expected_class + "::" + test_field,
                "signature_hex": field["signature_hex"], "offset": 4, "object_size": 8,
            }
        cases.append((constructors[0], int(type_id, 16), expected_class, expected_value))
    return bindings, types, sizes, cases


def plan_component(index, methods):
    names = {"AbstractPlayerComponent", "AbstractLevelPlayerComponent", "LevelPlayerMotor",
             "AbstractPlayerController", "LevelPlayerController"}
    rows = [x for x in index["classes"] if x.get("assembly") == ASSEMBLY and x["full_name"] in names]
    classes = {x["full_name"]: x for x in rows}
    if len(rows) != len(names) or classes.keys() != names:
        raise ValueError("original controller hierarchy is missing or ambiguous")
    tokens = {k: row["metadata_token"] for k, row in classes.items()}
    types = {v: k for k, v in tokens.items()}
    prefixes = {tokens[k]: tokens[row["base_type"]] for k, row in classes.items() if row["base_type"] in tokens}
    check_prefixes(prefixes, index, ASSEMBLY, types)
    fields = {}
    for slot, name, field in ((0, "AbstractPlayerComponent", "_basePlayer"),
                              (4, "AbstractLevelPlayerComponent", "<player>k__BackingField")):
        matches = [x for x in classes[name]["field_metadata"] if x["name"] == field]
        if len(matches) != 1:
            raise ValueError("original player backing field is missing or ambiguous")
        f = matches[0]
        fields[f["metadata_token"]] = {"owner": name, "owner_token": tokens[name], "symbol": name + "::" + field,
                                       "signature_hex": f["signature_hex"], "offset": slot, "object_size": 8}
    roots = [t for t, m in methods.items() if m.get("declaring_type_token") == tokens["AbstractLevelPlayerComponent"]
             and m["name"] == "OnAwake" and m["signature_hex"] == "200001"]
    if len(roots) != 1:
        raise ValueError("original base OnAwake is missing or ambiguous")
    return fields, types, prefixes, roots[0], tokens


def execute_arm(path, compiler, obj, cases, component=None):
    from elftools.elf.elffile import ELFFile
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
    from unicorn.arm_const import (
        UC_ARM_REG_FPEXC, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
        UC_ARM_REG_R1, UC_ARM_REG_SP, UC_CPU_ARM_11MPCORE,
    )
    elf, script = path / "smoke.elf", path / "smoke.ld"
    script.write_text("ENTRY(cup_rt_bind_arena)\nSECTIONS { . = 0x10000; .text : { KEEP(*(.text*)) } }\n",
                      encoding="utf-8")
    arena_source = pathlib.Path(__file__).with_name("native") / "cuphead_object_arena.c"
    subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp", "-nostdlib",
                    "-ffreestanding", "-O2", "-fno-sanitize=all", "-T", str(script), str(obj),
                    str(arena_source), str(arena_source.with_name("cuphead_unity_objects.c")), "-o", str(elf)], check=True)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    cpu.ctl_set_cpu_model(UC_CPU_ARM_11MPCORE)
    cpu.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
    with elf.open("rb") as stream:
        image = ELFFile(stream)
        if image.header.e_machine != "EM_ARM" or not image.little_endian:
            raise ValueError("expected a little-endian ARM executable")
        segments = list(image.iter_segments(type="PT_LOAD"))
        low = min(s["p_vaddr"] for s in segments) & ~4095
        high = (max(s["p_vaddr"] + s["p_memsz"] for s in segments) + 4095) & ~4095
        cpu.mem_map(low, high - low)
        for seg in segments:
            if seg.data():
                cpu.mem_write(seg["p_vaddr"], seg.data())
        symbols = {s.name: s["st_value"] for s in image.get_section_by_name(".symtab").iter_symbols()}
    arena, stop = 0x400000, 0x401000
    cpu.mem_map(arena, 0x2000)

    def invoke(symbol, a0=0, a1=0):
        for reg, value in ((UC_ARM_REG_R0, a0), (UC_ARM_REG_R1, a1),
                           (UC_ARM_REG_SP, 0x402000), (UC_ARM_REG_LR, stop)):
            cpu.reg_write(reg, value)
        cpu.emu_start(symbols[symbol], stop, count=4000)
        if cpu.reg_read(UC_ARM_REG_PC) != stop:
            raise ValueError(f"{symbol} did not return under the instruction budget")
        return cpu.reg_read(UC_ARM_REG_R0)

    if invoke("cup_rt_bind_arena", arena, 96) != 1:
        raise ValueError("could not bind the native arena")
    for i, (tok, type_token, name, expected) in enumerate(cases):
        result = invoke(f"cup_new_{tok:08x}")
        if result != arena + i * 16 + 8 or bytes(cpu.mem_read(result - 8, 16)) != struct.pack(
                "<IIIf", type_token, 8, 0, expected):
            raise ValueError(f"original {name} constructor did not initialize the expected result")
        print(f"PASS: original {name}::.ctor on ARM11")

    if component is not None:
        root, tokens = component
        if invoke("cup_rt_bind_arena", arena, 512) != 1:
            raise ValueError("could not reset the component fixture arena")
        # The registry anchor represents the host GameObject; these arena objects
        # provide identity/layout only, not a playable scene or Unity scheduler.
        anchor = invoke("cup_rt_new", int(tokens["AbstractPlayerComponent"], 16), 8)
        motor = invoke("cup_rt_new", int(tokens["LevelPlayerMotor"], 16), 8)
        controller = invoke("cup_rt_new", int(tokens["LevelPlayerController"], 16), 8)
        replacement = invoke("cup_rt_new", int(tokens["LevelPlayerController"], 16), 8)
        if not all((anchor, motor, controller, replacement)):
            raise ValueError("component fixture allocation failed")
        if not (invoke("cup_u_register", anchor, anchor) and invoke("cup_u_register", motor, anchor)):
            raise ValueError("could not register the initial component fixture")
        name = f"cup_aot_{root:08x}"
        invoke(name, motor)
        if bytes(cpu.mem_read(motor, 8)) != bytes(8):
            raise ValueError("absent controller must remain null")
        if not invoke("cup_u_register", controller, anchor):
            raise ValueError("could not attach the original controller type")
        invoke(name, motor)
        if bytes(cpu.mem_read(motor, 8)) != struct.pack("<II", controller, controller):
            raise ValueError("original OnAwake did not cache or cast the controller")
        if not (invoke("cup_u_finalize_destroy", controller) and invoke("cup_u_register", replacement, anchor)):
            raise ValueError("could not replace the destroyed fixture controller")
        invoke(name, motor)
        if bytes(cpu.mem_read(motor, 8)) != struct.pack("<II", replacement, replacement):
            raise ValueError("original OnAwake did not refresh a destroyed controller")
        print("PASS: original AbstractLevelPlayerComponent::OnAwake on ARM11")


def run(dll, compiler, with_component=False):
    with tempfile.TemporaryDirectory(prefix="cuphead-private-") as tmp:
        work = pathlib.Path(tmp)
        managed = work / "Managed"
        managed.mkdir()
        shutil.copy2(dll, managed / ASSEMBLY)
        index = scan_managed_assemblies(managed, work)
        methods = read_methods(work / index["il_dump"], ASSEMBLY)
        fields, types, sizes, cases = plan(index, methods)
        roots, prefixes, component = [], {}, None
        if with_component:
            other, extra_types, prefixes, root, tokens = plan_component(index, methods)
            fields.update(other)
            types.update(extra_types)
            roots = [root]
            component = (root, tokens)
        code = emit_c(methods, roots, fields, ref_types=types, factories=[c[0] for c in cases], object_sizes=sizes,
                      base_prefixes=prefixes, arena_ref_writes=with_component, unity_registry=with_component)
        obj = work / "original.o"
        compile_object(code, obj, compiler)
        execute_arm(work, compiler, obj, cases, component)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installation", type=pathlib.Path, help="Cuphead install directory or its Assembly-CSharp.dll")
    parser.add_argument("--cc", default="arm-none-eabi-gcc")
    parser.add_argument("--player-component", action="store_true",
                        help="also execute original base OnAwake with a registered controller fixture")
    args = parser.parse_args(argv)
    dll = (args.installation / "Cuphead_Data/Managed" / ASSEMBLY
           if args.installation.is_dir() else args.installation)
    if not dll.is_file() or dll.name != ASSEMBLY:
        parser.error("expected the original Cuphead_Data/Managed/Assembly-CSharp.dll")
    try:
        run(dll, shlex.split(args.cc), args.player_component)
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Original constructor check: {exc}\n")


if __name__ == "__main__":
    main()
