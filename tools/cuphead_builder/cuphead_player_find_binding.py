"""Prove the original CreatePlayers FindObjectsOfType closure; no engine results synthesized."""
import argparse
from pathlib import Path

try:
    from . import cuphead_arm11_aot as aot
    from .cuphead_collision_layout import Metadata, rows, blob, table_name, type_name, identity
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
except ImportError:
    import cuphead_arm11_aot as aot
    from cuphead_collision_layout import Metadata, rows, blob, table_name, type_name, identity
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader

GAME, CORE = "Assembly-CSharp.dll", "UnityEngine.CoreModule.dll"
ROOT, WRAPPER, NATIVE, CONVERT = 0x060012c4, 0x06000fac, 0x06000f8e, 0x06000c6c
CONTROLLER, GAME_SPEC, CONVERT_SPEC = 0x020009d2, 0x2b0000b2, 0x2b000010
GAME_LOCALS, WRAPPER_LOCALS, CONVERT_LOCALS = "070612a7481d12a74808112111211121", "07011d1e00", "07031d1e001d1e0008"
FIND_SIGNATURE, CONVERT_SIGNATURE = "1001001d1e00", "1001011d1e001d12830c"
WRAPPER_OPS = ("nop","ldtoken","call","call","call","stloc.0","br","ldloc.0","ret")
CONVERT_OPS = ("nop","ldarg.0","brtrue","ldnull","stloc.0","br","ldarg.0","ldlen","conv.i4","newarr",
               "stloc.1","ldc.i4.0","stloc.2","br","ldloc.1","ldloc.2","ldarg.0","ldloc.2","ldelem.ref",
               "unbox.any","stelem","ldloc.2","ldc.i4.1","add","stloc.2","ldloc.2","ldloc.1","ldlen",
               "conv.i4","blt","ldloc.1","stloc.0","br","ldloc.0","ret")
GAME_PREFIX = ("ldarg.0","ldc.i4.1","call","call","stloc.1","ldc.i4.0","stloc.2","br",
               "ldloc.1","ldloc.2","ldelem.ref","stloc.0","ldloc.0","callvirt","call","ldloc.2",
               "ldc.i4.1","add","stloc.2","ldloc.2","ldloc.1","ldlen","conv.i4","blt")


class PlayerFindProofError(ValueError):
    pass


def need(test, reason):
    if not test:
        raise PlayerFindProofError(reason)


def get(table, token):
    rid = token & 0xffffff
    need(0 < rid <= len(table), "player_find_token_out_of_range")
    return table[rid-1]


def checked_method(tables, owner, token, typename, name, signature, static):
    cls = get(rows(tables,"TypeDef"),owner)
    method = get(rows(tables,"MethodDef"),token)
    need(type_name(cls)==typename and str(method.Name)==name and blob(method.Signature).hex()==signature
         and bool(method.Flags.mdStatic)==static and any(e.row is method for e in cls.MethodList),
         "player_find_wrong_method_identity")
    return method


def checked_body(pe, method, record, signature, name, scope, locals_hex, owners, keep_raw=False):
    need(record.get("assembly")==scope and record.get("name")==name and record.get("signature_hex")==signature
         and record.get("rva")==int(method.Rva) and record.get("body_status")=="decoded"
         and record.get("exception_handlers")==[] and record.get("local_signature_hex")==locals_hex,
         "player_find_canonical_record_mismatch")
    value=CilMethodBody(_DnfileMethodBodyReader(pe,method))
    sig=value.local_var_sig_tok
    need(not value.exception_handlers and sig is not None and sig.table==0x11
         and blob(get(rows(pe.net.mdtables,"StandAloneSig"),sig.value).Signature).hex()==locals_hex,
         "player_find_local_signature_mismatch")
    decoded=record.get("instructions") or []
    need(len(value.instructions)==len(decoded),"player_find_body_size_mismatch")
    for i,a in zip(value.instructions,decoded):
        need(i.opcode.name==a.get("opcode") and int(i.offset)==a.get("offset")
             and i.get_bytes().hex()==a.get("bytes"),"player_find_compiled_body_mismatch")
        if type(i.operand) is int:
            need(i.operand==a.get("operand"),"player_find_decoded_branch_or_constant_mismatch")
    for index,token in owners.items():
        need(getattr(value.instructions[index].operand,"value",None)==token,"player_find_raw_operand_mismatch")
    return (decoded,value.instructions) if keep_raw else decoded


