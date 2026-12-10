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
    from .cuphead_arm11_aot import (check_external_types, check_prefixes, check_value_types, class_token_at, compile_object, emit_c, enums_from_type_index, list_element, local_class_token, read_methods, scalar_type, verified_object_base_call)
    from .cuphead_deep_scan import scan_managed_assemblies
except ImportError:
    from cuphead_arm11_aot import (check_external_types, check_prefixes, check_value_types, class_token_at, compile_object, emit_c, enums_from_type_index, list_element, local_class_token, read_methods, scalar_type, verified_object_base_call)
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


def plan_directions(index, methods):
    names = {"Trilean", "Trilean2", "LevelPlayerMotor"}
    rows = [x for x in index["classes"] if x["assembly"] == ASSEMBLY and x["full_name"] in names]
    classes = {x["full_name"]: x for x in rows}
    if len(rows) != len(names):
        raise ValueError("original direction classes are missing or ambiguous")
    tokens = {name: row["metadata_token"] for name, row in classes.items()}
    value_types = {tokens["Trilean"]: 4, tokens["Trilean2"]: 8}
    layouts = {
        "Trilean": (4, {"value": 0}),
        "Trilean2": (8, {"x": 0, "y": 4}),
        "LevelPlayerMotor": (32, {"<MoveDirection>k__BackingField": 8,
                                   "<LookDirection>k__BackingField": 16, "<TrueLookDirection>k__BackingField": 24}),
    }
    fields = {}
    for name, (nbytes, offsets) in layouts.items():
        for k, offset in offsets.items():
            matches = [f for f in classes[name]["field_metadata"] if f["name"] == k]
            if len(matches) != 1:
                raise ValueError("original direction field is missing or ambiguous")
            f = matches[0]
            fields[f["metadata_token"]] = {"owner": name, "owner_token": tokens[name], "symbol": name + "::" + k,
                "signature_hex": f["signature_hex"], "offset": offset, "object_size": nbytes}
    check_value_types(value_types, index, ASSEMBLY, {}, fields)

    def select(owner, name, sig=None):
        matches = [t for t, m in methods.items() if m.get("declaring_type_token") == tokens[owner]
                   and m["name"] == name and (sig is None or sig == m["signature_hex"])]
        if len(matches) != 1:
            raise ValueError(f"original direction target {owner}::{name} is ambiguous")
        return {"kind": "metadata_token", "table": "MethodDef", "rid": matches[0] & 0xffffff}

    constructor = select("Trilean2", ".ctor", "2002010808")
    # Harness reproduces only the original direction calls and invokes the
    # actual value constructors and setters from the original assembly.
    sequence = []
    for name, initial_x in (("set_MoveDirection", "ldc.i4.0"), ("set_LookDirection", "ldc.i4.1"),
                            ("set_TrueLookDirection", "ldc.i4.1")):
        sequence += [("ldarg.0", None), (initial_x, None), ("ldc.i4.0", None),
                     ("newobj", constructor), ("call", select("LevelPlayerMotor", name))]
    sequence.append(("ret", None))
    test_token = 0x06ffffff
    if test_token in methods:
        raise ValueError("direction test harness token already exists")
    methods[test_token] = {"type": "LevelPlayerMotor", "name": "direction_fixture",
                           "declaring_type_token": tokens["LevelPlayerMotor"], "body_status": "decoded",
                           "signature_hex": "200001", "exception_handlers": [], "instructions":
                           [{"offset": i, "opcode": op, "operand": arg} for i, (op, arg) in enumerate(sequence)]}
    return fields, value_types, test_token, tokens["LevelPlayerMotor"]


