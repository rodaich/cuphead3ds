"""Inspect exact original Mono list growth without asserting an unverified capacity policy."""
import argparse
from collections import Counter
import json
from pathlib import Path

try:
    from . import cuphead_arm11_aot as aot
    from .cuphead_collision_layout import Metadata, identity, rows
    from .cuphead_transform_list_proof import (
        CLR, LIST, TransformListProofError, at, exact_body, mono_member, need,
    )
except ImportError:
    import cuphead_arm11_aot as aot
    from cuphead_collision_layout import Metadata, identity, rows
    from cuphead_transform_list_proof import (
        CLR, LIST, TransformListProofError, at, exact_body, mono_member, need,
    )

LIST_NAME = "System.Collections.Generic.List" + chr(96) + "1"
INTEGER = {f"ldc.i4.{i}": i for i in range(9)} | {"ldc.i4.m1": -1}
ARITHMETIC = {"add", "add.ovf", "add.ovf.un", "sub", "sub.ovf", "sub.ovf.un",
              "mul", "mul.ovf", "mul.ovf.un", "shl", "shr", "shr.un"}
COMPARISON = {"beq", "bne.un", "blt", "blt.un", "ble", "ble.un", "bgt", "bgt.un",
              "bge", "bge.un", "ceq", "clt", "clt.un", "cgt", "cgt.un"}


def safe_capacity_facts(code):
    """Report only numeric/structural categories, never strings, code or unknown operands."""
    need(0 < len(code) <= 256, "transform_list_growth_method_outside_probe_budget")
    literals, arithmetic, comparisons = Counter(), Counter(), Counter()
    array_length = allocations = static_reads = 0
    for ins in code:
        name = ins.opcode.name
        if name in INTEGER:
            literals[INTEGER[name]] += 1
        elif name in {"ldc.i4", "ldc.i4.s"}:
            need(type(ins.operand) is int and -(1 << 31) <= ins.operand < (1 << 31),
                 "transform_list_growth_invalid_integer_literal")
            literals[ins.operand] += 1
        if name in ARITHMETIC:
            arithmetic[name] += 1
        if name.removesuffix(".s") in COMPARISON:
            comparisons[name.removesuffix(".s")] += 1
        array_length += name == "ldlen"
        allocations += name == "newarr"
        static_reads += name == "ldsfld"
    return {"signed_int_literal_counts": sorted(literals.items()), "arithmetic_counts": dict(sorted(arithmetic.items())),
            "comparison_counts": dict(sorted(comparisons.items())), "array_length_reads": array_length,
            "array_allocations": allocations, "static_field_reads": static_reads}


def method_rid(tables, owner, name, sig, optional=False):
    from .cuphead_collision_layout import blob
    choices = [entry.row for entry in owner.MethodList
               if str(entry.row.Name) == name and blob(entry.row.Signature).hex() == sig]
    if optional and not choices:
        return None
    need(len(choices) == 1, "transform_list_growth_ambiguous_method")
    raw = choices[0]
    candidates = [i for i, method in enumerate(rows(tables, "MethodDef"), 1) if method is raw]
    need(len(candidates) == 1, "transform_list_growth_missing_method")
    return candidates[0]


def prove_growth_probe(original_game_dll, canonical_audit):
    log = Path(canonical_audit) / "CUPHEAD-MANAGED-METHODS.jsonl"
    need(log.is_file(), "transform_list_growth_requires_fresh_canonical_audit")
    methods = aot.read_methods(log, CLR)
    md = Metadata(Path(original_game_dll))
    try:
        original = md.game.net.mdtables
        mono = md.load(md.directory / CLR)
        tables = mono.net.mdtables
        assembly = identity(at(tables, "Assembly", 1))
        need(str(at(original, "Assembly", 1).Name) == "Assembly-CSharp"
             and assembly[0] == "mscorlib" and assembly[-1].hex() == "b77a5c561934e089"
             and sum(identity(i) == assembly for i in rows(original, "AssemblyRef")) == 1,
             "transform_list_growth_requires_original_mono_assembly")
        owner = at(tables, "TypeDef", LIST)
        need(f"{owner.TypeNamespace}.{owner.TypeName}" == LIST_NAME, "transform_list_growth_wrong_owner")
        mono_member(tables, 0x102, LIST, "GrowIfNeeded", "20010108", b"\x01\x13\x00")
        code, _ = exact_body(mono, methods, LIST, 0xd1d, "Add", "2001011300",
                             edges={1: 0x0a0000f7, 3: 0x0a0000f2, 9: 0x0a000102}, branches={6: 10})
        need([i.opcode.name for i in code[:10]] == ["ldarg.0", "ldfld", "ldarg.0", "ldfld", "ldlen",
             "conv.i4", "bne.un", "ldarg.0", "ldc.i4.1", "call"], "transform_list_growth_wrong_Add_guard")
        summaries = {}
        for label, name, sig, optional in (
            ("grow_if_needed", "GrowIfNeeded", "20010108", False),
            ("default_ctor", ".ctor", "200001", False),
            ("static_initializer", ".cctor", "000001", True),
            ("set_capacity", "set_Capacity", "20010108", True),
            ("ensure_capacity", "EnsureCapacity", "20010108", True),
        ):
            rid = method_rid(tables, owner, name, sig, optional)
            if rid is not None:
                code, _ = exact_body(mono, methods, LIST, rid, name, sig)
                summaries[label] = safe_capacity_facts(code)
        return {"status": "source_verified_growth_diagnostic", "add_grows_only_when_full": True,
                "add_requests_one_extra_element": True, "exact_growth_policy_proven": False,
                "observed_method_facts": summaries}
    finally:
        md.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("canonical_audit", type=Path)
    parser.add_argument("original_game_dll", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(prove_growth_probe(args.original_game_dll, args.canonical_audit), sort_keys=True))
    except TransformListProofError as err:
        print(str(err))
        return 2
    except Exception:
        print("transform_list_growth_raw_preparation_failed")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
