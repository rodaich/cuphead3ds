"""Verified Root Pack routing from original CLR selection to Unity BuildSettings.

The receipt is a build-time provider for the original destination call, not a
SceneManager implementation, fabricated map activation, or a level-file jump.
"""
import argparse
from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath

try:
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata, blob, identity, rows, table_name, type_name
    from .cuphead_playerdata_save_index_proof import body, row, token
    from .cuphead_player_find_binding import checked_method
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_stage_index import create_index
    from .cuphead_player_template_native import PlayerTemplateNativeError, run_private_arm11
except ImportError:
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata, blob, identity, rows, table_name, type_name
    from cuphead_playerdata_save_index_proof import body, row, token
    from cuphead_player_find_binding import checked_method
    from cuphead_playerdata_layout import signed_mscorlib
    from cuphead_stage_index import create_index
    from cuphead_player_template_native import PlayerTemplateNativeError, run_private_arm11

GAME="Assembly-CSharp.dll"
METHODS={
    0x0600375a:(0x0200093d,"MapLevelLoader","Activate","20010112a5d8","07010e","ae7503f9d00e8a7711773ce9f187b378c608b56ed0292bea7d719d09ab6f7292"),
    0x0600375b:(0x0200093d,"MapLevelLoader","OnLoadLevel","200001","0701118ee8","ba7efaaebb418625424d80b44f0c03c5ea47f30a4d030fd4eb3d63aeaf5ab1dd"),
    0x06004426:(0x02000afc,"SceneLoader","LoadLevel","000401118bb811abfc11ac0012abf4","","4042b83232312e131b707064f5cb4d9bc72111c34fbc7456e99c91ad22744d8d"),
    0x06000005:(0x02000004,"LevelProperties","GetLevelScene","00010e118bb8","","fca813255aeaddd92a7e0e85e2a1e6ff9c1d014e51d0e27193529fcb55260c6a"),
    0x0600084f:(0x020002ed,"VeggiesLevel","get_CurrentLevel","2000118bb8","","697040b4ae781c7de1f7d4420230bf4cfa01f15813c569f282fc72c2c9a535ca"),
    0x06000850:(0x020002ed,"VeggiesLevel","get_CurrentScene","2000118be0","","8e55a16a869388bb3b2841e4d91a0668f31323ccdc709d3ba6d3475f1ae16c26"),
    0x06004424:(0x02000afc,"SceneLoader","LoadScene","0005010e11abfc11abfc11ac0012abf4","0701118be0","62ff0c0513726047770212d719139e6a38707197c026b370371da7726a73a732"),
    0x06004425:(0x02000afc,"SceneLoader","LoadScene","000501118be011abfc11abfc11ac0012abf4","","b4966c5ba629b345b8d6b4d8309ec39ec4f8a829de9a0d82b00bc4faf3172134"),
    0x0600443d:(0x02000afc,"SceneLoader","load","200001","0703118be0118be0118ee8","8e42dc80c0ef6ec72e4e4746c5e65169f29b3c2ec492549a2ee34156d53e9e3c"),
    0x06004444:(0x02000afc,"SceneLoader","loop_cr","20001251","070112c0005700","caf31f560762b2d714ab8869ccd84fcf04e564dc0a81d6ca5bce6c0a947417b3"),
    0x06008652:(0x020015c0,"<loop_cr>c__Iterator0","MoveNext","200002","070209118be0","2e85004127d0afce98264044463c089838be9aee0f9023d0d83931eddb183637"),
    0x06004445:(0x02000afc,"SceneLoader","load_cr","20001251","070112c0005704","3247984ae7e91968f56b6466a6929e809eb55a951874a576f05f12485c00126f"),
    0x06008658:(0x020015c1,"<load_cr>c__Iterator1","MoveNext","200002","070709118be00e118be0118be0118be0118be0","a73f6dc71faedc06478838471ebfde86ecaa2492b226e96af738d739336a4831"),
}
ASYNC_MEMBER=0x0a000b4d