def plan_properties(index, methods):
    classes = {x["metadata_token"]: x for x in index["classes"] if x["assembly"] == ASSEMBLY}
    motor = [x for x in classes.values() if x["full_name"] == "LevelPlayerMotor"]
    if len(motor) != 1:
        raise ValueError("original motor TypeDef is missing or ambiguous")
    owner = motor[0]["metadata_token"]
    property_ref = next(x for x in motor[0]["field_metadata"] if x["name"] == "properties")
    ref_sig = bytes.fromhex(property_ref["signature_hex"])
    if ref_sig[:2] != b"\x06\x12":
        raise ValueError("original properties field is not a local class reference")
    ptype = local_class_token(ref_sig)
    info = classes[ptype]
    if info["full_name"] != "Properties" or info["base_type"] != "System.Object":
        raise ValueError("unexpected original Properties class")
    ctors = [(k,m) for k,m in methods.items() if m.get("declaring_type_token") == ptype
             and m["name"] == ".ctor" and m["signature_hex"] == "200001"]
    if len(ctors) != 1:
        raise ValueError("original Properties constructor is missing or ambiguous")
    ctor, method = ctors[0]
    scalar_fields = [f for f in info["field_metadata"] if f.get("static") is False]
    size = 4 * len(scalar_fields)
    if not size:
        raise ValueError("original Properties metadata omitted field storage")
    fields = {}
    enum32 = enums_from_type_index(index, ASSEMBLY)
    for i, f in enumerate(scalar_fields):
        sig = bytes.fromhex(f["signature_hex"])
        marker, end = scalar_type(sig, 1, enum32)
        if sig[:1] != b"\x06" or end != len(sig) or marker not in (0x08, 0x09, 0x0c):
            raise ValueError("unsupported original Properties field representation")
        fields[f["metadata_token"]] = {"owner": "Properties", "owner_token": ptype,
            "symbol": "Properties::" + f["name"], "signature_hex": f["signature_hex"], "offset": 4*i,
            "object_size": size, "marker": marker}
    instructions = method["instructions"]
    tail = instructions[-3:]
    if [i["opcode"] for i in tail] != ["ldarg.0", "call", "ret"] or not verified_object_base_call(tail[1]["operand"]):
        raise ValueError("original Properties constructor has an unsupported base invocation")
    payload = bytearray(size)
    assigned = set()
    init = instructions[:-3]
    if len(init) % 3:
        raise ValueError("original Properties is not a sequence of scalar initializer stores")
    for i in range(0, len(init), 3):
        load, const, store = init[i:i+3]
        if load["opcode"] != "ldarg.0" or store["opcode"] != "stfld":
            raise ValueError("unexpected original Properties initialization operation")
        dest = store["operand"]
        key = f"0x{0x04000000|dest['rid']:08x}"
        if key not in fields or key in assigned or dest.get("declaring_type_token") != ptype:
            raise ValueError("unexpected original Properties initializer field")
        f = fields[key]
        if const["opcode"] == "ldc.r4" and f["marker"] == 0x0c:
            value = bytes.fromhex(const["bytes"])
            if len(value) != 5 or value[0] != 0x22:
                raise ValueError("invalid original floating-point literal")
            bits = value[1:]
        elif const["opcode"] in ("ldc.i4", "ldc.i4.s") and f["marker"] != 0x0c:
            bits = struct.pack("<i", const["operand"])
        else:
            raise ValueError("unsupported original Properties scalar initialization")
        payload[f["offset"]:f["offset"]+4] = bits
        assigned.add(key)
    if len(assigned) != len(fields):
        raise ValueError("original Properties test requires an initializer for every selected field")
    for f in fields.values():
        f.pop("marker")

    # Invoke the exact newobj/stfld prefix of the original OnAwake. The
    # surrounding engine state and the payload offsets are a native fixture.
    fields[property_ref["metadata_token"]] = {"owner": "LevelPlayerMotor", "owner_token": owner,
        "symbol": "LevelPlayerMotor::properties", "signature_hex": property_ref["signature_hex"],
        "offset": 4, "object_size": 12}
    root = 0x06fffffe
    if root in methods:
        raise ValueError("Properties test harness token already exists")
    methods[root] = {"type": "LevelPlayerMotor", "name": "properties_fixture", "declaring_type_token": owner,
        "body_status": "decoded", "signature_hex": "200001", "exception_handlers": [], "instructions": [
            {"offset": 1, "opcode": "ldarg.0", "operand": None},
            {"offset": 2, "opcode": "newobj", "operand": {"kind": "metadata_token", "table": "MethodDef", "rid": ctor & 0xffffff}},
            {"offset": 7, "opcode": "stfld", "operand": {"kind": "metadata_token", "table": "Field",
                "rid": int(property_ref["metadata_token"],16) & 0xffffff, "symbol": "LevelPlayerMotor::properties",
                "declaring_type_token": owner}},
            {"offset": 12, "opcode": "ret", "operand": None},
        ]}
    return fields, {ptype: "Properties", owner: "LevelPlayerMotor"}, {ptype: size}, enum32, (root, owner, ptype, bytes(payload))


def plan_velocity(index, methods, property_fields, properties):
    classes = {x["metadata_token"]: x for x in index["classes"] if x["assembly"] == ASSEMBLY}
    prop_method, motor_type, prop_type, payload = properties
    motor = classes[motor_type]
    fields = {f["name"]: f for f in motor["field_metadata"]}
    velocity_field, property_field = fields["velocityManager"], fields["properties"]
    sig = bytes.fromhex(velocity_field["signature_hex"])
    if sig[:2] != b"\x06\x12":
        raise ValueError("original velocity manager field is not a local class reference")
    velocity_type = local_class_token(sig)
    velocity = classes[velocity_type]
    if velocity["full_name"] != "VelocityManager" or velocity["base_type"] != "System.Object":
        raise ValueError("unexpected original VelocityManager TypeDef")
    constructors = [(k, m) for k, m in methods.items() if m.get("declaring_type_token") == velocity_type
                    and m["name"] == ".ctor"]
    if len(constructors) != 1:
        raise ValueError("original VelocityManager constructor is missing or ambiguous")
    ctor, record = constructors[0]
    generic_ctors = [i["operand"] for i in record["instructions"] if i["opcode"] == "newobj"]
    if len(generic_ctors) != 1 or generic_ctors[0].get("declaring_symbol") != "System.Collections.Generic.List`1::.ctor":
        raise ValueError("original VelocityManager does not contain a verified reference-list constructor")
    spec = generic_ctors[0]["owner_type_spec_hex"]
    element = list_element(spec)
    if classes[element]["full_name"] != "Force":
        raise ValueError("original velocity list does not contain Force references")
    tag = "0x02f00001"
    if tag in classes:
        raise ValueError("native reference list tag collides with an original TypeDef")
    allocated = {spec: {"tag": tag, "capacity": 32}}
    selected = {f["name"]: f for f in velocity["field_metadata"]}
    if selected["forces"]["signature_hex"] != "06" + spec or selected["maxY"]["signature_hex"] != "060c":
        raise ValueError("original velocity field signatures disagree with the constructor")
    bindings = {}
    for name, offset in (("maxY", 0), ("yEase", 4), ("forces", 8)):
        field = selected[name]
        bindings[field["metadata_token"]] = {"owner": "VelocityManager", "owner_token": velocity_type,
            "symbol": "VelocityManager::"+name, "signature_hex": field["signature_hex"], "offset": offset, "object_size": 12}
    bindings[velocity_field["metadata_token"]] = {"owner": "LevelPlayerMotor", "owner_token": motor_type,
        "symbol": "LevelPlayerMotor::velocityManager", "signature_hex": velocity_field["signature_hex"],
        "offset": 8, "object_size": 12}

    def field_op(key, binding):
        return {"kind": "metadata_token", "table": "Field", "rid": int(key,16) & 0xffffff,
                "symbol": binding["symbol"], "declaring_type_token": binding["owner_token"]}

    prop_load = field_op(property_field["metadata_token"], property_fields[property_field["metadata_token"]])
    prop_bits = []
    loads = []
    for name in ("maxSpeedY", "yEase"):
        key, field = next((k,v) for k,v in property_fields.items() if v["symbol"] == "Properties::"+name)
        loads += [("ldarg.0", None), ("ldfld", prop_load), ("ldfld", field_op(key, field))]
        prop_bits.append(payload[field["offset"]:field["offset"]+4])
    sequence = [("ldarg.0", None), ("call", {"kind": "metadata_token", "table": "MethodDef", "rid": prop_method & 0xffffff}),
                ("ldarg.0", None), ("ldarg.0", None), *loads,
                ("newobj", {"kind": "metadata_token", "table": "MethodDef", "rid": ctor & 0xffffff}),
                ("stfld", field_op(velocity_field["metadata_token"], bindings[velocity_field["metadata_token"]])),
                ("ret", None)]
    root = 0x06fffffd
    if root in methods:
        raise ValueError("velocity test harness token already exists")
    methods[root] = {"type": "LevelPlayerMotor", "name": "velocity_fixture", "declaring_type_token": motor_type,
        "body_status": "decoded", "signature_hex": "200001", "exception_handlers": [], "instructions":
        [{"offset": i, "opcode": op, "operand": operand} for i,(op,operand) in enumerate(sequence)]}
    return bindings, {velocity_type: "VelocityManager", element: "Force"}, {velocity_type: 12}, allocated, (
        root, motor_type, velocity_type, tag, b"".join(prop_bits))


