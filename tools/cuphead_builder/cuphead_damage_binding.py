"""Check closed damage-event metadata without emitting original CIL or offsets."""
import argparse
import hashlib
import json
import os
import re
import shlex
import subprocess
import tempfile
import sys
from pathlib import Path

try:
    from .cuphead_arm11_aot import class_token_at
except ImportError:
    from cuphead_arm11_aot import class_token_at

ASSEMBLY = "Assembly-CSharp.dll"
CORE_TOKEN = "b77a5c561934e089"
CAS = "System.Threading.Interlocked::CompareExchange"
CAS_SIG = "1001031e00101e001e001e00"
DELEGATE_SIG = "0002127112711271"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def one(rows, what):
    rows = list(rows)
    check(len(rows) == 1, f"missing or ambiguous {what}")
    return rows[0]


def token(value, tag):
    check(isinstance(value, str) and re.fullmatch(f"0x{tag:02x}[0-9a-f]{{6}}", value)
          and int(value, 16) & 0xffffff, f"invalid token for metadata table {tag:#x}")
    return value


def ref(sig, prefix):
    blob = bytes.fromhex(sig)
    head = bytes.fromhex(prefix)
    check(blob.startswith(head), "unexpected managed reference signature")
    result, end = class_token_at(blob, len(head))
    check(end == len(blob), "trailing managed reference signature data")
    return result


def operand_token(op, table, tag):
    check(op.get("kind") == "metadata_token" and op.get("table") == table and
          type(op.get("rid")) is int and 0 < op["rid"] <= 0xffffff, f"invalid {table} operand")
    return f"0x{tag << 24 | op['rid']:08x}"


def check_core(op, name, sig, owner="symbol"):
    check(op.get(owner) == name and op.get("scope_assembly") == "mscorlib"
          and op.get("scope_public_key_token") == CORE_TOKEN and op.get("signature_hex") == sig,
          f"unverified scoped runtime binding for {name}")


def identify_cas(pe, method_token, spec_token):
    # The existing audit's MethodSpec records omit the actual scope key.
    # Follow its AssemblyRef in the same module and confirm the typed call
    # occurs inside the actual method identified by the audit.
    try:
        from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    except ImportError:
        from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    tables = pe.net.mdtables
    method = tables.MethodDef.rows[(int(method_token, 16) & 0xffffff) - 1]
    body = CilMethodBody(_DnfileMethodBodyReader(pe, method))
    check(sum(getattr(i, "mnemonic", None) == "call" and
              getattr(getattr(i, "operand", None), "value", None) == int(spec_token, 16)
              for i in body.instructions) == 1, "MethodSpec not confirmed in the original method body")
    spec = tables.MethodSpec.rows[(int(spec_token, 16) & 0xffffff) - 1]
    member = spec.Method
    check(member.table.name == "MemberRef", "MethodSpec parent is not a MemberRef")
    parent = member.row.Class
    check(parent.table.name == "TypeRef", "CompareExchange owner is not an external TypeRef")
    scope = parent.row.ResolutionScope
    check(scope.table.name == "AssemblyRef", "CompareExchange has no AssemblyRef scope")
    return {"declaring_symbol": f"{parent.row.TypeNamespace}.{parent.row.TypeName}::{member.row.Name}",
            "scope_assembly": str(scope.row.Name), "scope_public_key_token": bytes(scope.row.PublicKey.value).hex(),
            "signature_hex": bytes(member.row.Signature.value).hex(),
            "instantiation_hex": bytes(spec.Instantiation.value).hex()}


def exact_accessor_loop(instructions, owner, field_tok):
    """Freeze the full straight-line load/Combine/CAS/retry semantic pattern."""
    expected = ("ldarg.0", "ldfld", "stloc.0", "ldloc.0", "stloc.1",
                "ldarg.0", "ldflda", "ldloc.1", "ldarg.1", "call",
                "castclass", "ldloc.0", "call", "stloc.0", "ldloc.0",
                "ldloc.1", "bne.un", "ret")
    got = tuple("bne.un" if row["opcode"] == "bne.un.s" else row["opcode"]
                for row in instructions)
    check(got == expected, "event accessor does not have the exact audited publication loop")
    initial = instructions[1]["operand"]
    check(operand_token(initial, "Field", 4) == field_tok
          and initial.get("declaring_type_token") == owner, "event initial load uses a different field")
    check(instructions[-2]["operand"] == instructions[3]["offset"], "event retries from the wrong stack state")
    check(len({i["offset"] for i in instructions}) == len(instructions)
          and all(a["offset"] < b["offset"] for a, b in zip(instructions, instructions[1:])),
          "event accessor has invalid instruction boundaries")