def check_shapes(game, wrapper, convert):
    need(tuple(i["opcode"] for i in game[:len(GAME_PREFIX)])==GAME_PREFIX
         and game[7].get("operand")==game[19]["offset"] and game[23].get("operand")==game[8]["offset"],
         "player_find_original_array_consumer_changed")
    need(tuple(i["opcode"] for i in wrapper)==WRAPPER_OPS and wrapper[6].get("operand")==wrapper[7]["offset"],
         "player_find_generic_wrapper_changed")
    need(tuple(i["opcode"] for i in convert)==CONVERT_OPS
         and all(convert[a].get("operand")==convert[b]["offset"] for a,b in ((2,6),(5,33),(13,25),(29,14),(32,33))),
         "player_find_array_conversion_changed")


def array_sites(tables, clr_tables, raw, decoded):
    """Keep only exact original controller and Boolean array operation sites."""
    controller=set()
    byte=set()
    for ins,row in zip(raw,decoded):
        if ins.opcode.name!="newarr":
            continue
        tok=getattr(ins.operand,"value",None)
        need(type(tok) is int,"player_arrays_newarr_operand_unavailable")
        op=row.get("operand") or {}
        if tok==CONTROLLER:
            need((op.get("table"),op.get("rid"))==("TypeDef",CONTROLLER&0xffffff),
                 "player_arrays_controller_operand_mismatch")
            controller.add(int(ins.offset))
        else:
            need(tok>>24==1 and (op.get("table"),op.get("rid"))==("TypeRef",tok&0xffffff),
                 "player_arrays_newarr_typeref_unverified")
            ref=get(rows(tables,"TypeRef"),tok)
            scope=ref.ResolutionScope
            clr_asm=rows(clr_tables,"Assembly")
            need(type_name(ref)=="System.Boolean" and table_name(scope)=="AssemblyRef"
                 and str(scope.row.Name)=="mscorlib" and blob(scope.row.PublicKey).hex()=="b77a5c561934e089"
                 and len(clr_asm)==1 and identity(scope.row)==identity(clr_asm[0]),
                 "player_arrays_bool_scope_unverified")
            byte.add(int(ins.offset))
    need(bool(controller) and bool(byte),"player_arrays_original_allocations_missing")
    level=get(rows(tables,"TypeDef"),0x02000491)
    fields=[edge for edge in level.FieldList if str(edge.row.Name)=="players"]
    need(len(fields)==1 and not fields[0].row.Flags.fdStatic
         and blob(fields[0].row.Signature).hex()=="061d12a748",
         "player_arrays_exact_level_field_missing")
    recorded={name:tuple(int(ins.offset) for ins in raw if ins.opcode.name==name)
              for name in ("stelem.ref","stelem.i1","ldelem.i1","ldelem.u1")}
    return {"new_controller":tuple(sorted(controller)),"new_bool":tuple(sorted(byte)),
            "controller_field":fields[0].row_index,**recorded}


