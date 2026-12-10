"""Optional ARM11 execution of the original base player Awake on prefab registrations."""
import argparse
from pathlib import Path
import json
import shlex
import subprocess
import sys
import tempfile

try:
    from . import cuphead_arm11_aot as aot
    from .cuphead_collision_layout import Metadata, blob, rows, table_name, type_name
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from .cuphead_original_smoke import plan_component
    from .cuphead_player_template_native import PlayerTemplateNativeError, fixture_tables, need
except ImportError:
    import cuphead_arm11_aot as aot
    from cuphead_collision_layout import Metadata, blob, rows, table_name, type_name
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from cuphead_original_smoke import plan_component
    from cuphead_player_template_native import PlayerTemplateNativeError, fixture_tables, need

GAME = "Assembly-CSharp.dll"
MOTOR, CONTROLLER = 0x02000a1f, 0x02000a1d
BASE, PLAYER, AWAKE = 0x020009d1, 0x02000a0f, 0x06003cdf
COMPONENT_GET = 0x2b00021b
ROLES = {"LevelPlayerMotor": MOTOR, "LevelPlayerController": CONTROLLER}


def prefab_roles(plan):
    tables = fixture_tables(plan)
    selected = {}
    n = 0
    for owner_index, row in enumerate(plan["owners"]):
        for entry in row["components"]:
            script = entry.get("script")
            if isinstance(script, (tuple,list)) and len(script)==4 and script[2] in ROLES:
                need(script[0] in ("Assembly-CSharp.dll", "Assembly-CSharp") and script[1]==""
                     and entry["identity"][2]=="MonoBehaviour" and len(script[3])==3
                     and script[3][2]=="MonoScript" and script[2] not in selected,
                     "prefab_awake_wrong_script_identity")
                selected[script[2]] = (n, owner_index, entry["identity"], tuple(script[3]))
            n+=1
    need(set(selected)==ROLES.keys(), "prefab_awake_missing_roles")
    motor, controller = (selected[k] for k in ROLES)
    need(motor[1]==controller[1]==0 and controller[2]==plan.get("source_controller")
         and motor[3]!=controller[3], "prefab_awake_wrong_shared_owner")
    return tables, motor[0], controller[0]


