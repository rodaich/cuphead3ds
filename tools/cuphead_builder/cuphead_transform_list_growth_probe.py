"""Authenticate the original Mono growth branch used by Transform list Add."""
import argparse
from collections import Counter
import json
from pathlib import Path

try:
    from . import cuphead_arm11_aot as aot
    from .cuphead_collision_layout import Metadata, blob, identity, rows
    from .cuphead_transform_list_proof import (
        CLR, GAME, LIST, LIST_SIGNATURE, TransformListProofError, at, exact_body, exact_method,
        mono_member, need, prove_transform_list, resolves_local_method,
    )
except ImportError:
    import cuphead_arm11_aot as aot
    from cuphead_collision_layout import Metadata, blob, identity, rows
    from cuphead_transform_list_proof import (
        CLR, GAME, LIST, LIST_SIGNATURE, TransformListProofError, at, exact_body, exact_method,
        mono_member, need, prove_transform_list, resolves_local_method,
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
    choices = [entry.row for entry in owner.MethodList
               if str(entry.row.Name) == name and blob(entry.row.Signature).hex() == sig]
    if optional and not choices:
        return None
    need(len(choices) == 1, "transform_list_growth_ambiguous_method")
    raw = choices[0]
    candidates = [i for i, method in enumerate(rows(tables, "MethodDef"), 1) if method is raw]
    need(len(candidates) == 1, "transform_list_growth_missing_method")
    return candidates[0]


ADD_OPS = ("ldarg.0 ldfld ldarg.0 ldfld ldlen conv.i4 bne.un ldarg.0 ldc.i4.1 call ldarg.0 ldfld "
           "ldarg.0 dup ldfld dup stloc.0 ldc.i4.1 add stfld ldloc.0 ldarg.1 stelem ldarg.0 dup ldfld "
           "ldc.i4.1 add stfld ret")
GROW_OPS = ("ldarg.0 ldfld ldarg.1 add stloc.0 ldloc.0 ldarg.0 ldfld ldlen conv.i4 ble ldarg.0 ldarg.0 "
            "call ldc.i4.2 mul ldc.i4.4 call ldloc.0 call call ret")
GET_CAPACITY_OPS = "ldarg.0 ldfld ldlen conv.i4 ret"
SET_CAPACITY_OPS = "ldarg.1 ldarg.0 ldfld bge.un newobj throw ldarg.0 ldflda ldarg.1 call ret"
MAX_OPS = "ldarg.0 ldarg.1 ble ldarg.0 br ldarg.1 ret"
RESIZE_OPS = "ldarg.0 ldarg.0 ldind.ref brtrue ldc.i4.0 br ldarg.0 ldind.ref ldlen conv.i4 ldarg.1 call ret"
ADD_EDGES = {1:0x0a0000f7,3:0x0a0000f2,9:0x0a000102,11:0x0a0000f2,14:0x0a0000f7,
             19:0x0a0000f7,22:0x1b00008e,25:0x0a000103,28:0x0a000103}
GROW_EDGES = {1:0x0a0000f7,7:0x0a0000f2,13:0x0a000104,17:0x06003f0f,19:0x06003f0f,20:0x0a000105}
SET_EDGES = {2:0x0a0000f7,4:0x06003b1b,7:0x0a0000f2,9:0x2b000030}


def exact_growth_bodies(mono, methods):
    tables=mono.net.mdtables
    owner=at(tables,"TypeDef",LIST)
    for ref,name,sig in ((0xf2,"_items","061d1300"),(0xf7,"_size","0608"),(0x103,"_version","0608"),
                         (0x102,"GrowIfNeeded","20010108"),(0x104,"get_Capacity","200008"),
                         (0x105,"set_Capacity","20010108")):
        mono_member(tables,ref,LIST,name,sig,b"\x01\x13\x00")
        if sig.startswith("06"):
            fields=[edge.row for edge in owner.FieldList if str(edge.row.Name)==name and blob(edge.row.Signature).hex()==sig]
            need(len(fields)==1 and not fields[0].Flags.fdStatic,"transform_list_growth_wrong_storage_member")
    need(blob(at(tables,"TypeSpec",0x8e).Signature).hex()=="1300",
         "transform_list_growth_wrong_Add_element_type")
    bodies={}
    for label,owner,rid,name,sig,ops,edges,branches in (
        ("add",LIST,0xd1d,"Add","2001011300",ADD_OPS,ADD_EDGES,{6:10}),
        ("grow_if_needed",LIST,0xd1e,"GrowIfNeeded","20010108",GROW_OPS,GROW_EDGES,{10:21}),
        ("get_capacity",LIST,0xd59,"get_Capacity","200008",GET_CAPACITY_OPS,{1:0x0a0000f2},{}),
        ("set_capacity",LIST,0xd5a,"set_Capacity","20010108",SET_CAPACITY_OPS,SET_EDGES,{3:6}),
        ("signed_max",0x682,0x3f0f,"Max","0002080808",MAX_OPS,{},{2:5,4:6}),
        ("resize",0x29,0x468,"Resize","10010201101d1e0008",RESIZE_OPS,{11:0x2b000018},{3:6,5:10}),
    ):
        code,_=exact_body(mono,methods,owner,rid,name,sig,ops,edges,branches)
        bodies[label]=safe_capacity_facts(code)
    for spec_rid,method_rid_,inst,sig in ((0x30,0x468,"0a011300","10010201101d1e0008"),
                                        (0x18,0x469,"0a011e00","10010301101d1e000808")):
        specification=at(tables,"MethodSpec",spec_rid)
        resize=exact_method(tables,0x29,method_rid_,"Resize",sig)
        need(blob(specification.Instantiation).hex()==inst
             and resolves_local_method(specification.Method,at(tables,"TypeDef",0x29),resize),
             "transform_list_growth_wrong_Resize_specialization")
    return bodies


def prove_original_add_callers(original, methods):
    # AddChild and the shared List MemberRef were authenticated by
    # prove_transform_list. Also close the actual player's PlatformManager.Add.
    _, dec=exact_body(original,methods,0xa2c,0x3e01,"Add","200101120d",
                         "ldarg.0 ldfld ldarg.1 callvirt ret",{1:0x0400453d,3:0x0a00049e})
    member=dec[3].get("operand") or {}
    need(member.get("table")=="MemberRef" and member.get("rid")==0x49e
         and member.get("declaring_symbol")==LIST_NAME+"::Add" and member.get("signature_hex")=="2001011300"
         and member.get("scope_assembly")=="mscorlib" and member.get("scope_public_key_token")=="b77a5c561934e089"
         and member.get("owner_type_spec_hex")==LIST_SIGNATURE,"transform_list_growth_wrong_PlatformManager_Add_scope")
    # AddChild's full body plus its exact Add site have already been proved
    # by prove_transform_list, before this additional PlatformManager check.
    return {0x06000ff2:int(methods[0x06000ff2]["instructions"][8]["offset"]),
            0x06003e01:int(dec[3]["offset"])}


def prove_growth_probe(original_game_dll, canonical_audit):
    log = Path(canonical_audit) / "CUPHEAD-MANAGED-METHODS.jsonl"
    need(log.is_file(), "transform_list_growth_requires_fresh_canonical_audit")
    original_game_dll = Path(original_game_dll)
    prove_transform_list(original_game_dll, canonical_audit)
    methods = aot.read_methods(log, CLR)
    game_methods = aot.read_methods(log, GAME)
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
        add_sites=prove_original_add_callers(md.game, game_methods)
        summaries = exact_growth_bodies(mono, methods)
        ctor, _=exact_body(mono,methods,LIST,0xd09,".ctor","200001",
                           "ldarg.0 call ldarg.0 ldsfld stfld ret",{1:0x06000001,3:0x0a0000f1,4:0x0a0000f2})
        init, _=exact_body(mono,methods,LIST,0xd0d,".cctor","000001",
                           "ldc.i4.0 newarr stsfld ret",{1:0x1b00008e,2:0x0a0000ed})
        mono_member(tables,0xf1,LIST,"EmptyArray","061d1300",b"\x01\x13\x00")
        mono_member(tables,0xed,LIST,"EmptyArray","061d1300",b"\x01\x13\x00")
        need(blob(at(tables,"TypeSpec",0x8e).Signature).hex()=="1300",
             "transform_list_growth_wrong_empty_element")
        for label, name, sig, optional in (
            ("default_ctor", ".ctor", "200001", False),
            ("static_initializer", ".cctor", "000001", True),
            ("ensure_capacity", "EnsureCapacity", "20010108", True),
        ):
            rid = method_rid(tables, owner, name, sig, optional)
            if rid is not None:
                code, _ = exact_body(mono, methods, LIST, rid, name, sig)
                summaries[label] = safe_capacity_facts(code)
        return {"status": "source_verified_Transform_list_growth_policy",
                "add_grows_only_when_full": True, "add_requests_one_extra_element": True,
                "exact_growth_policy_proven": True, "minimum_growth_capacity": 4,
                "capacity_multiplier": 2, "arithmetic": "unchecked_i32_with_signed_maximum",
                "verified_array_resize_dispatch": True, "add_increments_version_after_store": True,
                "verified_empty_initial_capacity":0, "original_add_sites":add_sites,
                "runtime_growth_or_exception_support_proven": False, "observed_method_facts": summaries}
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