def plan_axes(index, methods):
    local = {x["metadata_token"]: x for x in index["classes"] if x["assembly"] == ASSEMBLY}
    motor = [x for x in local.values() if x["full_name"] == "LevelPlayerMotor"]
    if len(motor) != 1:
        raise ValueError("original motor TypeDef is missing or ambiguous")

    def field(owner, name):
        matches = [x for x in local[owner]["field_metadata"] if x["name"] == name]
        if len(matches) != 1:
            raise ValueError("axis manager metadata is missing or ambiguous")
        return matches[0]

    def local_class(f):
        sig = bytes.fromhex(f["signature_hex"])
        if sig[:2] != b"\x06\x12":
            raise ValueError("expected an original local class reference")
        return local_class_token(sig)

    root_owner = motor[0]["metadata_token"]
    manager_field = field(root_owner, "directionManager")
    direction = local_class(manager_field)
    hit = local_class(field(direction, "up"))
    if any(local_class(field(direction, side)) != hit for side in ("down", "left", "right")):
        raise ValueError("original directional contacts do not share the same Hit type")
    if any(local[token]["full_name"] != name or local[token]["base_type"] != "System.Object"
           for token, name in ((direction,"DirectionManager"),(hit,"Hit"))):
        raise ValueError("unexpected DirectionManager or Hit class")
    scoped = {x["full_name"]: x["metadata_token"] for x in index.get("type_references", [])
              if x["assembly"] == ASSEMBLY and x["scope_assembly"] == "UnityEngine.CoreModule"
              and x["full_name"] in ("UnityEngine.Vector2", "UnityEngine.GameObject")}
    if set(scoped) != {"UnityEngine.Vector2", "UnityEngine.GameObject"}:
        raise ValueError("original Unity TypeRefs are not available")
    external = {v: k for k, v in scoped.items()}
    check_external_types(external,index,ASSEMBLY)
    for field_name, prefix, type_name in (("pos", b"\x06\x11", "UnityEngine.Vector2"),
                                          ("gameObject", b"\x06\x12", "UnityEngine.GameObject")):
        sig = bytes.fromhex(field(hit, field_name)["signature_hex"])
        token, end = class_token_at(sig, 2, allow_external=True)
        if sig[:2] != prefix or end != len(sig) or token != scoped[type_name]:
            raise ValueError("original Hit field does not match its UnityCore TypeRef")
    types = {direction: "DirectionManager", hit: "Hit", root_owner: "LevelPlayerMotor",
             scoped["UnityEngine.GameObject"]: "UnityEngine.GameObject"}
    values = {scoped["UnityEngine.Vector2"]: 8}
    sizes = {direction: 16, hit: 20}
    bindings = {}
    for owner, size, offsets in (
        (root_owner,12,{"directionManager":4}), (direction,16,{"up":0,"down":4,"left":8,"right":12}),
        (hit,20,{"able":0,"pos":4,"gameObject":12,"distance":16}),
    ):
        name = types[owner]
        for f_name, off in offsets.items():
            f = field(owner,f_name)
            bindings[f["metadata_token"]] = {"owner":name,"owner_token":owner,"symbol":name+"::"+f_name,
                "signature_hex":f["signature_hex"],"offset":off,"object_size":size}
    ctors = [k for k,m in methods.items() if m.get("declaring_type_token")==direction
             and m["name"]==".ctor" and m["signature_hex"]=="200001"]
    if len(ctors) != 1:
        raise ValueError("original DirectionManager constructor is missing or ambiguous")
    root = 0x06fffffc
    if root in methods:
        raise ValueError("axis test harness token already exists")
    methods[root] = {"type":"LevelPlayerMotor","name":"axes_fixture","declaring_type_token":root_owner,
        "body_status":"decoded","signature_hex":"200001","exception_handlers":[],"instructions":[
            {"offset":1,"opcode":"ldarg.0","operand":None},
            {"offset":2,"opcode":"newobj","operand":{"kind":"metadata_token","table":"MethodDef","rid":ctors[0]&0xffffff}},
            {"offset":7,"opcode":"stfld","operand":{"kind":"metadata_token","table":"Field",
             "rid":int(manager_field["metadata_token"],16)&0xffffff,"symbol":"LevelPlayerMotor::directionManager",
             "declaring_type_token":root_owner}},
            {"offset":12,"opcode":"ret","operand":None},
        ]}
    return bindings, types, sizes, external, values, (root,root_owner,direction,hit)