def raw_assembly_proof(md, methods, fields, types, prefixes):
    tables = md.game.net.mdtables
    asm, cls, defs, raw_fields, specs = (rows(tables, name) for name in
                                         ("Assembly","TypeDef","MethodDef","Field","MethodSpec"))
    need(len(asm)==1 and str(asm[0].Name)=="Assembly-CSharp", "prefab_awake_wrong_assembly")

    def typedef(token):
        rid = int(token,16)&0xffffff
        need(0<rid<=len(cls), "prefab_awake_wrong_TypeDef")
        return cls[rid-1]

    for tok, name in types.items():
        need(type_name(typedef(tok))==name, "prefab_awake_wrong_TypeDef")
    for child, parent in prefixes.items():
        edge = typedef(child).Extends
        need(table_name(edge)=="TypeDef" and edge.row is typedef(parent),
             "prefab_awake_wrong_inheritance")
    expected = {"0x040042c6":(0, "0612a748"), "0x0400442d":(4, "0612a874")}
    need(set(fields)==set(expected), "prefab_awake_unknown_layout")
    for tok, field in fields.items():
        raw = raw_fields[(int(tok,16)&0xffffff)-1]
        offset,sig = expected[tok]
        need(field["offset"]==offset and field["object_size"]==8 and field["signature_hex"]==sig
             and blob(raw.Signature).hex()==sig and not raw.Flags.fdStatic
             and field["symbol"]==type_name(typedef(field["owner_token"]))+"::"+str(raw.Name)
             and any(e.row is raw for e in typedef(field["owner_token"]).FieldList),
             "prefab_awake_wrong_field_binding")
    method_scopes = {AWAKE:(PLAYER,"OnAwake","200001"), 0x06003b0a:(BASE,"get_basePlayer","200012a748"),
                     0x06003b0c:(BASE,"OnAwake","200001"), 0x06003cde:(PLAYER,"set_player","20010112a874")}
    site = None
    for token, (owner,name,sig) in method_scopes.items():
        row = methods[token]
        raw = defs[(token&0xffffff)-1]
        need(row.get("assembly")==GAME and row.get("declaring_type_token")==f"{owner:#010x}"
             and int(raw.Rva)==row.get("rva") and str(raw.Name)==row.get("name")==name
             and blob(raw.Signature).hex()==row.get("signature_hex")==sig
             and any(e.row is raw for e in cls[(owner&0xffffff)-1].MethodList),
             "prefab_awake_wrong_method")
        body = CilMethodBody(_DnfileMethodBodyReader(md.game,raw))
        decoded = row.get("instructions") or []
        need(not body.exception_handlers and row.get("exception_handlers")==[]
             and body.local_var_sig_tok is None and row.get("local_signature_hex") in ("", None)
             and len(body.instructions)==len(decoded), "prefab_awake_wrong_body_shape")
        for raw_op, op in zip(body.instructions,decoded):
            need(int(raw_op.offset)==op.get("offset") and raw_op.opcode.name==op.get("opcode")
                 and raw_op.get_bytes().hex()==op.get("bytes"), "prefab_awake_wrong_body")
            target_token = getattr(raw_op.operand,"value",None)
            if type(target_token) is int:
                table = {2:"TypeDef",4:"Field",6:"MethodDef",10:"MemberRef",43:"MethodSpec"}.get(target_token>>24)
                dec=op.get("operand")
                need(table is not None and isinstance(dec,dict) and dec.get("table")==table
                     and dec.get("rid")==target_token&0xffffff,"prefab_awake_wrong_operand")
            if type(raw_op.operand) is int:
                need(op.get("operand")==raw_op.operand,"prefab_awake_wrong_branch")
            if target_token==COMPONENT_GET:
                need(token==0x06003b0a and raw_op.opcode.name=="call" and site is None,
                     "prefab_awake_wrong_MethodSpec_site")
                site = op.get("operand")
    spec = specs[(COMPONENT_GET&0xffffff)-1]
    inst = blob(spec.Instantiation)
    need(inst[:3]==b"\x0a\x01\x12", "prefab_awake_unknown_generic_argument")
    target, end = aot.class_token_at(inst,3)
    need(end==len(inst) and target=="0x020009d2" and table_name(spec.Method)=="MemberRef",
         "prefab_awake_wrong_generic_argument")
    member = spec.Method.row
    need(str(member.Name)=="GetComponent" and blob(member.Signature).hex()=="3001001e00"
         and table_name(member.Class)=="TypeRef", "prefab_awake_wrong_member")
    scope = member.Class.row.ResolutionScope
    need(table_name(scope)=="AssemblyRef" and str(scope.row.Name)=="UnityEngine.CoreModule"
         and not blob(scope.row.PublicKey), "prefab_awake_wrong_member_scope")
    _, definition, assembly = md.resolve_ref(tables,member.Class.row)
    need(assembly=="UnityEngine.CoreModule" and type_name(definition)=="UnityEngine.Component"
         and sum(str(e.row.Name)=="GetComponent" and blob(e.row.Signature).hex()=="3001001e00"
                 and not e.row.Flags.mdStatic for e in definition.MethodList)==1,
         "prefab_awake_wrong_member_definition")
    need(isinstance(site,dict) and site.get("rid")==COMPONENT_GET&0xffffff
         and site.get("scope_public_key_token")=="" and site.get("instantiation_hex")==inst.hex()
         and aot.unity_component_type(site,types)==target, "prefab_awake_not_canonical")