def confirm_exact_original_accessor(pe, method_token, instructions):
    try:
        from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    except ImportError:
        from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    methods = pe.net.mdtables.MethodDef.rows
    rid = int(method_token, 16) & 0xffffff
    check(1 <= rid <= len(methods), "invalid original event method RID")
    body = CilMethodBody(_DnfileMethodBodyReader(pe, methods[rid - 1]))
    check(not body.exception_handlers
          and [(i.offset, bytes(i.get_bytes()).hex()) for i in body.instructions]
          == [(i["offset"], i.get("bytes")) for i in instructions],
          "event accessor instruction bytes do not match the original installed DLL")


def emit_accessors(binding):
    """Produce native adapters that use declared atomic sidecar storage."""
    delegate_type = token(binding["delegate_type"], 2)
    return '\n'.join([
        '#include "cuphead_damage_event.h"',
        'int cup_original_damage_add(CupDamageEvent *event, unsigned char *handler) {',
        f'    if (!event || event->slot.tag != {delegate_type}u) return 0;',
        '    return cup_damage_event_add(event, handler);', '}',
        'int cup_original_damage_remove(CupDamageEvent *event, unsigned char *handler) {',
        f'    if (!event || event->slot.tag != {delegate_type}u) return 0;',
        '    return cup_damage_event_remove(event, handler);', '}', '',
    ])


def accessor(row, owner, field_tok, delegate, closed_arg, name, pe, exact=False):
    check(row.get("declaring_type_token") == owner and row.get("is_static") is False
          and row.get("is_virtual") is False and row.get("body_status") == "decoded"
          and row.get("exception_handlers") == [], f"unexpected metadata for event {name} accessor")
    check(row.get("signature_hex") == "200101" + closed_arg
          and row.get("local_signature_hex") == "0702" + closed_arg * 2,
          f"unexpected signature for event {name} accessor")
    method = token(row["metadata_token"], 6)
    instructions = row["instructions"]
    def matching(op):
        return [i for i in instructions if i["opcode"] == op]
    addr = one(matching("ldflda"), f"{name} event field address")
    check(operand_token(addr["operand"], "Field", 4) == field_tok and
          addr["operand"].get("declaring_type_token") == owner, "event field address token mismatch")
    cast = one(matching("castclass"), f"{name} delegate cast")
    check(operand_token(cast["operand"], "TypeDef", 2) == delegate, "event cast token mismatch")
    calls = matching("call")
    check(len(calls) == 2, "expected exactly two calls in event accessor")
    combine, cas = (c["operand"] for c in calls)
    member = operand_token(combine, "MemberRef", 10)
    check_core(combine, f"System.Delegate::{name}", DELEGATE_SIG)
    spec = operand_token(cas, "MethodSpec", 43)
    if pe is not None:
        actual = identify_cas(pe, method, spec)
        check(all(k not in cas or cas[k] == v for k, v in actual.items()),
              "audit MethodSpec disagrees with input assembly")
        cas = actual
    check_core(cas, CAS, CAS_SIG, "declaring_symbol")
    check(cas.get("instantiation_hex") == "0a01" + closed_arg, "CompareExchange is not closed over the event delegate")
    retry = one(matching("bne.un") + matching("bne.un.s"), f"{name} retry branch")
    check(type(retry["operand"]) is int and retry["operand"] in {i["offset"] for i in instructions}
          and retry["operand"] <= addr["offset"] < calls[0]["offset"] < cast["offset"]
          < calls[1]["offset"] < retry["offset"], "event CAS retry ordering disagrees")
    if exact:
        check(pe is not None, "original assembly is required for accessor lowering")
        exact_accessor_loop(instructions, owner, field_tok)
        confirm_exact_original_accessor(pe, method, instructions)
    return {"method": method, "delegate_operation": member,
            "compare_exchange_methodspec": spec,
            "compare_exchange_instantiation": cas["instantiation_hex"]}