SAFE_LABELS=frozenset({
    "scene_handoff_ambiguous_buildsettings_destination",
    "scene_handoff_bad_native_words",
    "scene_handoff_missing_buildsettings_payload",
    "scene_handoff_missing_linked_async_overload",
    "scene_handoff_missing_linked_coroutine",
    "scene_handoff_missing_linked_engine_method",
    "scene_handoff_original_method_changed",
    "scene_handoff_scene_enum_metadata",
    "scene_handoff_unverified_arm_name",
    "scene_handoff_unverified_engine_module",
    "scene_handoff_unverified_lookup_branch",
    "scene_handoff_wrong_engine_call",
    "scene_handoff_wrong_engine_module",
    "scene_handoff_wrong_enum_parse_specialization",
    "scene_handoff_wrong_i4_literal",
    "scene_handoff_wrong_map_member",
    "scene_handoff_wrong_original_callsite",
    "scene_handoff_wrong_original_destination",
    "scene_handoff_wrong_scene_enum",
    "scene_handoff_wrong_scene_enum_field",
    "scene_handoff_wrong_scene_enum_literal",
    "scene_handoff_wrong_scene_enum_name",
}) | frozenset(f"scene_handoff_method_{i}_{p}"
    for i in range(1,len(METHODS)+1) for p in ("identity","body","digest"))
SAFE_ARM_LABELS=frozenset({
    "private_player_arm11_compile_failed","private_player_arm11_compile_unavailable",
    "private_player_arm11_invalid_elf","private_player_arm11_execution_failed",
})

class SceneHandoffError(ValueError):
    """Only fixed stage labels should be exposed."""


def need(test, why):
    if not test:
        raise SceneHandoffError(why)


@dataclass(frozen=True)
class SceneHandoff:
    scene_name: str = field(repr=False)
    level_enum: int
    scene_enum: int
    build_index: int
    payload_file: str = field(repr=False)


def scene_destination(index,name,level,scene):
    # Unity's string overload can accept a name rather than a full path.
    # Reject ambiguous spelling/case rather than assuming which Unity picks.
    rows_=[r for r in index["scenes"] if PurePosixPath(r["scene_path"]).stem.casefold()==name.casefold()]
    need(len(rows_)==1 and PurePosixPath(rows_[0]["scene_path"]).stem==name,
         "scene_handoff_ambiguous_buildsettings_destination")
    entry=rows_[0]
    n=entry["build_index"]
    need(type(n) is int and n>=0 and entry["serialized_level"]==f"level{n}",
         "scene_handoff_missing_buildsettings_payload")
    return SceneHandoff(name,level,scene,n,entry["serialized_level"])


def literal_i4(ins):
    op=ins.opcode.name
    if op in ("ldc.i4", "ldc.i4.s"):
        return ins.operand
    vals={"ldc.i4.m1":-1,**{f"ldc.i4.{k}":k for k in range(9)}}
    need(op in vals,"scene_handoff_wrong_i4_literal")
    return vals[op]


def entry_at(code,offset,op,operand=None):
    hits=[i for i in code if i.offset==offset]
    need(len(hits)==1 and hits[0].opcode.name==op and (operand is None or token(hits[0])==operand),
         "scene_handoff_wrong_original_callsite")
    return hits[0]


def enum_scene(md,tables,name,value):
    cls=row(tables,"TypeDef",0x020002f8)
    need(type_name(cls)=="Scenes" and table_name(cls.Extends)=="TypeRef"
         and type_name(cls.Extends.row)=="System.Enum","scene_handoff_wrong_scene_enum")
    signed_mscorlib(md,cls.Extends.row,"System.Enum")
    fields=[e.row for e in cls.FieldList if str(e.row.Name).casefold()==name.casefold()]
    need(len(fields)==1 and str(fields[0].Name)==name,"scene_handoff_wrong_scene_enum_name")
    f=fields[0]
    need(f.Flags.fdStatic and f.Flags.fdLiteral and f.Flags.fdHasDefault
         and blob(f.Signature).hex()=="06118be0","scene_handoff_wrong_scene_enum_field")
    vals=[x for x in rows(tables,"Constant") if table_name(x.Parent)=="Field" and x.Parent.row is f]
    need(len(vals)==1 and vals[0].Type==8 and vals[0].Padding==0
         and blob(vals[0].Value)==value.to_bytes(4,"little",signed=True),
         "scene_handoff_wrong_scene_enum_literal")