def fixture_source(plan):
    (parents, activity, kinds, layers, poses, components), motor, controller = prefab_roles(plan)

    def row(vals):
        return "{"+",".join(f"{n:#010x}u" for n in vals)+"}"

    comp_rows = [(owner, MOTOR if i==motor else CONTROLLER if i==controller else tag,
                  8 if i==motor else 4) for i,(owner,tag) in enumerate(components)]
    return f"""
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
static _Alignas(8) unsigned char arena[8192];
static const uint32_t parent[]={row(parents)}, active[]={row(activity)}, kind[]={row(kinds)}, layer[]={row(layers)};
static const CupTransformPoseWords pose[] = {{ {','.join("{"+",".join(row(x) for x in p)+"}" for p in poses)} }};
static const uint32_t entry[][3] = {{ {','.join(row(x) for x in comp_rows)} }};
static CupPrefabOwnerBoot owner[{len(parents)}];
static CupPrefabComponentBoot component[{len(components)}];
extern void cup_aot_06003cdf(unsigned char *);
int main(void) {{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    for (unsigned i=0;i<{len(parents)};i++) {{
        owner[i].owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
        owner[i].transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
        owner[i].parent_owner_index=parent[i]; owner[i].active_self=active[i];
        owner[i].transform_kind=kind[i]; owner[i].layer=layer[i]; owner[i].authored_local_pose=&pose[i];
    }}
    for (unsigned i=0;i<{len(components)};i++) {{
        component[i].owner_index=entry[i][0];
        component[i].component=entry[i][1]==CUP_NATIVE_TRANSFORM ? owner[entry[i][0]].transform
                                  : cup_rt_new(entry[i][1],entry[i][2]);
    }}
    if (!cup_u_register_prefab_structure(owner,{len(parents)},component,{len(components)})) return 2;
    unsigned char *m=component[{motor}].component, *c=component[{controller}].component, *actual=0;
    if (!cup_u_read_component_gameobject(m,&actual) || actual!=owner[0].owner ||
        !cup_u_read_component_gameobject(c,&actual) || actual!=owner[0].owner) return 3;
    cup_aot_06003cdf(m);
    const uint32_t *prefix=(const uint32_t *)m;
    if (prefix[0]!=(uint32_t)(uintptr_t)c || prefix[1]!=(uint32_t)(uintptr_t)c) return 4;
    if (!cup_u_finalize_destroy(c)) return 5;
    cup_aot_06003cdf(m);
    return prefix[0] || prefix[1] ? 6 : 0;
}}
"""


def verify_elf(elf):
    from elftools.elf.elffile import ELFFile
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
    from unicorn.arm_const import (UC_CPU_ARM_11MPCORE, UC_ARM_REG_LR, UC_ARM_REG_SP,
                                  UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_FPEXC)
    uc = Uc(UC_ARCH_ARM,UC_MODE_ARM)
    uc.ctl_set_cpu_model(UC_CPU_ARM_11MPCORE)
    uc.reg_write(UC_ARM_REG_FPEXC,1<<30)
    with elf.open("rb") as f:
        obj = ELFFile(f)
        need(obj.header.e_machine=="EM_ARM" and obj.little_endian, "prefab_awake_wrong_elf")
        segments = tuple(obj.iter_segments(type="PT_LOAD"))
        lo = min(s["p_vaddr"] for s in segments)&~4095
        hi = (max(s["p_vaddr"]+s["p_memsz"] for s in segments)+4095)&~4095
        need(0<=lo<hi<=0x400000, "prefab_awake_wrong_elf_range")
        uc.mem_map(lo,hi-lo)
        for s in segments:
            if s["p_filesz"]:
                uc.mem_write(s["p_vaddr"],s.data())
        pc = obj.header.e_entry
    stop=0x400000
    uc.mem_map(stop,0x8000)
    uc.reg_write(UC_ARM_REG_SP,stop+0x8000)
    uc.reg_write(UC_ARM_REG_LR,stop)
    uc.emu_start(pc,stop,count=5000000)
    need(uc.reg_read(UC_ARM_REG_PC)==stop and uc.reg_read(UC_ARM_REG_R0)==0,
         "prefab_awake_execution_failed")


