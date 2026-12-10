"""Authenticate the exact parameterless Action stored and invoked on original landing."""
try:
    from .cuphead_collision_layout import Metadata, rows, blob, identity, table_name, type_name
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    from . import cuphead_arm11_aot as aot
except ImportError:
    from cuphead_collision_layout import Metadata, rows, blob, identity, table_name, type_name
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
    import cuphead_arm11_aot as aot

GROUND=0x06003db0
FIELD=0x040044d2
INVOKE=0x0a0003c4
NATIVE_ACTION_TAG="0x02f002a0"


class GroundActionProofError(ValueError):
    pass


def need(ok,reason):
    if not ok:
        raise GroundActionProofError(reason)


def raw_site(raw,annotated):
    need(len(raw)==len(annotated) and all(
        int(ins.offset)==row.get("offset") and ins.opcode.name==row.get("opcode")
        and ins.get_bytes().hex()==row.get("bytes") for ins,row in zip(raw,annotated)),
        "ground_action_raw_body_mismatch")
    sites=[i for i,x in enumerate(raw) if getattr(x.operand,"value",None)==INVOKE]
    need(len(sites)==1 and 5<=sites[0]<len(raw)-1,"ground_action_invoke_not_unique")
    i=sites[0]
    seq=raw[i-5:i+2]
    need([s.opcode.name for s in seq]==["ldarg.0","ldfld","brfalse","ldarg.0","ldfld","callvirt","ret"]
         and all(getattr(seq[k].operand,"value",None)==FIELD for k in (1,4))
         and int(seq[6].offset)==seq[2].operand==annotated[i-3].get("operand"),
         "ground_action_conditional_sequence_changed")
    return (int(seq[1].offset),int(seq[4].offset)),int(raw[i].offset),annotated[i].get("operand",{})


def prove_ground_action(dll,record):
    need((record.get("assembly"),record.get("type"),record.get("declaring_type_token"),
          record.get("name"),record.get("signature_hex"),record.get("exception_handlers"))==
         ("Assembly-CSharp.dll","LevelPlayerMotor","0x02000a1f","OnGrounded","200001",[]),
         "ground_action_wrong_caller")
    md=Metadata(dll)
    try:
        t=md.game.net.mdtables
        def peek(t,table,rid):
            table_rows=rows(t,table)
            need(0<rid<=len(table_rows),"ground_action_metadata_row_unavailable")
            return table_rows[rid-1]
        owner=peek(t,"TypeDef",0xa1f)
        method=peek(t,"MethodDef",GROUND&0xffffff)
        fld=peek(t,"Field",FIELD&0xffffff)
        need(type_name(owner)=="LevelPlayerMotor" and str(method.Name)=="OnGrounded"
             and any(e.row is method for e in owner.MethodList)
             and int(method.Rva)==record.get("rva") and blob(method.Signature).hex()=="200001"
             and not method.Flags.mdStatic and any(e.row is fld for e in owner.FieldList)
             and not fld.Flags.fdStatic and str(fld.Name)=="OnGroundedEvent",
             "ground_action_wrong_method_or_field_owner")
        sig=blob(fld.Signature)
        need(sig[:2]==b"\x06\x12","ground_action_field_not_class_reference")
        key,end=aot.class_token_at(sig,2,allow_external=True)
        need(end==len(sig) and key.startswith("0x01"),"ground_action_field_not_exact_typeref")
        ref=peek(t,"TypeRef",int(key,16)&0xffffff)
        member=peek(t,"MemberRef",INVOKE&0xffffff)
        scope=ref.ResolutionScope
        need(type_name(ref)=="System.Action" and table_name(member.Class)=="TypeRef"
             and type_name(member.Class.row)=="System.Action"
             and str(member.Name)=="Invoke" and blob(member.Signature).hex()=="200001",
             "ground_action_wrong_member_or_field_type")
        owner_scope=member.Class.row.ResolutionScope
        need(table_name(scope)==table_name(owner_scope)=="AssemblyRef"
             and identity(scope.row)==identity(owner_scope.row),"ground_action_field_and_call_scope_differ")
        module=str(scope.row.Name)
        key_token=identity(scope.row)[-1].hex()
        need(module in ("mscorlib","System.Core") and key_token in ("b77a5c561934e089","7cec85d7bea7798e"),
             "ground_action_wrong_signed_reference")
        actual=md.load(md.directory/(module+".dll")).net.mdtables
        need(identity(peek(actual,"Assembly",1))==identity(scope.row),"ground_action_linked_assembly_mismatch")
        found=[obj for obj in rows(actual,"TypeDef") if type_name(obj)=="System.Action"]
        need(len(found)==1 and type_name(found[0].Extends.row)=="System.MulticastDelegate",
             "ground_action_wrong_delegate_definition")
        base=found[0].Extends
        if module=="System.Core":
            msc=md.load(md.directory/"mscorlib.dll").net.mdtables
            need(table_name(base)=="TypeRef" and table_name(base.row.ResolutionScope)=="AssemblyRef"
                 and identity(base.row.ResolutionScope.row)==identity(peek(msc,"Assembly",1)),
                 "ground_action_unproved_multicast_base")
        else:
            need(table_name(base)=="TypeDef" and any(obj is base.row for obj in rows(actual,"TypeDef")),
                 "ground_action_unproved_multicast_base")
        invoke=[b.row for b in found[0].MethodList if str(b.row.Name)=="Invoke"]
        need(len(invoke)==1 and not invoke[0].Flags.mdStatic and blob(invoke[0].Signature).hex()=="200001"
             and int(invoke[0].Rva)==0 and invoke[0].ImplFlags.miRuntime,"ground_action_wrong_delegate_invoke")
        body=CilMethodBody(_DnfileMethodBodyReader(md.game,method))
        need(not body.exception_handlers,"ground_action_unapproved_handlers")
        loads,site,operand=raw_site(body.instructions,record.get("instructions") or [])
        need(isinstance(operand,dict) and (operand.get("table"),operand.get("rid"),operand.get("symbol"),
              operand.get("signature_hex"),operand.get("scope_assembly"),operand.get("scope_public_key_token"))==
             ("MemberRef",INVOKE&0xffffff,"System.Action::Invoke","200001",module,key_token),
             "ground_action_canonical_invoke_scope_mismatch")
        return {"reference":key,"field_signature":sig.hex(),"invoke_offset":site,"field_offsets":loads,
                "scope":module,"public_key_token":key_token}
    finally:
        md.close()