def plan_platform(index, methods):
    local = {x["metadata_token"]:x for x in index["classes"] if x["assembly"]==ASSEMBLY}
    motors = [x for x in local.values() if x["full_name"]=="LevelPlayerMotor"]
    if len(motors)!=1:
        raise ValueError("original motor TypeDef is missing or ambiguous")
    motor = motors[0]
    mt = motor["metadata_token"]
    manager_ref = next(x for x in motor["field_metadata"] if x["name"]=="platformManager")
    sig = bytes.fromhex(manager_ref["signature_hex"])
    if sig[:2] != b"\x06\x12":
        raise ValueError("expected original platform manager reference")
    manager = local_class_token(sig)
    if local[manager]["full_name"]!="PlatformManager" or local[manager]["base_type"]!="System.Object":
        raise ValueError("unexpected original platform manager type")
    candidates=[(t,m) for t,m in methods.items() if m.get("declaring_type_token")==manager and m["name"]==".ctor"]
    if len(candidates)!=1:
        raise ValueError("original PlatformManager constructor is missing or ambiguous")
    ctor,record=candidates[0]
    calls=[x["operand"] for x in record["instructions"] if x["opcode"]=="newobj"]
    if len(calls)!=1 or calls[0].get("declaring_symbol")!="System.Collections.Generic.List`1::.ctor":
        raise ValueError("missing verified IList constructor for platform exclusions")
    spec=calls[0]["owner_type_spec_hex"]
    tref=list_element(spec)
    external={tref:"UnityEngine.Transform"}
    check_external_types(external,index,ASSEMBLY)
    tag="0x02f00002"
    if tag in local:
        raise ValueError("platform list tag collides with original class")
    fields={}
    for name,offset in (("ignoredPlatforms",0),("motor",4)):
        f=next(x for x in local[manager]["field_metadata"] if x["name"]==name)
        if name=="ignoredPlatforms" and f["signature_hex"]!="06"+spec:
            raise ValueError("original platform list identity conflicts with its field")
        fields[f["metadata_token"]]={"owner":"PlatformManager","owner_token":manager,
           "symbol":"PlatformManager::"+name,"signature_hex":f["signature_hex"],"offset":offset,"object_size":12}
    rid=manager_ref["metadata_token"]
    fields[rid]={"owner":"LevelPlayerMotor","owner_token":mt,"symbol":"LevelPlayerMotor::platformManager",
                 "signature_hex":manager_ref["signature_hex"],"offset":4,"object_size":12}
    root=0x06fffffb
    if root in methods:
        raise ValueError("platform test harness token already exists")
    methods[root]={"type":"LevelPlayerMotor","name":"platform_fixture","declaring_type_token":mt,
       "body_status":"decoded","signature_hex":"200001","exception_handlers":[],"instructions":[
           {"offset":1,"opcode":"ldarg.0","operand":None},
           {"offset":2,"opcode":"ldarg.0","operand":None},
           {"offset":3,"opcode":"newobj","operand":{"kind":"metadata_token","table":"MethodDef","rid":ctor&0xffffff}},
           {"offset":8,"opcode":"stfld","operand":{"kind":"metadata_token","table":"Field",
            "rid":int(rid,16)&0xffffff,"symbol":"LevelPlayerMotor::platformManager","declaring_type_token":mt}},
           {"offset":13,"opcode":"ret","operand":None},
       ]}
    return fields,{manager:"PlatformManager",mt:"LevelPlayerMotor",tref:"UnityEngine.Transform"},{manager:12},external, {
       spec:{"tag":tag,"capacity":32}},(root,mt,manager,tag)