def check_player_prefab_awake(plan, original_game_dll, canonical_audit_dir, compiler):
    """Verify original base Awake only; no constructors, scheduler or serialized field writes."""
    native = Path(__file__).with_name("native").resolve()
    folder = Path(canonical_audit_dir)
    code = fixture_source(plan)
    methods = aot.read_methods(folder/"CUPHEAD-MANAGED-METHODS.jsonl",GAME)
    index = json.loads((folder/"CUPHEAD-MANAGED-TYPE-INDEX.json").read_text(encoding="utf-8"))
    fields, types, prefixes, root, _ = plan_component(index,methods)
    need(root==AWAKE, "prefab_awake_wrong_root")
    md = Metadata(Path(original_game_dll))
    try:
        raw_assembly_proof(md,methods,fields,types,prefixes)
    finally:
        md.close()
    source=aot.emit_c(methods,[root],fields,ref_types=types,base_prefixes=prefixes,
                      arena_ref_writes=True,unity_registry=True)
    with tempfile.TemporaryDirectory(prefix="cuphead-prefab-awake-") as temp:
        work=Path(temp)
        c,obj,ld,elf=(work/n for n in ("fixture.c","managed.o","entry.ld","fixture.elf"))
        c.write_text(code,encoding="ascii")
        ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
        cc=shlex.split(compiler)
        built=subprocess.run([sys.executable,"-c",
                              "import sys; from tools.cuphead_builder.cuphead_arm11_aot import compile_object;"
                              "compile_object(sys.stdin.read(),sys.argv[1],sys.argv[2:])",str(obj),*cc],
                             input=source,text=True,capture_output=True,timeout=90)
        need(built.returncode==0,"prefab_awake_managed_compile_failed")
        linked=subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                               "-nostdlib","-fno-builtin","-O2","-Wall","-Wextra","-Werror",
                               f"-Wl,-e,main,-T,{ld}","-I",str(native),str(c),str(obj),
                               str(native/"cuphead_unity_objects.c"),str(native/"cuphead_object_arena.c"),
                               "-o",str(elf)],capture_output=True,timeout=90)
        need(linked.returncode==0,"prefab_awake_native_link_failed")
        verify_elf(elf)
    return {"verified_original_prefab_base_awake_arm11":1, "covers_runtime_instantiation":False,
            "covers_reference_materialization":False, "covers_unity_lifecycle":False}


def read_private_plan(path):
    # The producer is the verified graph step on this same runner. Do not
    # expose identifiers, pointers or compiler output from the private file.
    need(0 < path.stat().st_size <= 2*1024*1024, "prefab_awake_invalid_plan_size")
    data = json.loads(path.read_text(encoding="utf-8"))
    need(isinstance(data,dict) and data.get("schema")==1 and isinstance(data.get("plan"),dict),
         "prefab_awake_invalid_plan_schema")
    plan = data["plan"]

    def identity(row):
        need(isinstance(row,list) and len(row)==3 and type(row[0]) is str and
             type(row[1]) is int and row[1]!=0 and type(row[2]) is str,
             "prefab_awake_invalid_private_identity")
        return tuple(row)

    plan["source_controller"]=identity(plan["source_controller"])
    for owner in plan["owners"]:
        owner["owner"]=identity(owner["owner"])
        owner["transform"]=identity(owner["transform"])
        if owner["parent_transform"] is not None:
            owner["parent_transform"]=identity(owner["parent_transform"])
        for axis in ("m_LocalPosition","m_LocalRotation","m_LocalScale"):
            owner["local_pose_words"][axis]=tuple(owner["local_pose_words"][axis])
        for component in owner["components"]:
            component["identity"]=identity(component["identity"])
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private_plan",type=Path)
    parser.add_argument("canonical_audit",type=Path)
    parser.add_argument("original_game_assembly",type=Path)
    parser.add_argument("--cc",required=True)
    args=parser.parse_args()
    try:
        plan=read_private_plan(args.private_plan)
        proof=check_player_prefab_awake(plan,args.original_game_assembly,args.canonical_audit,args.cc)
    except Exception as exc:
        reason=str(exc) if isinstance(exc,PlayerTemplateNativeError) else type(exc).__name__
        print(f"Original prefab Awake unverified: {reason}")
        return 1
    print(json.dumps(proof,sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