def plan(index, methods, pe=None, exact=False):
    types = [c for c in index["classes"] if c["assembly"] == ASSEMBLY]
    receiver = one((c for c in types if c["full_name"] == "DamageReceiver"), "DamageReceiver TypeDef")
    owner = token(receiver["metadata_token"], 2)
    field = one((f for f in receiver["field_metadata"] if f["name"] == "OnDamageTaken"), "damage event field")
    check(field.get("static") is False, "event field is static")
    field_tok = token(field["metadata_token"], 4)
    delegate = ref(field["signature_hex"], "0612")
    arg = field["signature_hex"][2:]
    dt = one((c for c in types if c["metadata_token"] == delegate), "damage event delegate")
    check(dt.get("base_type") == "System.MulticastDelegate", "event type is not a multicast delegate")
    by_assembly = [m for m in methods if m["assembly"] == ASSEMBLY]

    def method(owner, name):
        return one((m for m in by_assembly if m.get("declaring_type_token") == owner and m["name"] == name), name)

    ctor, invoke = (method(delegate, n) for n in (".ctor", "Invoke"))
    for row in (ctor, invoke):
        check(row.get("body_status") == "no_body" and row.get("is_static") is False
              and re.search(r"(?m)^miRuntime\s+True$", row.get("implementation_flags", "")),
              "delegate entry is not a CLR runtime method")
    check(ctor.get("signature_hex") == "2002011c18", "unexpected delegate constructor signature")
    damage_info = ref(invoke["signature_hex"], "20010112")
    check(one((c for c in types if c["metadata_token"] == damage_info), "damage argument TypeDef")["full_name"]
          == "DamageInfo", "unexpected damage argument type")
    add = accessor(method(owner, "add_OnDamageTaken"), owner, field_tok, delegate, arg, "Combine", pe, exact=exact)
    remove = accessor(method(owner, "remove_OnDamageTaken"), owner, field_tok, delegate, arg, "Remove", pe, exact=exact)
    check(add["compare_exchange_methodspec"] == remove["compare_exchange_methodspec"],
          "accessors disagree on CompareExchange MethodSpec")
    motor = one((c for c in types if c["full_name"] == "LevelPlayerMotor"), "LevelPlayerMotor TypeDef")
    motor_type = token(motor["metadata_token"], 2)
    awake, callback = (method(motor_type, n) for n in ("OnAwake", "OnDamageTaken"))
    callback_token = token(callback["metadata_token"], 6)
    ctor_token = token(ctor["metadata_token"], 6)
    check(callback.get("is_static") is False and callback.get("is_virtual") is False
          and callback.get("body_status") == "decoded" and callback["signature_hex"] == invoke["signature_hex"],
          "damage callback does not match the closed delegate signature")
    def is_method(ins, opcode, target):
        op = ins.get("operand")
        return (ins.get("opcode") == opcode and isinstance(op, dict)
                and op.get("kind") == "metadata_token" and op.get("table") == "MethodDef"
                and type(op.get("rid")) is int and op["rid"] == (int(target, 16) & 0xffffff))

    instructions = awake["instructions"]
    check(awake.get("body_status") == "decoded"
          and sum(is_method(a, "ldftn", callback_token) and is_method(b, "newobj", ctor_token)
                  and is_method(c, "callvirt", add["method"])
                  for a, b, c in zip(instructions, instructions[1:], instructions[2:])) == 1,
          "OnAwake does not contain the audited callback/constructor/accessor sequence")
    return {"assembly": ASSEMBLY, "receiver_type": owner, "event_field": field_tok,
            "delegate_type": delegate, "delegate_ctor": ctor_token,
            "subscription_method": token(awake["metadata_token"], 6), "target_method": callback_token,
            "delegate_invoke": token(invoke["metadata_token"], 6), "damage_argument_type": damage_info,
            "compare_exchange": {"scope": "mscorlib", "public_key_token": CORE_TOKEN,
                                 "member": CAS, "signature_hex": CAS_SIG},
            "add": add, "remove": remove}