def bind_core_method(md,tables,member_id,cls_name,method,sig):
    member=row(tables,"MemberRef",member_id)
    need(table_name(member.Class)=="TypeRef" and type_name(member.Class.row)==cls_name
         and str(member.Name)==method and blob(member.Signature).hex()==sig,
         "scene_handoff_wrong_engine_call")
    scope=member.Class.row.ResolutionScope
    linked_path=md.directory/"UnityEngine.CoreModule.dll"
    need(table_name(scope)=="AssemblyRef" and linked_path.is_file() and not linked_path.is_symlink(),
         "scene_handoff_unverified_engine_module")
    linked=md.load(linked_path).net.mdtables
    asm=rows(linked,"Assembly")
    need(len(asm)==1 and identity(asm[0])==identity(scope.row)
         and str(asm[0].Name)=="UnityEngine.CoreModule","scene_handoff_wrong_engine_module")
    types=[r for r in rows(linked,"TypeDef") if type_name(r)==cls_name]
    need(len(types)==1,"scene_handoff_wrong_engine_call")
    # MemberRef and linked method signatures use distinct module row indices.
    # Match the exact overload argument/return shapes in the linked module.
    methods=[e.row for e in types[0].MethodList if str(e.row.Name)==method]
    need(bool(methods),"scene_handoff_missing_linked_engine_method")
    if method=="LoadSceneAsync":
        def exact_linked(m):
            s=blob(m.Signature)
            if len(s)<5 or s[:3]!=b"\x00\x01\x12" or s[-1:]!=b"\x0e" or not m.Flags.mdStatic:
                return False
            b=s[3:-1]
            if len(b)==1 and b[0]<128: coded=b[0]
            elif len(b)==2 and b[0]&0xc0==0x80: coded=((b[0]&0x3f)<<8)|b[1]
            else: return False
            return coded&3==0 and type_name(row(linked,"TypeDef",coded>>2))=="UnityEngine.AsyncOperation"
        need(sum(exact_linked(m) for m in methods)==1,"scene_handoff_missing_linked_async_overload")
    elif method=="StartCoroutine":
        need(sum(not m.Flags.mdStatic and blob(m.Signature).hex()=="2001126c1280c9" for m in methods)==1,
             "scene_handoff_missing_linked_coroutine")


def prove(md,audit,index):
    pe=md.game
    tables=pe.net.mdtables
    code={}
    for ordinal,(mid,(owner,typ,name,sig,loc,digest)) in enumerate(METHODS.items(),1):
        phase="identity"
        try:
            exact=checked_method(tables,owner,mid,typ,name,sig,sig[:2]=="00")
            phase="body"
            method=body(pe,audit[mid],exact,GAME,name,sig,loc)
            phase="digest"
            need(sha256(b"".join(i.get_bytes() for i in method)).hexdigest()==digest,
                 "scene_handoff_original_method_changed")
        except Exception:
            # Emit only the ordinal in the fixed source table, never names,
            # signatures, input diagnostics, GIL output, or authored data.
            raise SceneHandoffError(f"scene_handoff_method_{ordinal}_{phase}") from None
        code[mid]=method
    level_value=literal_i4(code[0x0600084f][0])
    scene_value=literal_i4(code[0x06000850][0])

    mapcode=code[0x0600375b]
    field=row(tables,"Field",0x04003f73)
    owner=row(tables,"TypeDef",0x0200093d)
    need(any(e.row is field for e in owner.FieldList) and str(field.Name)=="level"
         and blob(field.Signature).hex()=="06118bb8" and not field.Flags.fdStatic,
         "scene_handoff_wrong_map_member")
    entry_at(mapcode,0x1fbbf2,"ldfld",0x04003f73)
    entry_at(mapcode,0x1fbbfa,"call",0x06004426)
    for offset in (0x1fba1f,0x1fbac8,0x1fbb72):
        entry_at(code[0x0600375a],offset,"ldftn",0x0600375b)
    entry_at(code[0x06004426],0x23f398,"call",0x0600441c)
    entry_at(code[0x06004426],0x23f39e,"call",0x06000005)
    entry_at(code[0x06004426],0x23f3a7,"call",0x06004424)
    lookup=code[0x06000005]
    need(lookup[0].opcode.name=="ldarg.0" and lookup[1].opcode.name=="switch"
         and 0<=level_value<len(lookup[1].operand),"scene_handoff_unverified_lookup_branch")
    target=lookup[1].operand[level_value]
    orig=entry_at(lookup,target,"ldstr")
    entry_at(lookup,target+len(orig.get_bytes()),"ret")
    item=pe.net.user_strings.get(token(orig)&0xffffff)
    name=item.value
    need(isinstance(name,str) and name=="scene_level_veggies","scene_handoff_wrong_original_destination")
    try:
        enum_scene(md,tables,name,scene_value)
    except SceneHandoffError:
        raise
    except Exception:
        raise SceneHandoffError("scene_handoff_scene_enum_metadata") from None

    entry_at(code[0x06004424],0x23f309,"call",0x2b0002cb)
    spec=row(tables,"MethodSpec",0x2b0002cb)
    need(blob(spec.Instantiation).hex()=="0a01118be0"
         and table_name(spec.Method)=="MethodDef" and spec.Method.row is
         checked_method(tables,0x02000391,0x06000b04,"EnumUtils","TryParse","100102020e101e00",True),
         "scene_handoff_wrong_enum_parse_specialization")
    entry_at(code[0x06004424],0x23f31a,"call",0x06004425)
    entry_at(code[0x06004425],0x23f390,"callvirt",0x0600443d)
    entry_at(code[0x0600443d],0x23f9e8,"call",0x06004444)
    entry_at(code[0x0600443d],0x23f9ed,"call",0x0a00016c)
    entry_at(code[0x06004444],0x23fa88,"newobj",0x06008651)
    entry_at(code[0x06008652],0x23fd4f,"call",0x06004445)
    entry_at(code[0x06008652],0x23fd54,"call",0x0a00016c)
    entry_at(code[0x06004445],0x23faa4,"newobj",0x06008657)
    entry_at(code[0x06008658],0x240094,"call",ASYNC_MEMBER)
    entry_at(code[0x06008658],0x24021d,"call",0x0600441d)
    entry_at(code[0x06008658],0x240222,"call",ASYNC_MEMBER)
    bind_core_method(md,tables,0x0a00016c,"UnityEngine.MonoBehaviour","StartCoroutine","200112451251")
    bind_core_method(md,tables,ASYNC_MEMBER,"UnityEngine.SceneManagement.SceneManager","LoadSceneAsync","00011283c50e")
    return scene_destination(index,name,level_value,scene_value)


