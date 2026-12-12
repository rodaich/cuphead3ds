"""Authenticate the original AddEvents multicast sites for native registration.

The resulting plan describes receiver/method/field/ABI bindings. It does not
assume an empty static field or dispatch a callback.
"""
from hashlib import sha256

from .cuphead_collision_layout import blob,identity,rows,table_name,type_name
from .cuphead_levels_values_proof import signed_member
from .cuphead_startup_prefab_source import need
from .cuphead_transform_list_proof import at,exact_body,exact_method

ADD_EVENTS=0x06000c51
HASH="3b19263a2e29a2fd5c6dc01ab89651706a5dee5ff38f2795ce0a1fa9865f63f8"
OWNER=0x3c9
ACCESSOR="ldsfld stloc.0 ldloc.0 stloc.1 ldsflda ldloc.1 ldarg.0 call castclass ldloc.0 call stloc.0 ldloc.0 ldloc.1 bne.un ret"
CAS="1001031e00101e001e001e00"


def original_routes(game):
    d=game[ADD_EVENTS]
    code=d["instructions"]
    label="boot_audio_events_body_unverified"
    need(d["name"]=="AddEvents" and d["signature_hex"]=="200001" and not d["is_static"] and
         len(code)==116 and not d["exception_handlers"] and
         sha256(bytes.fromhex("".join(i["bytes"] for i in code))).hexdigest()==HASH,label)
    targets=[i for i,instruction in enumerate(code) if instruction["opcode"]=="ldftn"]
    need(len(targets)==27,label)
    result=[]
    for pos in targets:
        p,n,h=code[pos:pos+3]
        need(p["operand"]["table"]=="MethodDef" and n["opcode"]=="newobj" and
             h["opcode"] in ("call","callvirt"),label)
        result.append(tuple(r["operand"]["rid"] for r in (p,n,h)))
    need(result[3]==(0xc69,0x5eb,0x5ec) and result[25:]==
         [(0xc54,0x151,0x443a),(0xc5f,0x151,0x443a)],label)
    return tuple(result)


