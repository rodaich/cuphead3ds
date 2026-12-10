"""Execute the original input buffer and ceiling response in ARM11 test memory."""
import argparse
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

try:
    from .cuphead_arm11_aot import class_token_at, compile_object, emit_c, enums_from_type_index, read_methods
    from .cuphead_collision_layout import Metadata, blob, one, original_instruction, require, rows, table_name, type_name
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
except ImportError:
    from cuphead_arm11_aot import class_token_at, compile_object, emit_c, enums_from_type_index, read_methods
    from cuphead_collision_layout import Metadata, blob, one, original_instruction, require, rows, table_name, type_name
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader

GAME = "Assembly-CSharp.dll"


def link_mathf_clamp(md, setter, getter):
    operand = one((i["operand"] for i in setter["instructions"] if i["opcode"] == "call"), "vertical Clamp call")
    require(operand.get("symbol") == "UnityEngine.Mathf::Clamp"
            and operand.get("signature_hex") == "00030c0c0c0c"
            and operand.get("scope_assembly") == "UnityEngine.CoreModule", "vertical Clamp scope changed")
    table = md.game.net.mdtables
    rid = operand.get("rid")
    members = rows(table, "MemberRef")
    require(operand["table"] == "MemberRef" and type(rid) is int and 1 <= rid <= len(members),
            "invalid original Clamp MemberRef")
    reference = members[rid - 1]
    require(table_name(reference.Class) == "TypeRef" and str(reference.Name) == "Clamp"
            and blob(reference.Signature).hex() == "00030c0c0c0c", "invalid original Clamp signature")
    _, definition, module = md.resolve_ref(table, reference.Class.row)
    require(module == "UnityEngine.CoreModule" and type_name(definition) == "UnityEngine.Mathf",
            "wrong original Clamp definition")
    engine = md.load(md.directory / (module + ".dll"))
    method = one((e.row for e in definition.MethodList if str(e.row.Name) == "Clamp"
                  and blob(e.row.Signature).hex() == "00030c0c0c0c"), "float Mathf.Clamp")
    body = CilMethodBody(_DnfileMethodBodyReader(engine, method))
    require(not body.exception_handlers and method.Flags.mdStatic, "unexpected Clamp method body")
    types = engine.net.mdtables
    local_tables = rows(types, "StandAloneSig")
    sig = body.local_var_sig_tok
    require(sig is not None and sig.table == 0x11 and 1 <= sig.rid <= len(local_tables),
            "missing Clamp local variables")
    dest = 0x06e20001
    require(len(rows(table, "MethodDef")) < 0xe20001, "Clamp relocation overlaps a real game method")
    for record in (setter, getter):
        call = one((i for i in record["instructions"] if i["opcode"] == "call"), "vertical Clamp use")
        require(call["operand"] == operand, "original vertical accessors disagree on the Clamp method")
        call["operand"] = {"kind": "metadata_token", "table": "MethodDef", "rid": dest & 0xffffff,
                           "symbol": "UnityEngine.Mathf::Clamp"}
    return dest, {"type": "UnityEngine.Mathf", "name": "Clamp", "body_status": "decoded",
                  "signature_hex": "00030c0c0c0c", "is_static": True, "exception_handlers": [],
                  "local_signature_hex": blob(local_tables[sig.rid - 1].Signature).hex(),
                  "init_locals": bool(body.flags.InitLocals),
                  "instructions": [original_instruction(engine, i) for i in body.instructions]}


def plan(md, index, methods):
    classes = {row["metadata_token"]: row for row in index["classes"] if row["assembly"] == GAME}
    motor = one((x for x in classes.values() if x["full_name"] == "LevelPlayerMotor"), "motor")
    layout, refs, roots = {}, {}, {}

    def field(owner, name, offset, size):
        row = one((f for f in owner["field_metadata"] if f["name"] == name and not f["static"]), name)
        key = owner["metadata_token"]
        refs[key] = owner["full_name"]
        layout[row["metadata_token"]] = {"owner": owner["full_name"], "owner_token": key,
            "symbol": owner["full_name"] + "::" + name, "signature_hex": row["signature_hex"],
            "offset": offset, "object_size": size}
        return bytes.fromhex(row["signature_hex"])

    def child(owner, name, offset, size):
        sig = field(owner, name, offset, size)
        require(sig[:2] == b"\x06\x12", "motion fixture field is not a reference")
        token, end = class_token_at(sig, 2)
        require(end == len(sig) and token in classes, "motion fixture reference is unbound")
        return classes[token]

    def root(owner, name):
        ident, record = one(((t,m) for t,m in methods.items()
                             if m.get("declaring_type_token") == owner["metadata_token"] and m.get("name") == name), name)
        roots[name] = ident
        return record

    arg = field(motor, "bufferedInput", 0, 24)
    require(arg[:2] == b"\x06\x11", "original buffered input must be an enum")
    require(field(motor, "timeSinceInputBuffered", 4, 24) == b"\x06\x0c", "original buffer timer is not float")
    jump = child(motor, "jumpManager", 8, 24)
    velocity = child(motor, "velocityManager", 12, 24)
    directions = child(motor, "directionManager", 16, 24)
    require(field(jump, "ableToLand", 0, 4) == b"\x06\x02", "original jump gate is not Boolean")
    require(field(velocity, "_y", 0, 4) == b"\x06\x0c", "original y velocity is not float")
    left, right = child(directions, "left", 0, 8), child(directions, "right", 4, 8)
    require(left is right and field(left, "able", 0, 4) == b"\x06\x02", "original hit flag is not Boolean")
    buffer = root(motor, "BufferInput")
    root(motor, "ClearBufferedInput")
    has = root(motor, "HasBufferedInput")
    root(motor, "OnHitCeiling")
    setter = root(velocity, "set_y")
    getter = root(velocity, "get_y")
    arg_type = buffer["signature_hex"][8:]
    require(buffer["signature_hex"] == "20010111" + arg_type
            and has["signature_hex"] == "20010211" + arg_type and arg.hex() == "0611" + arg_type,
            "buffer signatures disagree")
    clamp_token, clamp = link_mathf_clamp(md, setter, getter)
    src = emit_c(methods | {clamp_token: clamp}, list(roots.values()), fields=layout,
                 ref_types=refs, enum32=enums_from_type_index(index, GAME), arena_ref_writes=True)
    return src, roots, tuple(int(c["metadata_token"], 16) for c in (motor, jump, velocity, directions, left))