def chalice_array_accessors(pe, tables, methods, root_ops):
    """Authenticate both exact auto-property accessors and their Boolean[] field."""
    level=get(rows(tables,"TypeDef"),0x02000491)
    field=get(rows(tables,"Field"),0x04001c11)
    need(str(field.Name)=="<BlockChaliceCharm>k__BackingField" and not field.Flags.fdStatic
         and blob(field.Signature).hex()=="061d02" and any(e.row is field for e in level.FieldList),
         "player_arrays_wrong_original_chalice_field")
    for token,name,sig,opcodes,target in (
        (0x0600129d,"get_BlockChaliceCharm","20001d02",("ldarg.0","ldfld","ret"),1),
        (0x0600129e,"set_BlockChaliceCharm","2001011d02",("ldarg.0","ldarg.1","stfld","ret"),2),
    ):
        method=checked_method(tables,0x02000491,token,"Level",name,sig,False)
        need(not method.Flags.mdVirtual,"player_arrays_chalice_accessor_virtual")
        body=CilMethodBody(_DnfileMethodBodyReader(pe,method))
        audit=methods[token]
        inst=audit.get("instructions") or []
        need(not body.exception_handlers and not body.local_var_sig_tok
             and audit.get("assembly")==GAME and audit.get("name")==name
             and audit.get("declaring_type_token")=="0x02000491" and audit.get("signature_hex")==sig
             and audit.get("rva")==int(method.Rva)
             and tuple(i.opcode.name for i in body.instructions)==opcodes
             and len(body.instructions)==len(inst)
             and all(i.opcode.name==a.get("opcode") and int(i.offset)==a.get("offset")
                     and i.get_bytes().hex()==a.get("bytes") for i,a in zip(body.instructions,inst))
             and getattr(body.instructions[target].operand,"value",None)==0x04001c11,
             "player_arrays_chalice_accessor_body_changed")
        field_op=inst[target].get("operand") or {}
        need(field_op.get("table")=="Field" and field_op.get("rid")==0x1c11
             and field_op.get("declaring_type_token")=="0x02000491"
             and field_op.get("symbol")=="Level::<BlockChaliceCharm>k__BackingField"
             and any(i.opcode.name=="call" and getattr(i.operand,"value",None)==token for i in root_ops),
             "player_arrays_chalice_accessor_scope_missing")
    return {"field":0x1c11,"getter":0x0600129d,"setter":0x0600129e}


def multiplayer_branch(decoded):
    """Refuse another static field, a displaced load, or changed branch destinations."""
    at = [i for i, ins in enumerate(decoded) if ins.get("offset") == 0x4b79d]
    need(len(at) == 1 and at[0] + 4 < len(decoded), "player_multiplayer_site_missing")
    window = decoded[at[0]:at[0]+5]
    field, allow = (window[i].get("operand") or {} for i in (0,3))
    need(tuple(i.get("opcode") for i in window)==("ldsfld","brfalse","ldarg.0","ldfld","brfalse")
         and isinstance(field,dict) and isinstance(allow,dict)
         and (field.get("table"),field.get("rid"),field.get("declaring_type_token"),field.get("symbol"))
             == ("Field",0x48c2,"0x02000acb","PlayerManager::Multiplayer")
         and (allow.get("table"),allow.get("rid"),allow.get("declaring_type_token"),allow.get("symbol"))
             == ("Field",0x1bfb,"0x02000491","Level::allowMultiplayer")
         and window[1].get("operand")==window[4].get("operand")==0x4b8b1
         and any(i.get("offset")==0x4b8b1 for i in decoded), "player_multiplayer_branch_changed")
    return at[0]


def multiplayer_read(tables, raw, decoded):
    at = multiplayer_branch(decoded)
    need(getattr(raw[at].operand,"value",None)==0x040048c2
         and getattr(raw[at+3].operand,"value",None)==0x04001bfb,
         "player_multiplayer_raw_operand_changed")
    for owner_id, owner_name, field_id, name, static in (
        (0x02000acb,"PlayerManager",0x040048c2,"Multiplayer",True),
        (0x02000491,"Level",0x04001bfb,"allowMultiplayer",False),
    ):
        owner=get(rows(tables,"TypeDef"),owner_id)
        field=get(rows(tables,"Field"),field_id)
        need(type_name(owner)==owner_name and str(field.Name)==name
             and bool(field.Flags.fdStatic)==static and not field.Flags.fdLiteral
             and blob(field.Signature)==b"\x06\x02" and any(e.row is field for e in owner.FieldList),
             "player_multiplayer_wrong_boolean_field")
    return {"offset":0x4b79d,"field":0x040048c2,"solo_branch":0x4b8b1}


RAND_BOOL, RANDOM_RANGE_INTS = 0x06000aa3, 0x0a000172
RANDOM_CORE_RANGE, RANDOM_CORE_INTCALL = 0x06000b40, 0x06000b41