def execute_arm(path, compiler, obj, cases, component=None, directions=None, properties=None, velocity=None, axes=None, platform=None, bounds=None):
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
                    str(arena_source), str(arena_source.with_name("cuphead_unity_objects.c")),
                    str(arena_source.with_name("cuphead_ref_list.c")), "-o", str(elf)], check=True)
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

    if directions is not None:
        method, owner = directions
        if invoke("cup_rt_bind_arena", arena, 512) != 1:
            raise ValueError("could not initialize direction fixture arena")
        root = invoke("cup_rt_new", int(owner, 16), 32)
        if not root:
            raise ValueError("could not allocate direction fixture")
        cpu.mem_write(root, b"prefix!!" + b"?"*24)
        invoke(f"cup_aot_{method:08x}", root)
        if bytes(cpu.mem_read(root, 32)) != b"prefix!!" + struct.pack("<6I", 0, 0, 1, 0, 1, 0):
            raise ValueError("original direction setters did not preserve the expected inline values")
        print("PASS: original LevelPlayerMotor direction setters and Trilean2 constructors on ARM11")

    if properties is not None:
        method, owner, ptype, payload = properties
        if invoke("cup_rt_bind_arena", arena, 512) != 1:
            raise ValueError("could not initialize original Properties fixture arena")
        root = invoke("cup_rt_new", int(owner, 16), 12)
        if not root:
            raise ValueError("could not allocate Properties fixture")
        cpu.mem_write(root, b"LEAD" + bytes(4) + b"TAIL")
        invoke(f"cup_aot_{method:08x}", root)
        original_pointer = struct.unpack("<I", bytes(cpu.mem_read(root+4, 4)))[0]
        if (not original_pointer or bytes(cpu.mem_read(original_pointer-8, len(payload)+8))
                != struct.pack("<II", int(ptype,16),len(payload)) + payload):
            raise ValueError("original Properties defaults did not match the audited CLR literals")
        if bytes(cpu.mem_read(root, 12)) != b"LEAD" + struct.pack("<I", original_pointer) + b"TAIL":
            raise ValueError("original Properties association modified adjacent fields")
        print("PASS: original LevelPlayerMotor Properties constructor and reference store on ARM11")

    if velocity is not None:
        method, owner, velocity_type, list_tag, bits = velocity
        if invoke("cup_rt_bind_arena", arena, 1024) != 1:
            raise ValueError("could not initialize original velocity fixture arena")
        root = invoke("cup_rt_new", int(owner, 16), 12)
        cpu.mem_write(root, b"LEAD" + bytes(8))
        invoke(f"cup_aot_{method:08x}", root)
        contents = bytes(cpu.mem_read(root,12))
        properties_ptr, velocity_ptr = struct.unpack("<II", contents[4:12])
        if contents[:4] != b"LEAD" or not properties_ptr or not velocity_ptr:
            raise ValueError("original velocity association did not preserve the owning fields")
        if invoke("cup_rt_typeof", velocity_ptr) != int(velocity_type,16):
            raise ValueError("original velocity manager has the wrong runtime type")
        manager = bytes(cpu.mem_read(velocity_ptr,12))
        list_ptr = struct.unpack("<I",manager[8:])[0]
        if manager[:8] != bits or not list_ptr or invoke("cup_rt_typeof",list_ptr) != int(list_tag,16):
            raise ValueError("original velocity constructor lost its scalar or list initialization")
        if invoke("cup_ref_list_count",list_ptr) != 0:
            raise ValueError("original velocity constructor must start with an empty list")
        print("PASS: original Properties-to-VelocityManager constructor chain and List<Force> creation on ARM11")

    if axes is not None:
        method, owner, direction, hit = axes
        if invoke("cup_rt_bind_arena",arena,512) != 1:
            raise ValueError("could not initialize direction manager fixture")
        root = invoke("cup_rt_new",int(owner,16),12)
        cpu.mem_write(root,b"LEFT"+bytes(4)+b"RGHT")
        invoke(f"cup_aot_{method:08x}",root)
        payload = bytes(cpu.mem_read(root,12))
        manager = struct.unpack("<I",payload[4:8])[0]
        if payload[:4] != b"LEFT" or payload[8:] != b"RGHT" or invoke("cup_rt_typeof",manager) != int(direction,16):
            raise ValueError("original DirectionManager association did not preserve adjacent fields")
        contacts = struct.unpack("<4I",bytes(cpu.mem_read(manager,16)))
        if not all(contacts) or len(set(contacts)) != 4:
            raise ValueError("original DirectionManager did not allocate four independent contacts")
        for contact in contacts:
            if (invoke("cup_rt_typeof",contact) != int(hit,16)
                    or bytes(cpu.mem_read(contact,20)) != struct.pack("<IffIf",1,0.0,0.0,0,-1.0)):
                raise ValueError("original DirectionManager contact did not reset to its expected state")
        print("PASS: original DirectionManager constructor and four Hit.Reset paths on ARM11")

    if platform is not None:
        method, owner, mgr_type, list_tag = platform
        if invoke("cup_rt_bind_arena",arena,512)!=1:
            raise ValueError("could not initialize platform-manager fixture")
        root=invoke("cup_rt_new",int(owner,16),12)
        cpu.mem_write(root,b"LEFT"+bytes(4)+b"RGHT")
        invoke(f"cup_aot_{method:08x}",root)
        payload=bytes(cpu.mem_read(root,12))
        manager=struct.unpack("<I",payload[4:8])[0]
        if payload[:4]!=b"LEFT" or payload[8:]!=b"RGHT" or invoke("cup_rt_typeof",manager)!=int(mgr_type,16):
            raise ValueError("original platform manager association is incorrect")
        exclusions,motor,coroutine=struct.unpack("<III",bytes(cpu.mem_read(manager,12)))
        if (motor!=root or coroutine or not exclusions or invoke("cup_rt_typeof",exclusions)!=int(list_tag,16)
                or invoke("cup_ref_list_count",exclusions)!=0):
            raise ValueError("original PlatformManager did not initialize its motor and empty Transform list")
        print("PASS: original PlatformManager constructor and List<UnityEngine.Transform> creation on ARM11")
        # Exercise the same native Transform lookup targeted by AOT lowering.
        if "cup_u_get_transform" in symbols:
            if invoke("cup_rt_bind_arena", arena, 512) != 1:
                raise ValueError("could not reset Transform fixture")
            owner_tag, transform_tag = int(owner, 16), 0x02fffffe
            first = invoke("cup_rt_new", owner_tag, 8)
            second = invoke("cup_rt_new", owner_tag, 8)
            component_ref = invoke("cup_rt_new", owner_tag, 8)
            first_transform = invoke("cup_rt_new", transform_tag, 8)
            second_transform = invoke("cup_rt_new", transform_tag, 8)
            for obj_ref, owner_ref in ((first, first), (second, second),
                                       (component_ref, first), (second_transform, second),
                                       (first_transform, first)):
                if not invoke("cup_u_register", obj_ref, owner_ref):
                    raise ValueError("Transform fixture registration failed")
            if (invoke("cup_u_get_transform", component_ref, transform_tag) != first_transform
                    or invoke("cup_u_get_transform", second, transform_tag) != second_transform):
                raise ValueError("Transform lookup crossed scene owners")
            if not invoke("cup_u_finalize_destroy", first):
                raise ValueError("could not destroy first scene owner")
            if invoke("cup_u_equal", first_transform, 0) != 1:
                raise ValueError("destroyed owner's Transform remained alive")
            if invoke("cup_u_get_transform", second, transform_tag) != second_transform:
                raise ValueError("destroying one owner affected another Transform")
            print("PASS: native Transform destruction isolates scene owners on ARM11")
            print("PASS: native Transform lookup preserves scene ownership on ARM11")


    if bounds is not None:
        ctor, bounds_type, motor_type, slots = bounds
        motor_tag, bounds_tag = int(motor_type, 16), int(bounds_type, 16)
        game_tag, transform_tag, generic_tag, box_tag = 0x02fffffb, 0x02fffffe, 0x02fffffd, 0x02fffffc
        # The owner and field layout are a bounded scene fixture, not a
        # production-level reconstruction or a replacement for Unity physics.
        if not invoke("cup_rt_bind_arena", arena, 1024):
            raise ValueError("could not bind the BoundsManager fixture arena")
        foreign, foreign_box = invoke("cup_rt_new", game_tag, 4), invoke("cup_rt_new", box_tag, 4)
        if not (invoke("cup_u_register", foreign, foreign)
                and invoke("cup_u_register", foreign_box, foreign)):
            raise ValueError("could not register foreign fixture collider")
        for tags, want_local_box in (((box_tag,), True), ((generic_tag, box_tag), False), ((), False)):
            go = invoke("cup_rt_new", game_tag, 4)
            motor = invoke("cup_rt_new", motor_tag, 8)
            transform = invoke("cup_rt_new", transform_tag, 4)
            manager = invoke("cup_rt_new", bounds_tag, 16)
            colliders = [invoke("cup_rt_new", tag, 4) for tag in tags]
            if not all([go, motor, transform, manager, *colliders]):
                raise ValueError("could not allocate BoundsManager fixture")
            for item in (go, motor, transform, *colliders):
                if not invoke("cup_u_register", item, go):
                    raise ValueError("could not register BoundsManager fixture")
            cpu.mem_write(manager + 12, b"TAIL")
            invoke(f"cup_aot_{ctor:08x}", manager, motor)
            words = struct.unpack("<III", bytes(cpu.mem_read(manager, 12)))
            expected_box = colliders[0] if want_local_box else 0
            if (words[slots["transform"]] != transform or words[slots["boxCollider"]] != expected_box
                    or words[slots["<Motor>k__BackingField"]] != motor
                    or bytes(cpu.mem_read(manager + 12, 4)) != b"TAIL"):
                raise ValueError("original BoundsManager constructed the wrong collider or owner")
            cached = bytes(cpu.mem_read(motor, 8))
            if cached[:4] != struct.pack("<I", transform) or cached[4] != 1:
                raise ValueError("original transform getter did not cache same-owner transform")
        print("PASS: original BoundsManager constructor and same-owner BoxCollider2D lookup on ARM11")
        print("Scope: controlled registered objects, not original stage collision or physics.")