def run_arm11(src, root_methods, tags, cc):
    from elftools.elf.elffile import ELFFile
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
    from unicorn.arm_const import (UC_ARM_REG_FPEXC, UC_ARM_REG_LR, UC_ARM_REG_PC,
                                   UC_ARM_REG_R0, UC_ARM_REG_SP, UC_CPU_ARM_11MPCORE)
    native = Path(__file__).with_name("native")
    with tempfile.TemporaryDirectory(prefix="cuphead-motion-arm11-") as tmp:
        folder = Path(tmp)
        obj, elf, ld = (folder / name for name in ("motion.o", "motion.elf", "motion.ld"))
        compile_object(src, obj, cc)
        ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { KEEP(*(.text*)) } }\n", encoding="ascii")
        macros = [f"-D{name.upper()}=cup_aot_{token:08x}" for name,token in root_methods.items()]
        macros += [f"-D{name}_TAG={token:#x}u" for name,token in
                   zip(("MOTOR","JUMP","VELOCITY","DIRECTIONS","HIT"), tags)]
        subprocess.run([*cc, "-march=armv6k", "-marm", "-mfpu=vfp", "-mfloat-abi=hard",
                        "-ffreestanding", "-fno-sanitize=all", "-nostdlib", "-O2", *macros,
                        "-T", str(ld), str(obj), str(native / "cuphead_object_arena.c"),
                        str(native / "cuphead_motion_smoke_test.c"), "-o", str(elf)], check=True)
        cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM); cpu.ctl_set_cpu_model(UC_CPU_ARM_11MPCORE)
        cpu.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
        with elf.open("rb") as stream:
            image = ELFFile(stream)
            require(image.header.e_machine == "EM_ARM" and image.little_endian, "expected ARM ELF")
            segments = list(image.iter_segments(type="PT_LOAD"))
            lo = min(s["p_vaddr"] for s in segments) & ~4095
            hi = (max(s["p_vaddr"] + s["p_memsz"] for s in segments) + 4095) & ~4095
            cpu.mem_map(lo, hi - lo)
            for s in segments:
                if s.data():
                    cpu.mem_write(s["p_vaddr"], s.data())
            main = one((s["st_value"] for s in image.get_section_by_name(".symtab").iter_symbols()
                        if s.name == "main"), "motion fixture ELF entry")
        stop = 0x400000
        cpu.mem_map(stop, 0x4000)
        cpu.reg_write(UC_ARM_REG_LR, stop); cpu.reg_write(UC_ARM_REG_SP, stop+0x4000)
        cpu.emu_start(main, stop, count=100000)
        require(cpu.reg_read(UC_ARM_REG_PC) == stop and cpu.reg_read(UC_ARM_REG_R0) == 0,
                f"ARM11 motion-state assertion failed at line {cpu.reg_read(UC_ARM_REG_R0)}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original_dll", type=Path)
    parser.add_argument("types", type=Path)
    parser.add_argument("methods", type=Path)
    parser.add_argument("--cc", default=os.environ.get("ARM11_CC", "arm-none-eabi-gcc"))
    args = parser.parse_args(argv)
    md = Metadata(args.original_dll)
    try:
        src, roots, tags = plan(md, json.loads(args.types.read_text(encoding="utf-8")), read_methods(args.methods, GAME))
        run_arm11(src, roots, tags, shlex.split(args.cc))
    finally:
        md.close()
    print("PASS: original buffered input timing and ceiling collision response on ARM11")
    print("Scope: native state transition fixture; no live controller, scene physics, or gameplay.")


if __name__ == "__main__":
    main()
