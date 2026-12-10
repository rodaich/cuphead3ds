"""Authenticate the original actor factory position setter and vector ABI."""
try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from .cuphead_player_find_binding import CORE, CONTROLLER, FACTORY, GAME, checked_method, checked_body, get, need
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from cuphead_player_find_binding import CORE, CONTROLLER, FACTORY, GAME, checked_method, checked_body, get, need

SITE, CALL, MEMBER = 0x211ce5, 0x0a00017c, 0x17c
ENGINE_TRANSFORM, CORE_WRAPPER, CORE_NATIVE = 0x020000e9, 0x0600113b, 0x0600113d


def setter_operand(operand):
    return isinstance(operand,dict) and (
        operand.get("kind"),operand.get("table"),operand.get("rid"),operand.get("symbol"),
        operand.get("signature_hex"),operand.get("scope_assembly"),operand.get("scope_public_key_token")
    )==("metadata_token","MemberRef",MEMBER,"UnityEngine.Transform::set_position",
         "2001011121","UnityEngine.CoreModule","")


def prove_spawn_position(md,tables,game,core):
    caller=checked_method(tables,CONTROLLER,FACTORY,"AbstractPlayerController","Create",
                          "000312a74811ab20112d11ab40",True)
    ops,raw=checked_body(md.game,caller,game[FACTORY],"000312a74811ab20112d11ab40","Create",GAME,
                         "070112a748",{},keep_raw=True)
    at=[i for i,op in enumerate(ops) if op.get("offset")==SITE]
    need(len(at)==1 and at[0]>=4,"spawn_position_factory_site_missing")
    i=at[0]
    need(tuple(op["opcode"] for op in ops[i-4:i+1])==("ldloc.0","callvirt","ldarg.1","call","callvirt")
         and setter_operand(ops[i]["operand"]) and
         tuple(getattr(raw[i+j].operand,"value",None) for j in (-3,-1,0))==
         (0x06000956,0x0a0001f6,CALL),"spawn_position_factory_shape_changed")
    return {"offset":SITE,**prove_core_position_setter(md,tables,core)}


def prove_core_position_setter(md,tables,core):
    """Shared proof of the exact original scoped Transform.by-value setter."""
    member=get(rows(tables,"MemberRef"),CALL)
    need(str(member.Name)=="set_position" and blob(member.Signature).hex()=="2001011121"
         and table_name(member.Class)=="TypeRef" and type_name(member.Class.row)=="UnityEngine.Transform",
         "spawn_position_factory_member_changed")
    engine,owner,scope=md.resolve_ref(tables,member.Class.row)
    need(scope=="UnityEngine.CoreModule" and owner is get(rows(engine,"TypeDef"),ENGINE_TRANSFORM),
         "spawn_position_engine_owner_changed")
    pe=md.load(md.directory/CORE)
    wrapper=checked_method(engine,ENGINE_TRANSFORM,CORE_WRAPPER,"UnityEngine.Transform","set_position",
                           "2001011181c0",False)
    target=checked_method(engine,ENGINE_TRANSFORM,CORE_NATIVE,"UnityEngine.Transform","INTERNAL_set_position",
                          "200101101181c0",False)
    need(not target.Rva and target.ImplFlags.miInternalCall and not wrapper.Flags.mdVirtual,
         "spawn_position_expected_exact_engine_boundary")
    record=core[CORE_WRAPPER]
    body=CilMethodBody(_DnfileMethodBodyReader(pe,wrapper))
    seq=body.instructions
    a=record.get("instructions") or []
    need(not body.exception_handlers and not body.local_var_sig_tok and record["rva"]==int(wrapper.Rva)
         and record.get("declaring_type_token")=="0x020000e9" and record.get("local_signature_hex")==""
         and tuple(x.opcode.name for x in seq)==("nop","ldarg.0","ldarga.s","call","ret")
         and len(a)==len(seq)
         and all((x.opcode.name,int(x.offset),x.get_bytes().hex())==(y.get("opcode"),y.get("offset"),y.get("bytes"))
                 for x,y in zip(seq,a))
         and seq[2].get_bytes().hex()=="0f01"
         and getattr(seq[3].operand,"value",None)==CORE_NATIVE,"spawn_position_engine_wrapper_changed")
    vector=get(rows(engine,"TypeDef"),0x02000070)
    need(type_name(vector)=="UnityEngine.Vector3" and vector.Flags.tdSequentialLayout
         and table_name(vector.Extends)=="TypeRef" and type_name(vector.Extends.row)=="System.ValueType"
         and tuple((str(e.row.Name),blob(e.row.Signature).hex()) for e in vector.FieldList if not e.row.Flags.fdStatic)
             ==(("x","060c"),("y","060c"),("z","060c")),"spawn_position_vector_layout_changed")
    return {"member":MEMBER,"core_wrapper":CORE_WRAPPER,"core_native":CORE_NATIVE}