def run(dll, compiler, with_component=False, with_directions=False, with_properties=False, with_velocity=False, with_axes=False, with_platform=False):
    with tempfile.TemporaryDirectory(prefix="cuphead-private-") as tmp:
        work = pathlib.Path(tmp)
        managed = work / "Managed"
        managed.mkdir()
        shutil.copy2(dll, managed / ASSEMBLY)
        index = scan_managed_assemblies(managed, work)
        methods = read_methods(work / index["il_dump"], ASSEMBLY)
        # Inspect the actual lifecycle roots before synthetic fixtures are added.
        # Emit only aggregate boundary categories, never original IL or symbols.
        try:
            from .cuphead_boot_edges import trace
        except ImportError:
            from cuphead_boot_edges import trace
        motor_roots = [(token, method) for token, method in methods.items()
                       if method.get("type") == "LevelPlayerMotor"
                       and method.get("name") in {"OnAwake", "Start", "FixedUpdate"}]
        expected = {"OnAwake", "Start", "FixedUpdate"}
        found = [method["name"] for _, method in motor_roots]
        if set(found) != expected or len(found) != len(expected):
            raise ValueError("original lifecycle roots missing or ambiguous")
        for token, method in sorted(motor_roots):
            report = trace(methods, [token])
            categories = {}
            services = {}
            for boundary in report["boundaries"]:
                kind = boundary["kind"]
                count = boundary["sites"]
                categories[kind] = categories.get(kind, 0) + count
                symbol = boundary["symbol"]
                # Only publish coarse API families, not original game symbols.
                family = "other"
                for prefix in ("UnityEngine", "System", "FMOD", "mscorlib"):
                    if symbol.startswith(prefix + ".") or symbol.startswith(prefix + "::"):
                        family = prefix
                        break
                services[family] = services.get(family, 0) + count
            print("Lifecycle audit:", method["name"],
                  "reachable methods:", report["visited_methods"],
                  "boundary sites:", json.dumps(categories, sort_keys=True),
                  "service families:", json.dumps(services, sort_keys=True))
        # Resolve BoundsManager through the actual owning field rather than
        # assuming a globally unique nested class name or constructor layout.
        motor_types = [row for row in index["classes"]
                       if row["assembly"] == ASSEMBLY and row["full_name"] == "LevelPlayerMotor"]
        if len(motor_types) != 1:
            raise ValueError("original motor type missing or ambiguous")
        bounds_fields = [field for field in motor_types[0]["field_metadata"]
                         if field["name"] == "boundsManager"]
        if len(bounds_fields) == 1:
            signature = bytes.fromhex(bounds_fields[0]["signature_hex"])
            if signature[:2] == b"\x06\x12":
                bounds_token = local_class_token(signature)
                bounds_types = [row for row in index["classes"]
                                if row["assembly"] == ASSEMBLY and row["metadata_token"] == bounds_token]
                if len(bounds_types) == 1:
                    constructors = [(token, method) for token, method in methods.items()
                                    if method.get("declaring_type_token") == bounds_token
                                    and method["name"] == ".ctor"]
                    for token, method in constructors:
                        report = trace(methods, [token])
                        print("Bounds constructor audit:",
                              "signature:", method["signature_hex"],
                              "instance fields:", sum(f.get("static") is False for f in bounds_types[0]["field_metadata"]),
                              "reachable methods:", report["visited_methods"],
                              "boundary sites:", sum(x["sites"] for x in report["boundaries"]),
                              "opcodes:", json.dumps(report["opcodes"], sort_keys=True))
                    # Report only public framework API names, not game IL.
                    for token, method in constructors:
                        report = trace(methods, [token])
                        for edge in report["boundaries"]:
                            symbol = edge["symbol"]
                            if symbol.startswith(("UnityEngine.", "System.")):
                                print("Bounds framework dependency:", edge["kind"], symbol,
                                      "sites:", edge["sites"])
                        # Determine whether the existing compiler can lower the
                        # original constructor without invented runtime bindings.
                        # Inventory layout and call shapes locally; publish only
                        # aggregate metadata to guide the next native bindings.
                        from collections import Counter
                        field_shapes = Counter(
                            f["signature_hex"][2:4]
                            for f in bounds_types[0]["field_metadata"]
                            if f.get("static") is False)
                        print("Bounds field signature kinds:", json.dumps(field_shapes, sort_keys=True))
                        # Build an isolated layout from metadata order, not guessed
                        # field names. This is a candidate 32-bit fixture layout.
                        instance_fields = [f for f in bounds_types[0]["field_metadata"]
                                           if f.get("static") is False]
                        if len(instance_fields) == 3 and field_shapes == {"12": 3}:
                            candidate = {}
                            for offset, field in enumerate(instance_fields):
                                candidate[field["metadata_token"]] = {
                                    "owner": bounds_types[0]["full_name"],
                                    "owner_token": bounds_token,
                                    "symbol": bounds_types[0]["full_name"] + "::" + field["name"],
                                    "signature_hex": field["signature_hex"],
                                    "offset": offset * 4, "object_size": 12}
                            print("Bounds candidate ARM32 layout: 12 bytes, 3 reference slots")
                            # Bind external class references only when the DLL
                            # metadata independently identifies Unity Transform.
                            external_refs = {}
                            for method_record in methods.values():
                                for ins in method_record.get("instructions") or []:
                                    operand = ins.get("operand")
                                    if not isinstance(operand, dict) or operand.get("symbol") != "UnityEngine.Component::get_transform":
                                        continue
                                    sig = bytes.fromhex(operand.get("signature_hex") or "")
                                    if sig[:3] == bytes((32, 0, 18)):
                                        from cuphead_arm11_aot import class_token_at
                                        tref, end = class_token_at(sig, 3, allow_external=True)
                                        if end == len(sig):
                                            external_refs[tref] = "UnityEngine.Transform"
                            # Resolve generic component arguments against the original TypeRef table.
                            refs = {row["metadata_token"]: row for row in index.get("type_references", [])
                                    if row.get("assembly") == ASSEMBLY}
                            from cuphead_arm11_aot import class_token_at
                            for method_record in methods.values():
                                for ins in method_record.get("instructions") or []:
                                    operand = ins.get("operand")
                                    if not isinstance(operand, dict) or operand.get("declaring_symbol") != "UnityEngine.Component::GetComponent":
                                        continue
                                    sig = bytes.fromhex(operand.get("instantiation_hex") or "")
                                    if sig[:3] != b"\x0a\x01\x12":
                                        continue
                                    target, end = class_token_at(sig, 3, allow_external=True)
                                    row = refs.get(target)
                                    if end == len(sig) and row:
                                        print("Generic component TypeRef:", target, row.get("full_name"), row.get("scope_assembly"))
                                        if (row.get("full_name"), row.get("scope_assembly")) in {("UnityEngine.Transform", "UnityEngine.CoreModule"), ("UnityEngine.Collider2D", "UnityEngine.Physics2DModule")}:
                                            external_refs[target] = row["full_name"]
                            check_external_types(external_refs, index, ASSEMBLY)

                            hierarchy_fields, hierarchy_types, hierarchy_prefixes, _, _ = plan_component(index, methods)
                            local_rows = {row["metadata_token"]: row for row in index["classes"]
                                          if row.get("assembly") == ASSEMBLY}
                            by_name = {row["full_name"]: key for key, row in local_rows.items()}
                            # Follow actual metadata ancestry of the constructor receiver.
                            current = motor_types[0]["metadata_token"]
                            seen = set()
                            while current in local_rows and current not in seen:
                                seen.add(current)
                                row = local_rows[current]
                                hierarchy_types[current] = row["full_name"]
                                parent = by_name.get(row.get("base_type"))
                                if parent is None:
                                    break
                                hierarchy_types[parent] = local_rows[parent]["full_name"]
                                hierarchy_prefixes[current] = parent
                                current = parent
                            check_prefixes(hierarchy_prefixes, index, ASSEMBLY, hierarchy_types)
                            # Resolve generic GetComponent targets from the actual
                            # reference fields of BoundsManager, not arbitrary types.
                            for field in instance_fields:
                                sig = bytes.fromhex(field["signature_hex"])
                                if sig[:2] == b"\x06\x12":
                                    from cuphead_arm11_aot import class_token_at
                                    target, end = class_token_at(sig, 2, allow_external=True)
                                    if end == len(sig) and target in local_rows:
                                        hierarchy_types[target] = local_rows[target]["full_name"]


                            # Bind local cast targets and their actual inheritance chains.
                            for ins in methods[token].get("instructions") or []:
                                operand = ins.get("operand")
                                if ins.get("opcode") != "isinst" or not isinstance(operand, dict):
                                    continue
                                rid = operand.get("rid")
                                if not isinstance(rid, int):
                                    continue
                                target = f"0x{(0x02000000 if operand.get('table') == 'TypeDef' else 0x01000000) | rid:08x}"
                                row = local_rows.get(target) or refs.get(target)
                                if row:
                                    print("Bounds cast target:", target, row.get("full_name"), row.get("scope_assembly"))
                                    if row.get("full_name") == "UnityEngine.BoxCollider2D" and row.get("scope_assembly") == "UnityEngine.Physics2DModule":
                                        external_refs[target] = row["full_name"]
                                while target in local_rows:
                                    row = local_rows[target]
                                    hierarchy_types[target] = row["full_name"]
                                    parent = by_name.get(row.get("base_type"))
                                    if not parent or parent == target:
                                        break
                                    hierarchy_prefixes[target] = parent
                                    target = parent
                            check_prefixes(hierarchy_prefixes, index, ASSEMBLY, hierarchy_types)
                            check_external_types(external_refs, index, ASSEMBLY)
                            motor_type = motor_types[0]["metadata_token"]
                            cache_token = by_name.get("AbstractMonoBehaviour")
                            if cache_token is None:
                                raise ValueError("missing original transform cache declaring class")
                            for field_name, offset in (("_transform", 0), ("_transformCached", 4)):
                                fields = [f for f in local_rows[cache_token]["field_metadata"]
                                          if f["name"] == field_name and f.get("static") is False]
                                if len(fields) != 1:
                                    raise ValueError("original transform cache metadata missing")
                                f = fields[0]
                                hierarchy_fields[f["metadata_token"]] = {
                                    "owner": "AbstractMonoBehaviour", "owner_token": cache_token,
                                    "symbol": "AbstractMonoBehaviour::" + field_name,
                                    "signature_hex": f["signature_hex"], "offset": offset, "object_size": 8,
                                }
                            slots = {f["name"]: i for i, f in enumerate(instance_fields)}
                            if slots.keys() != {"transform", "boxCollider", "<Motor>k__BackingField"}:
                                raise ValueError("original BoundsManager fixture field names changed")
                            try:
                                bounds_source = emit_c(methods, [token], {**hierarchy_fields, **candidate},
                                       ref_types={**hierarchy_types, bounds_token: bounds_types[0]["full_name"],
                                                  motor_types[0]["metadata_token"]: "LevelPlayerMotor", **external_refs},
                                       object_sizes={bounds_token: 12}, base_prefixes=hierarchy_prefixes,
                                       unity_registry=True, arena_ref_writes=True, external_types=external_refs)
                            except (ValueError, KeyError, NotImplementedError) as exc:
                                print("Bounds layout lowering blocked:", type(exc).__name__, str(exc).rsplit(": ", 1)[-1][:160])
                                if with_component and with_platform:
                                    raise
                            else:
                                if with_component and with_platform:
                                    bounds_obj = work / "bounds-arm11.o"
                                    compile_object(bounds_source, bounds_obj, compiler)
                                    execute_arm(work, compiler, bounds_obj, [],
                                                bounds=(token, bounds_token, motor_type, slots))
                                else:
                                    print("Bounds layout lowering emitted C; integrated suite executes it")

                        try:
                            emit_c(methods, [token], {})
                        except (ValueError, KeyError, NotImplementedError) as exc:
                            print("Bounds lowering probe blocked:", type(exc).__name__)
                        else:
                            print("Bounds lowering probe: emitted C; execution not verified")
                    if not constructors:
                        print("Bounds constructor audit: no constructor found")
                else:
                    print("Bounds constructor audit: unresolved type")
            else:
                print("Bounds constructor audit: unsupported field signature")
        else:
            print("Bounds constructor audit: missing or ambiguous owning field")
        fields, types, sizes, cases = plan(index, methods)
        roots, prefixes, component = [], {}, None
        if with_component:
            other, extra_types, prefixes, root, tokens = plan_component(index, methods)
            fields.update(other)
            types.update(extra_types)
            roots = [root]
            component = (root, tokens)
        value_types, directions = {}, None
        if with_directions:
            other, value_types, root, owner = plan_directions(index, methods)
            fields.update(other)
            roots.append(root)
            directions = (root, owner)
        enum32, properties = {}, None
        if with_properties or with_velocity:
            other, new_types, new_sizes, enum32, properties = plan_properties(index, methods)
            fields.update(other)
            types.update(new_types)
            sizes.update(new_sizes)
            roots.append(properties[0])
        closed_lists, velocity = {}, None
        if with_velocity:
            other, new_types, new_sizes, closed_lists, velocity = plan_velocity(index, methods, fields, properties)
            fields.update(other)
            types.update(new_types)
            sizes.update(new_sizes)
            roots.append(velocity[0])
        externals, axes = {}, None
        if with_axes:
            other, axis_types, axis_sizes, externals, axis_values, axes = plan_axes(index, methods)
            fields.update(other)
            types.update(axis_types)
            sizes.update(axis_sizes)
            value_types.update(axis_values)
            roots.append(axes[0])
        platform = None
        if with_platform:
            other, ptypes, psizes, pexternals, plists, platform = plan_platform(index, methods)
            fields.update(other)
            types.update(ptypes)
            sizes.update(psizes)
            externals.update(pexternals)
            closed_lists.update(plists)
            roots.append(platform[0])
        code = emit_c(methods, roots, fields, enum32=enum32, ref_types=types, factories=[c[0] for c in cases], object_sizes=sizes,
                      base_prefixes=prefixes, arena_ref_writes=with_component or with_properties or with_velocity or with_axes or with_platform, unity_registry=with_component, value_types=value_types, closed_lists=closed_lists, external_types=externals)
        obj = work / "original.o"
        compile_object(code, obj, compiler)
        execute_arm(work, compiler, obj, cases, component, directions, properties, velocity, axes, platform)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installation", type=pathlib.Path, help="Cuphead install directory or its Assembly-CSharp.dll")
    parser.add_argument("--cc", default="arm-none-eabi-gcc")
    parser.add_argument("--player-component", action="store_true",
                        help="also execute original base OnAwake with a registered controller fixture")
    parser.add_argument("--directions", action="store_true",
                        help="execute the original direction setters and inline value constructors")
    parser.add_argument("--properties", action="store_true",
                        help="also test all original Properties defaults and the owning reference store")
    parser.add_argument("--velocity", action="store_true",
                        help="also exercise original velocity initialization and its generic reference list")
    parser.add_argument("--axes", action="store_true",
                        help="also verify original DirectionManager and its four Hit initializers")
    parser.add_argument("--platform", action="store_true",
                        help="also initialize the original platform manager and its empty Transform list")
    args = parser.parse_args(argv)
    dll = (args.installation / "Cuphead_Data/Managed" / ASSEMBLY
           if args.installation.is_dir() else args.installation)
    if not dll.is_file() or dll.name != ASSEMBLY:
        parser.error("expected the original Cuphead_Data/Managed/Assembly-CSharp.dll")
    try:
        run(dll, shlex.split(args.cc), args.player_component, args.directions, args.properties, args.velocity, args.axes, args.platform)
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"Original constructor check: {exc}\n")


if __name__ == "__main__":
    main()
