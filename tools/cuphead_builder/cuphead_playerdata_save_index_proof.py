"""Prove original PlayerData index storage and IL ordering (no save access)."""
from hashlib import sha256
from pathlib import Path

try:
    from .cuphead_arm11_aot import read_methods
    from .cuphead_collision_layout import Metadata, blob, identity, rows, table_name, type_name
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from .cuphead_player_find_binding import checked_method
except ImportError:
    from cuphead_arm11_aot import read_methods
    from cuphead_collision_layout import Metadata, blob, identity, rows, table_name, type_name
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from cuphead_player_find_binding import checked_method

GAME, CORE = "Assembly-CSharp.dll", "UnityEngine.CoreModule.dll"
OWNER, INDEX, KEYS = 0x0200040b, 0x040017bb, 0x040017b7
GETTER, SETTER, KEY_GETTER, CCTOR = 0x06000e83, 0x06000e84, 0x06000e90, 0x06000edc
DATA, LOAD_DIALOGUE = 0x06000e87, 0x06000e8c
CLAMP_MEMBER, CLAMP_DEF, STRING_REF = 0x0a0001f9, 0x060009d1, 0x0100008b
CLAMP_SIG = "000308080808"
KEY_OFFSETS = (0x94359, 0x94361, 0x94369)
KEY_TOKENS = (0x7001d4c2, 0x7001d4fe, 0x7001d53a)
KEY_DIGESTS = (
    "76521436e74f8878c6a157c26b5406159e94e31f2542366f3e4b8af13c2ea4f6",
    "315ad99f0a8e45e773148f7c1e73699e4854054362022829fd3ab22d985acc3d",
    "963eddfa7d7183ac5fc20bfc53d86b97c16d003c2d553114eeb0c531ae391331",
)
CCTOR_DIGEST = "736318b93f50875a3e538ff0f29ad434b8e7ae56fcd0a1bef2c887caeafb580c"
WINDOW = (
    "ldc.i4.3 newarr dup ldc.i4.0 ldstr stelem.ref dup ldc.i4.1 ldstr stelem.ref "
    "dup ldc.i4.2 ldstr stelem.ref stsfld"
).split()
CLAMP_OPS = (
    "nop ldarg.0 ldarg.1 bge ldarg.1 starg.s br ldarg.0 ldarg.2 ble ldarg.2 starg.s "
    "ldarg.0 stloc.0 br ldloc.0 ret"
)


class SaveIndexProofError(ValueError):
    """Use only fixed labels; never log canonical text or linked file paths."""


def need(test, reason):
    if not test:
        raise SaveIndexProofError(reason)


def row(tables, table, tok):
    members=rows(tables,table)
    rid=tok&0xffffff
    need(0<rid<=len(members),"save_index_token_missing")
    return members[rid-1]


def token(ins):
    return getattr(ins.operand,"value",None)


def verify_shape(instructions, names, operands, reason):
    need([i.opcode.name for i in instructions]==names.split(),reason)
    for at, val in operands.items():
        need(token(instructions[at])==val,reason)


def body(pe, record, method, assembly, name, sig, locals_sig=""):
    need(record.get("assembly")==assembly and record.get("name")==name
         and record.get("signature_hex")==sig and record.get("local_signature_hex")==locals_sig
         and record.get("rva")==int(method.Rva) and record.get("body_status")=="decoded"
         and record.get("exception_handlers")==[],"save_index_canonical_metadata_mismatch")
    decoded=CilMethodBody(_DnfileMethodBodyReader(pe,method))
    local=decoded.local_var_sig_tok
    if locals_sig:
        need(local is not None and local.table==0x11
             and blob(row(pe.net.mdtables,"StandAloneSig",local.value).Signature).hex()==locals_sig,
             "save_index_original_locals_mismatch")
    else:
        need(not local,"save_index_unexpected_original_locals")
    canonical=record.get("instructions") or []
    raw=decoded.instructions
    need(not decoded.exception_handlers and len(raw)==len(canonical) and len(raw)>0,
         "save_index_original_body_size_mismatch")
    for ins, audit in zip(raw,canonical):
        need(ins.opcode.name==audit.get("opcode") and int(ins.offset)==audit.get("offset")
             and ins.get_bytes().hex()==audit.get("bytes")
             and (type(ins.operand) is not int or ins.operand==audit.get("operand")),
             "save_index_original_body_mismatch")
    return raw