def prove_startup_random_range(md, tables, game, core, root_ops):
    """Authenticate Rand.Bool and its one opaque engine draw; no PRNG guessed."""
    need(sum(i.opcode.name=="call" and getattr(i.operand,"value",None)==RAND_BOOL
             for i in root_ops)==1,"player_random_wrong_original_caller")
    rng=checked_method(tables,0x02000383,RAND_BOOL,"Rand","Bool","000002",True)
    raw=CilMethodBody(_DnfileMethodBodyReader(md.game,rng))
    audit=game[RAND_BOOL]
    ops=audit.get("instructions") or []
    need(audit.get("assembly")==GAME and audit.get("declaring_type_token")=="0x02000383"
         and audit.get("name")=="Bool" and audit.get("signature_hex")=="000002"
         and audit.get("rva")==int(rng.Rva) and not raw.exception_handlers and not raw.local_var_sig_tok
         and tuple(i.opcode.name for i in raw.instructions)==
             ("ldc.i4.0","ldc.i4.2","call","ldc.i4.1","bne.un","ldc.i4.1","br","ldc.i4.0","ret")
         and len(ops)==len(raw.instructions)
         and all(x.opcode.name==a.get("opcode") and int(x.offset)==a.get("offset")
                 and x.get_bytes().hex()==a.get("bytes")
                 and (type(x.operand) is not int or x.operand==a.get("operand"))
                 for a,x in zip(ops,raw.instructions))
         and getattr(raw.instructions[2].operand,"value",None)==RANDOM_RANGE_INTS
         and ops[2].get("offset")==0x7dd74
         and ops[4].get("operand")==ops[7]["offset"] and ops[6].get("operand")==ops[8]["offset"],
         "player_random_wrong_bool_body")
    ref=get(rows(tables,"MemberRef"),RANDOM_RANGE_INTS)
    need(str(ref.Name)=="Range" and blob(ref.Signature).hex()=="0002080808"
         and table_name(ref.Class)=="TypeRef" and type_name(ref.Class.row)=="UnityEngine.Random",
         "player_random_wrong_integer_overload")
    engine,obj,library=md.resolve_ref(tables,ref.Class.row)
    need(library=="UnityEngine.CoreModule" and obj is get(rows(engine,"TypeDef"),0x02000091),
         "player_random_wrong_engine_owner")
    wrapper=checked_method(engine,0x02000091,RANDOM_CORE_RANGE,"UnityEngine.Random","Range","0002080808",True)
    native=checked_method(engine,0x02000091,RANDOM_CORE_INTCALL,"UnityEngine.Random","RandomRangeInt","0002080808",True)
    need(not native.Rva and native.ImplFlags.miInternalCall,"player_random_expected_engine_call")
    sequence=checked_body(md.load(md.directory/CORE),wrapper,core[RANDOM_CORE_RANGE],"0002080808",
                          "Range",CORE,"070108",{3:RANDOM_CORE_INTCALL})
    need(tuple(i["opcode"] for i in sequence)==
         ("nop","ldarg.0","ldarg.1","call","stloc.0","br","ldloc.0","ret")
         and sequence[5].get("operand")==sequence[6]["offset"],"player_random_engine_wrapper_changed")
    return {"offset":0x7dd74,"member":RANDOM_RANGE_INTS}


FACTORY, RETRO_LEVEL, LEVEL = 0x06003b0f, 0x02000251, 0x02000491