def arm11_witness(receipt, compiler):
    name=receipt.scene_name
    need(name.isascii() and 0<len(name)<=255 and all(c.isalnum() or c=="_" for c in name),
         "scene_handoff_unverified_arm_name")
    ints=(receipt.level_enum,receipt.scene_enum,receipt.build_index)
    need(all(type(x) is int and 0<=x<2**32 for x in ints),"scene_handoff_bad_native_words")
    source=r"""
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
#include "cuphead_scene_handoff.h"

static _Alignas(8) unsigned char arena[4096];
static const uint16_t expected[]={ @name@ };
static const CupVerifiedSceneHandoff route={@words@,expected,sizeof expected/sizeof expected[0]};
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *name=cup_rt_intern_string(expected,route.name_units);
    unsigned char *altered=cup_rt_intern_string(expected,route.name_units-1);
    uint32_t value=UINT32_MAX;
    if (!name || !altered || cup_u_resolve_original_scene_destination(&route,0x240094u,
        route.level_enum,route.scene_enum,name,&value) || value!=UINT32_MAX
        || cup_u_resolve_original_scene_destination(&route,0x240222u,
        route.level_enum+1,route.scene_enum,name,&value) || value!=UINT32_MAX
        || cup_u_resolve_original_scene_destination(&route,0x240222u,
        route.level_enum,route.scene_enum,altered,&value) || value!=UINT32_MAX
        || !cup_u_resolve_original_scene_destination(&route,0x240222u,
        route.level_enum,route.scene_enum,name,&value) || value!=route.build_index) return 2;
    return 0;
}
""".replace("@name@",",".join(str(ord(c)) for c in name)).replace("@words@",",".join(str(x) for x in ints))
    run_private_arm11(source,compiler,extra_sources=("cuphead_scene_handoff.c","cuphead_managed_string.c"))


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installation",type=Path)
    parser.add_argument("methods",type=Path)
    parser.add_argument("game_dll",type=Path)
    parser.add_argument("--cc",help="run the exact scene identity witness in ARM11")
    args=parser.parse_args(argv)
    step="raw_input"
    try:
        md=Metadata(args.game_dll)
        try:
            step="audit"
            audit=read_methods(args.methods,GAME)
            step="buildsettings"
            data=create_index(args.installation)
            step="managed_and_engine_proof"
            r=prove(md,audit,data)
        finally:
            md.close()
        if args.cc:
            step="arm11_witness"
            arm11_witness(r,args.cc)
    except Exception as exc:
        reason=str(exc) if isinstance(exc,SceneHandoffError) else None
        if reason is not None and reason not in SAFE_LABELS:
            reason=None
        if step=="arm11_witness" and type(exc) is PlayerTemplateNativeError and str(exc) in SAFE_ARM_LABELS:
            reason=str(exc)
        print(json.dumps({"status":"original_root_pack_handoff_unverified","phase":step,
                          **({"reason":reason} if reason else {})},sort_keys=True))
        return 1
    print(json.dumps({"status":"verified_original_root_pack_handoff",
                      "build_index":r.build_index,"verified_clr_methods":len(METHODS),
                      "covers_arm11_identity_resolution":bool(args.cc),
                      "covers_map_prefab_activation":False,"covers_scene_loading":False},sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