def storage_fields(tables, owner):
    for tok,name,sig,readonly in ((INDEX,"_CurrentSaveFileIndex","0608",False),
                                  (KEYS,"SAVE_FILE_KEYS","061d0e",True)):
        f=row(tables,"Field",tok)
        need(any(e.row is f for e in owner.FieldList) and str(f.Name)==name
             and blob(f.Signature).hex()==sig and f.Flags.fdStatic and f.Flags.fdPrivate
             and f.Flags.fdInitOnly==readonly and not f.Flags.fdLiteral and not f.Flags.fdHasFieldRVA,
             "save_index_original_field_mismatch")


def verify_accesses(getter,setter,data,key_getter):
    verify_shape(getter,"ldsfld ldc.i4.0 ldsfld ldlen conv.i4 ldc.i4.1 sub call ret",
                 {0:INDEX,2:KEYS,7:CLAMP_MEMBER},"save_index_getter_changed")
    need(getter[0].offset==0x925b4,"save_index_getter_site_changed")
    verify_shape(setter,"ldarg.0 ldc.i4.0 ldsfld ldlen conv.i4 ldc.i4.1 sub call stsfld call callvirt ret",
                 {2:KEYS,7:CLAMP_MEMBER,8:INDEX,9:DATA,10:LOAD_DIALOGUE},"save_index_setter_order_changed")
    verify_shape(data,"call call ret",{0:GETTER,1:0x06000e88},"save_index_reload_scope_changed")
    verify_shape(key_getter,"ldsfld ldarg.0 ldelem.ref ret",{0:KEYS},"save_index_key_accessor_changed")


def verify_initializer(cctor, resolve_literal, key_digests=KEY_DIGESTS):
    slots={i.offset:n for n,i in enumerate(cctor)}
    begin=slots.get(0x94351)
    need(begin is not None and len(slots)==len(cctor),"save_index_key_initializer_missing")
    subset=cctor[begin:begin+len(WINDOW)]
    verify_shape(subset," ".join(WINDOW),{1:STRING_REF,4:KEY_TOKENS[0],8:KEY_TOKENS[1],
                                        12:KEY_TOKENS[2],14:KEYS},"save_index_key_initializer_changed")
    need(tuple(subset[i].offset for i in (4,8,12))==KEY_OFFSETS,"save_index_key_literal_sites_changed")
    for at, rid, expected in zip(KEY_OFFSETS,KEY_TOKENS,key_digests):
        value=resolve_literal(at,rid)
        need(isinstance(value,str) and sha256(value.encode("utf-16-le")).hexdigest()==expected,
             "save_index_key_literal_changed")
    write=slots.get(0x943ab)
    need(write is not None and write>begin+len(WINDOW)
         and [i.offset for i in cctor if i.opcode.name=="stsfld" and token(i)==KEYS]==[subset[-1].offset]
         and [i.offset for i in cctor if i.opcode.name=="stsfld" and token(i)==INDEX]==[0x943ab],
         "save_index_cctor_write_order_changed")
    verify_shape(cctor[write-1:write+1],"ldc.i4.0 stsfld",{1:INDEX},"save_index_cctor_index_default_changed")


def verify_clamp(instructions):
    verify_shape(instructions,CLAMP_OPS,{},"save_index_clamp_body_changed")
    need(all(instructions[a].operand==instructions[b].offset for a,b in ((3,7),(6,12),(9,12),(14,15)))
         and all(getattr(instructions[n].operand,"index",None)==0 for n in (5,11)),
         "save_index_clamp_branch_changed")