def factory_retro_cast(tables, pe, game, root_ops):
    need(any(i.opcode.name=="call" and getattr(i.operand,"value",None)==FACTORY
             for i in root_ops),"player_factory_missing_original_caller")
    source=checked_method(tables,CONTROLLER,FACTORY,"AbstractPlayerController","Create",
                          "000312a74811ab20112d11ab40",True)
    current=checked_method(tables,LEVEL,0x06001269,"Level","get_Current","0000129244",True)
    need(not current.Flags.mdVirtual,"player_factory_current_wrong_dispatch")
    td=rows(tables,"TypeDef")
    retro,level=get(td,RETRO_LEVEL),get(td,LEVEL)
    field=get(rows(tables,"Field"),0x04000d03)
    need(type_name(retro)=="RetroArcadeLevel" and type_name(level)=="Level"
         and table_name(retro.Extends)=="TypeDef" and retro.Extends.row is level
         and str(field.Name)=="playerPrefab" and blob(field.Signature).hex()=="0612a774"
         and not field.Flags.fdStatic and any(e.row is field for e in retro.FieldList),
         "player_factory_retro_layout_changed")
    ops,raw=checked_body(pe,source,game[FACTORY],"000312a74811ab20112d11ab40","Create",GAME,"070112a748",
                         {},keep_raw=True)
    positions={i["offset"]:n for n,i in enumerate(ops)}
    at=positions.get(0x211cc4,-1)
    need(at>=1 and at+1<len(ops) and
         tuple(i["opcode"] for i in ops[at-1:at+2])==("call","castclass","ldfld")
         and tuple(getattr(i.operand,"value",None) for i in raw[at-1:at+2])==
             (0x06001269,RETRO_LEVEL,0x04000d03),"player_factory_wrong_retro_cast")
    branches=raw[1].operand
    need(ops[0]["opcode"]=="ldarg.2" and ops[1]["opcode"]=="switch"
         and isinstance(branches,list) and len(branches)==3
         and branches[2]==ops[at-1]["offset"]
         and ops[1].get("operand")==[str(i) for i in branches],
         "player_factory_wrong_retro_dispatch")
    return {"offset":0x211cc4,"type":RETRO_LEVEL}


def level_current_accessors(tables, pe, game):
    """Auth exact static Level reference and its original Awake/OnDestroy writers."""
    field,owner=get(rows(tables,"Field"),0x04001bda),get(rows(tables,"TypeDef"),LEVEL)
    need(type_name(owner)=="Level" and any(e.row is field for e in owner.FieldList)
         and str(field.Name)=="<Current>k__BackingField" and field.Flags.fdStatic
         and not field.Flags.fdLiteral and not field.Flags.fdHasFieldRVA
         and blob(field.Signature).hex()=="06129244","level_current_missing_exact_field")
    for token,name,sig,shape,site in (
        (0x06001269,"get_Current","0000129244",("ldsfld","ret"),0),
        (0x0600126a,"set_Current","000101129244",("ldarg.0","stsfld","ret"),1),
    ):
        method=checked_method(tables,LEVEL,token,"Level",name,sig,True)
        record=game[token]
        raw=CilMethodBody(_DnfileMethodBodyReader(pe,method))
        decoded=record.get("instructions") or []
        need(not method.Flags.mdVirtual and not raw.exception_handlers and not raw.local_var_sig_tok
             and record.get("rva")==int(method.Rva) and record.get("local_signature_hex")==""
             and record.get("name")==name and record.get("assembly")==GAME
             and record.get("declaring_type_token")=="0x02000491"
             and tuple(i.opcode.name for i in raw.instructions)==shape and len(decoded)==len(shape)
             and all((a.opcode.name,int(a.offset),a.get_bytes().hex())==
                     (b.get("opcode"),b.get("offset"),b.get("bytes")) for a,b in zip(raw.instructions,decoded))
             and getattr(raw.instructions[site].operand,"value",None)==0x04001bda,
             "level_current_wrong_accessor")
    for token,name,site,load in ((0x060012b8,"Awake",0x4b202,"ldarg.0"),
                                 (0x060012bf,"OnDestroy",0x4b630,"ldnull")):
        writer=checked_method(tables,LEVEL,token,"Level",name,"200001",False)
        raw=CilMethodBody(_DnfileMethodBodyReader(pe,writer)).instructions
        positions=[n for n,i in enumerate(raw) if int(i.offset)==site]
        need(len(positions)==1 and positions[0]>0,"level_current_wrong_lifecycle_site")
        n=positions[0]
        need(raw[n-1].opcode.name==load and raw[n].opcode.name=="call"
             and getattr(raw[n].operand,"value",None)==0x0600126a,"level_current_wrong_lifecycle_writer")
    return {"getter":0x06001269,"setter":0x0600126a,"field":0x04001bda}