def prove(md,game):
    t=md.game.net.mdtables
    raw,_=exact_body(md.game,game,OWNER,0xc51,"AddEvents","200001")
    archived=original_routes(game)
    need(sha256(b"".join(i.get_bytes() for i in raw)).hexdigest()==HASH,"boot_audio_events_body_unverified")
    mono_path=md.directory/"mscorlib.dll"
    core_path=md.directory/"System.Core.dll"
    need(all(x.is_file() and not x.is_symlink() for x in (mono_path,core_path)),"boot_audio_event_core_unverified")
    mono=md.load(mono_path).net.mdtables
    mono_assembly=at(mono,"Assembly",1)
    signed_member(t,mono_assembly,0x35d,"System.Delegate","Combine","0002127112711271")
    cas=exact_method(mono,0x611,0x38c4,"CompareExchange",CAS)
    need(cas.Flags.mdStatic and cas.ImplFlags.miInternalCall and not cas.Rva,"boot_audio_event_cas_unverified")
    action_ref=at(t,"TypeRef",2)
    core=md.load(core_path).net.mdtables
    core_scope=at(core,"Assembly",1)
    need(type_name(action_ref)=="System.Action" and table_name(action_ref.ResolutionScope)=="AssemblyRef" and
         identity(action_ref.ResolutionScope.row)==identity(core_scope) and
         identity(core_scope)[-1]==bytes.fromhex("b77a5c561934e089"),"boot_audio_event_action_unverified")
    action=at(core,"TypeDef",0x5b)
    need(type_name(action)=="System.Action" and action.Flags.tdSealed and
         table_name(action.Extends)=="TypeRef" and type_name(action.Extends.row)=="System.MulticastDelegate" and
         identity(action.Extends.row.ResolutionScope.row)==identity(mono_assembly),
         "boot_audio_event_action_unverified")

    result=[]
    accessor_count=0
    for index,(callback,ctor,add) in enumerate(archived):
        handler=at(t,"MethodDef",callback)
        need(any(x.row is handler for x in at(t,"TypeDef",OWNER).MethodList) and not handler.Flags.mdStatic,
             "boot_audio_event_callback_unverified")
        handler_sig=blob(handler.Signature).hex()
        if index==3:
            from .cuphead_boot_audio_predicate_list import prove as prove_predicates
            prove_predicates(md,game)
            need(handler_sig=="2001020e","boot_audio_event_callback_unverified")
            result.append((0x04001574,0x06000000|callback,handler_sig,"predicate_list"))
            continue
        add_fn=at(t,"MethodDef",add)
        owner=0x3b7 if index<25 else 0xafc
        sig=blob(add_fn.Signature)
        name=str(add_fn.Name)
        label="boot_audio_event_accessor_unverified"
        need(add_fn.Flags.mdStatic and add_fn.Flags.mdSpecialName and name.startswith("add_") and
             sig[:4]==b"\x00\x01\x01\x12",label)
        body,_=exact_body(md.game,game,owner,add,name,sig.hex(),ACCESSOR,
                          {7:0x0a00035d},{14:2})
        field=body[0].operand.value
        type_tok=body[8].operand.value
        cas_tok=body[10].operand.value
        need(field>>24==4 and body[4].operand.value==field and cas_tok>>24==0x2b,label)
        slot=at(t,"Field",field&0xffffff)
        need(str(slot.Name)==name[4:] and slot.Flags.fdStatic and blob(slot.Signature)==b"\x06"+sig[3:] and
             any(x.row is slot for x in at(t,"TypeDef",owner).FieldList),label)
        events=[row.row for e in rows(t,"EventMap") if e.Parent.row is at(t,"TypeDef",owner) for row in e.EventList
                if str(row.row.Name)==name[4:]]
        need(len(events)==1 and any(x.Association.row is events[0] and x.Method.row is add_fn and x.struct.Semantics==8
                                    for x in rows(t,"MethodSemantics")),label)
        spec=at(t,"MethodSpec",cas_tok&0xffffff)
        need(table_name(spec.Method)=="MemberRef" and blob(spec.Instantiation)==b"\x0a\x01"+sig[3:],
             "boot_audio_event_cas_unverified")
        rid=next(i for i,m in enumerate(rows(t,"MemberRef"),1) if m is spec.Method.row)
        signed_member(t,mono_assembly,rid,"System.Threading.Interlocked","CompareExchange",CAS)

        if type_tok==0x01000002:
            label="boot_audio_event_action_unverified"
            constructor=at(t,"MemberRef",ctor)
            need(ctor==0x151 and table_name(constructor.Class)=="TypeRef" and constructor.Class.row is action_ref and
                 str(constructor.Name)==".ctor" and blob(constructor.Signature).hex()=="2002011c18" and
                 events[0].EventType.row is action_ref,label)
            delegate=action
            constructor=next(x.row for x in action.MethodList if str(x.row.Name)==".ctor" and
                             blob(x.row.Signature).hex()=="2002011c18")
        else:
            label="boot_audio_event_delegate_unverified"
            need(type_tok>>24==2,label)
            delegate=at(t,"TypeDef",type_tok&0xffffff)
            constructor=exact_method(t,type_tok&0xffffff,ctor,".ctor","2002011c18")
            base=delegate.Extends
            need(table_name(base)=="TypeRef" and type_name(base.row)=="System.MulticastDelegate" and
                 table_name(base.row.ResolutionScope)=="AssemblyRef" and
                 identity(base.row.ResolutionScope.row)==identity(mono_assembly) and
                 events[0].EventType.row is delegate,label)
        invoke=[m.row for m in delegate.MethodList if str(m.row.Name)=="Invoke"]
        need(constructor.ImplFlags.miRuntime and not constructor.Rva and len(invoke)==1 and invoke[0].ImplFlags.miRuntime and not invoke[0].Flags.mdStatic and
             blob(invoke[0].Signature).hex()==handler_sig,"boot_audio_event_callback_abi_unverified")
        if index<25:
            accessor_count+=1
        result.append((field,0x06000000|callback,handler_sig,"scene" if index>=25 else "audio"))
    need(accessor_count==24 and len({row[0] for row in result[:25]})==25,
         "boot_audio_event_slot_count_unverified")
    return tuple(result)