def prove_save_index(md, tables, game, core):
    """Check exact save-index metadata from an already linked private audit."""
    pe=md.game
    assembly=rows(tables,"Assembly")
    need(len(assembly)==1 and str(assembly[0].Name)=="Assembly-CSharp","save_index_wrong_game_assembly")
    owner=row(tables,"TypeDef",OWNER)
    storage_fields(tables,owner)

    def original_body(tok,name,sig,static):
        method=checked_method(tables,OWNER,tok,"PlayerData",name,sig,static)
        return body(pe,game[tok],method,GAME,name,sig)

    getter=original_body(GETTER,"get_CurrentSaveFileIndex","000008",True)
    setter=original_body(SETTER,"set_CurrentSaveFileIndex","00010108",True)
    data=original_body(DATA,"get_Data","000012902c",True)
    key_getter=original_body(KEY_GETTER,"GetSaveFileKey","00010e08",True)
    checked_method(tables,OWNER,LOAD_DIALOGUE,"PlayerData","LoadDialogueVariables","200001",False)
    checked_method(tables,OWNER,0x06000e88,"PlayerData","GetDataForSlot","000112902c08",True)
    verify_accesses(getter,setter,data,key_getter)
    cctor=original_body(CCTOR,".cctor","000001",True)
    need(sha256(b"".join(i.get_bytes() for i in cctor)).hexdigest()==CCTOR_DIGEST,
         "save_index_original_cctor_body_changed")
    audit={i["offset"]:i for i in game[CCTOR]["instructions"]}

    def read_key(offset,string_token):
        item=pe.net.user_strings.get(string_token&0xffffff)
        source=getattr(item,"value",None)
        canonical=audit[offset].get("operand")
        need(isinstance(canonical,dict) and canonical.get("kind")=="string"
             and isinstance(source,str) and canonical.get("value")==source,
             "save_index_canonical_key_mismatch")
        return source

    string_ref=row(tables,"TypeRef",STRING_REF)
    scope=string_ref.ResolutionScope
    need(type_name(string_ref)=="System.String" and table_name(scope)=="AssemblyRef"
         and str(scope.row.Name)=="mscorlib" and identity(scope.row)[-1]==bytes.fromhex("b77a5c561934e089"),
         "save_index_string_scope_changed")
    dll=md.directory/"mscorlib.dll"
    need(dll.is_file() and not dll.is_symlink(),"save_index_linked_mscorlib_missing")
    clr=md.load(dll).net.mdtables
    assemblies=rows(clr,"Assembly")
    need(len(assemblies)==1 and identity(assemblies[0])==identity(scope.row)
         and sum(type_name(t)=="System.String" for t in rows(clr,"TypeDef"))==1,
         "save_index_string_scope_changed")
    verify_initializer(cctor,read_key)

    member=row(tables,"MemberRef",CLAMP_MEMBER)
    need(str(member.Name)=="Clamp" and blob(member.Signature).hex()==CLAMP_SIG
         and table_name(member.Class)=="TypeRef" and type_name(member.Class.row)=="UnityEngine.Mathf",
         "save_index_clamp_member_changed")
    core_tables,mathf,module=md.resolve_ref(tables,member.Class.row)
    clamp=row(core_tables,"MethodDef",CLAMP_DEF)
    need(module=="UnityEngine.CoreModule" and str(clamp.Name)=="Clamp" and clamp.Flags.mdStatic
         and blob(clamp.Signature).hex()==CLAMP_SIG and any(e.row is clamp for e in mathf.MethodList),
         "save_index_linked_clamp_changed")
    core_pe=md.load(md.directory/CORE)
    verify_clamp(body(core_pe,core[CLAMP_DEF],clamp,CORE,"Clamp",CLAMP_SIG,"070108"))
    return {"getter":GETTER,"setter":SETTER,"cctor":CCTOR,"index_field":INDEX,
            "keys_field":KEYS,"clamp_member":CLAMP_MEMBER,"key_count":len(KEY_TOKENS)}


def prove_original_playerdata_save_index(original, canonical_audit_dir):
    """Authenticate compile-only index operations, not cctor/backend execution."""
    log=Path(canonical_audit_dir)/"CUPHEAD-MANAGED-METHODS.jsonl"
    md=None
    try:
        game,core=(read_methods(log,label) for label in (GAME,CORE))
        original=Path(original)
        need(original.name==GAME and original.is_file() and not original.is_symlink(),
             "save_index_invalid_original")
        md=Metadata(original)
        pe=md.game
        tables=pe.net.mdtables
        return prove_save_index(md,tables,game,core)
    except SaveIndexProofError:
        raise
    except Exception:
        raise SaveIndexProofError("save_index_original_metadata_unavailable") from None
    finally:
        if md is not None:
            md.close()