def prove_player_find_binding(original, canonical_audit_dir, verify_arrays=False):
    folder=Path(canonical_audit_dir)
    log=folder/"CUPHEAD-MANAGED-METHODS.jsonl"
    need(log.is_file(),"player_find_needs_fresh_canonical_audit")
    game,core=(aot.read_methods(log,n) for n in (GAME,CORE))
    md=Metadata(Path(original))
    try:
        tables=md.game.net.mdtables
        assemblies=rows(tables,"Assembly")
        need(len(assemblies)==1 and str(assemblies[0].Name)=="Assembly-CSharp"
             and type_name(get(rows(tables,"TypeDef"),CONTROLLER))=="AbstractPlayerController",
             "player_find_wrong_original_module")
        caller=checked_method(tables,0x02000491,ROOT,"Level","CreatePlayers","200001",False)
        gc,raw=checked_body(md.game,caller,game[ROOT],"200001","CreatePlayers",GAME,GAME_LOCALS,
                             {3:GAME_SPEC,13:0x0a00015c,14:0x0a00016e},keep_raw=True)
        spec=get(rows(tables,"MethodSpec"),GAME_SPEC)
        arg=blob(spec.Instantiation)
        need(arg==b"\x0a\x01\x12\xa7\x48" and table_name(spec.Method)=="MemberRef",
             "player_find_wrong_controller_specialization")
        member=spec.Method.row
        need(str(member.Name)=="FindObjectsOfType" and blob(member.Signature).hex()==FIND_SIGNATURE
             and table_name(member.Class)=="TypeRef", "player_find_wrong_generic_member")
        ref=member.Class.row
        scope=ref.ResolutionScope
        need(table_name(scope)=="AssemblyRef" and str(scope.row.Name)=="UnityEngine.CoreModule"
             and not blob(scope.row.PublicKey),"player_find_wrong_Unity_scope")
        engine,obj,lib=md.resolve_ref(tables,ref)
        need(lib=="UnityEngine.CoreModule" and obj is get(rows(engine,"TypeDef"),0x020000c3),
             "player_find_wrong_Unity_owner")
        engine_pe=md.load(md.directory/CORE)
        getter=checked_method(engine,0x020000c3,WRAPPER,"UnityEngine.Object","FindObjectsOfType",FIND_SIGNATURE,True)
        call=checked_method(engine,0x020000c3,NATIVE,"UnityEngine.Object","FindObjectsOfType","00011d12830c121d",True)
        need(not call.Rva and call.ImplFlags.miInternalCall,"player_find_expected_opaque_native_call")
        wr=checked_body(engine_pe,getter,core[WRAPPER],FIND_SIGNATURE,"FindObjectsOfType",CORE,WRAPPER_LOCALS,
                        {1:0x1b000001,2:0x0a00000f,3:NATIVE,4:CONVERT_SPEC})
        t=get(rows(engine,"TypeSpec"),0x1b000001)
        need(blob(t.Signature)==b"\x1e\x00","player_find_wrong_generic_parameter")
        system_type=get(rows(engine,"MemberRef"),0x0a00000f)
        need(table_name(system_type.Class)=="TypeRef" and type_name(system_type.Class.row)=="System.Type"
             and str(system_type.Name)=="GetTypeFromHandle" and blob(system_type.Signature).hex()=="0001121d1129",
             "player_find_wrong_Type_GetTypeFromHandle")
        clr=system_type.Class.row.ResolutionScope
        need(table_name(clr)=="AssemblyRef" and str(clr.row.Name)=="mscorlib"
             and blob(clr.row.PublicKey).hex()=="b77a5c561934e089","player_find_wrong_CLR_scope")
        convert=get(rows(engine,"MethodSpec"),CONVERT_SPEC)
        cv=checked_method(engine,0x02000098,CONVERT,"UnityEngine.Resources","ConvertObjects",CONVERT_SIGNATURE,True)
        need(blob(convert.Instantiation)==b"\x0a\x01\x1e\x00"
             and table_name(convert.Method)=="MethodDef" and convert.Method.row is cv,
             "player_find_wrong_array_conversion_specialization")
        cn=checked_body(engine_pe,cv,core[CONVERT],CONVERT_SIGNATURE,"ConvertObjects",CORE,CONVERT_LOCALS,
                        {9:0x1b000001,19:0x1b000001,20:0x1b000001})
        check_shapes(gc,wr,cn)
        operand=gc[3].get("operand") or {}
        need(operand.get("table")=="MethodSpec" and operand.get("rid")==0xb2
             and operand.get("declaring_symbol")=="UnityEngine.Object::FindObjectsOfType"
             and operand.get("signature_hex")==FIND_SIGNATURE and operand.get("instantiation_hex")==arg.hex()
             and operand.get("scope_assembly")=="UnityEngine.CoreModule" and operand.get("scope_public_key_token")=="",
             "player_find_canonical_scope_mismatch")
        owner_member=get(rows(tables,"MemberRef"),0x0a00015c)
        need(str(owner_member.Name)=="get_gameObject" and blob(owner_member.Signature).hex()=="20001249"
             and table_name(owner_member.Class)=="TypeRef" and type_name(owner_member.Class.row)=="UnityEngine.Component",
             "player_find_wrong_original_owner_read")
        core_owner,comp,linked_scope=md.resolve_ref(tables,owner_member.Class.row)
        need(linked_scope=="UnityEngine.CoreModule" and type_name(comp)=="UnityEngine.Component"
             and sum(str(edge.row.Name)=="get_gameObject" and not edge.row.Flags.mdStatic
                     for edge in comp.MethodList)==1,"player_find_wrong_core_owner_read")
        go=get(rows(tables,"TypeRef"),0x01000012)
        core_go,go_def,go_scope=md.resolve_ref(tables,go)
        need(go_scope==linked_scope and type_name(go_def)=="UnityEngine.GameObject","player_find_wrong_gameobject_type")
        owner=gc[13].get("operand") or {}
        need((owner.get("table"),owner.get("rid"),owner.get("symbol"),owner.get("signature_hex"),
               owner.get("scope_assembly"),owner.get("scope_public_key_token"))==
             ("MemberRef",0x15c,"UnityEngine.Component::get_gameObject","20001249","UnityEngine.CoreModule",""),
             "player_find_owner_read_not_canonical")
        result={"original_find_player_controllers_verified": True,"call_offset":int(gc[3]["offset"]),
                "owner_read_offset":int(gc[13]["offset"]),
                "controller_type":CONTROLLER,
                "opaque_world_query_bound": False, "covers_runtime_instantiation": False}
        if verify_arrays:
            clr=md.load(md.directory/"mscorlib.dll").net.mdtables
            result["arrays"]=array_sites(tables,clr,raw,gc)
            result["chalice_accessors"]=chalice_array_accessors(md.game,tables,game,raw)
            result["multiplayer_read"]=multiplayer_read(tables,raw,gc)
            result["random_range"]=prove_startup_random_range(md,tables,game,core,raw)
            result["factory_retro_cast"]=factory_retro_cast(tables,md.game,game,raw)
            try:
                from .cuphead_player_instantiate_proof import prove_player_instantiation
            except ImportError:
                from cuphead_player_instantiate_proof import prove_player_instantiation
            result["factory_instantiate"]=prove_player_instantiation(md,tables,game,core)
            result["level_current"]=level_current_accessors(tables,md.game,game)
            try:
                from .cuphead_player_spawn_position_proof import prove_spawn_position
            except ImportError:
                from cuphead_player_spawn_position_proof import prove_spawn_position
            result["factory_spawn_position"]=prove_spawn_position(md,tables,game,core)
            try:
                from .cuphead_player_levelinit_proof import prove_original_factory_levelinit
            except ImportError:
                from cuphead_player_levelinit_proof import prove_original_factory_levelinit
            result["factory_levelinit"]=prove_original_factory_levelinit(
                original,game[FACTORY],result["factory_instantiate"])
        return result
    finally:
        md.close()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("canonical_audit",type=Path)
    parser.add_argument("original_game_dll",type=Path)
    args=parser.parse_args()
    try:
        prove_player_find_binding(args.original_game_dll,args.canonical_audit)
    except PlayerFindProofError as exc:
        print(str(exc))
        return 2
    except Exception:
        print("player_find_proof_preparation_failed")
        return 2
    print("PASS: original FindObjectsOfType wrapper and ordered typed array conversion; no world query executed")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