def execute_native_accessors(source, delegate_type, compiler):
    """Execute proven add/remove in an emulated ARM11 sidecar fixture."""
    from elftools.elf.elffile import ELFFile
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
    from unicorn.arm_const import (UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0,
                                   UC_ARM_REG_SP, UC_CPU_ARM_11MPCORE)

    native = Path(__file__).with_name("native")
    with tempfile.TemporaryDirectory(prefix="cuphead-damage-arm11-") as directory:
        root = Path(directory)
        elf, ld = root / "check.elf", root / "check.ld"
        ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { KEEP(*(.text*)) } }\n",
                      encoding="ascii")
        files = ["cuphead_damage_accessor_test.c", "cuphead_damage_event.c", "cuphead_delegate_slot.c",
                 "cuphead_delegate.c", "cuphead_object_arena.c"]
        subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                        "-std=c11", "-ffreestanding", "-O2", "-nostdlib", "-fno-sanitize=all",
                        "-I", str(native), f"-DCUP_CHECKED_DELEGATE_TAG={delegate_type}u",
                        "-T", str(ld), str(source), *(str(native / file) for file in files),
                        "-o", str(elf)], check=True)
        cpu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        cpu.ctl_set_cpu_model(UC_CPU_ARM_11MPCORE)
        with elf.open("rb") as stream:
            program = ELFFile(stream)
            check(program.header.e_machine == "EM_ARM" and program.little_endian, "expected ARM11 ELF")
            segments = list(program.iter_segments(type="PT_LOAD"))
            start = min(s["p_vaddr"] for s in segments) & ~4095
            end = (max(s["p_vaddr"] + s["p_memsz"] for s in segments) + 4095) & ~4095
            cpu.mem_map(start, end - start)
            for seg in segments:
                if seg.data():
                    cpu.mem_write(seg["p_vaddr"], seg.data())
            main_addr = one((s["st_value"] for s in program.get_section_by_name(".symtab").iter_symbols()
                             if s.name == "main"), "ARM11 test entry point")
        stop = 0x400000
        cpu.mem_map(stop, 0x4000)
        cpu.reg_write(UC_ARM_REG_SP, stop + 0x4000)
        cpu.reg_write(UC_ARM_REG_LR, stop)
        cpu.emu_start(main_addr, stop, count=100000)
        check(cpu.reg_read(UC_ARM_REG_PC) == stop and cpu.reg_read(UC_ARM_REG_R0) == 0,
              f"ARM11 accessor test failed (result={cpu.reg_read(UC_ARM_REG_R0)})")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("type_index", type=Path)
    parser.add_argument("methods_jsonl", type=Path)
    parser.add_argument("--assembly-dll", type=Path, help="locally authorized original Assembly-CSharp.dll")
    parser.add_argument("--emit-accessors", type=Path,
                        help="emit checked native add/remove adapters using atomic sidecar storage")
    parser.add_argument("--execute-arm11-accessors", action="store_true")
    parser.add_argument("--cc", default=os.environ.get("ARM11_CC", "arm-none-eabi-gcc"))
    args = parser.parse_args(argv)
    if args.execute_arm11_accessors and not args.emit_accessors:
        parser.error("--execute-arm11-accessors requires --emit-accessors")
    if args.emit_accessors and not args.assembly_dll:
        parser.error("--emit-accessors requires the original --assembly-dll")
    pe = None
    try:
        if args.assembly_dll:
            import dnfile
            pe = dnfile.dnPE(str(args.assembly_dll))
            check(len(pe.net.mdtables.Assembly.rows) == 1
                  and str(pe.net.mdtables.Assembly.rows[0].Name) + ".dll" == ASSEMBLY,
                  "unexpected input assembly name")
        index = json.loads(args.type_index.read_text(encoding="utf-8"))
        with args.methods_jsonl.open(encoding="utf-8") as source:
            summary = plan(index, (json.loads(row) for row in source), pe, exact=args.emit_accessors is not None)
        if args.emit_accessors:
            args.emit_accessors.write_text(emit_accessors(summary), encoding="utf-8")
        if args.execute_arm11_accessors:
            execute_native_accessors(args.emit_accessors, summary["delegate_type"], shlex.split(args.cc))
            print("PASS: exact original damage add/remove operations lowered and tested on emulated ARM11")
            print("Scope: atomic sidecar fixture with a test callback; no LevelPlayerMotor.OnAwake execution.")
        if pe is not None:
            summary["assembly_sha256"] = hashlib.sha256(args.assembly_dll.read_bytes()).hexdigest()
    except (ValueError, KeyError, TypeError, AttributeError, OSError, ImportError, IndexError) as exc:
        parser.exit(1, f"Damage binding: {exc}\n")
    finally:
        if pe is not None:
            pe.close()
    print(json.dumps(summary, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
