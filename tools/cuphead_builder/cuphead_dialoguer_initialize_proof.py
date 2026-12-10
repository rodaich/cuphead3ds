"""Raw signed proof for the fixed scope of native Dialoguer initialization."""
from hashlib import sha256
try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_playerdata_dialogue_proof import prove_playerdata_dialogue, field
    from .cuphead_levels_values_proof import signed_member
    from .cuphead_transform_list_proof import CLR, at, exact_body, exact_method, same_assembly
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name
    from cuphead_playerdata_layout import signed_mscorlib
    from cuphead_playerdata_dialogue_proof import prove_playerdata_dialogue, field
    from cuphead_levels_values_proof import signed_member
    from cuphead_transform_list_proof import CLR, at, exact_body, exact_method, same_assembly


class DialoguerInitializeProofError(ValueError):
    pass


def need(ok,label="dialoguer_native_initialize_scope_unverified"):
    if not ok:
        raise DialoguerInitializeProofError(label)


NAMES=("Started","Ended","SuddenlyEnded","TextPhase","WindowClose","WaitStart","WaitComplete","MessageEvent")
HANDLERS=("handler_onStarted","handler_onEnded","handler_SuddenlyEnded","handler_TextPhase","handler_WindowClose",
          "handler_WaitStart","handler_WaitComplete","handler_MessageEvent")
HANDLER_SIGS=("200001","200001","200001","20010111adc0","200001","200001","200001","2002010e0e")
EVENT_FIELDS=("onStarted","onEnded","onInstantlyEnded","onTextPhase","onWindowClose","onWaitStart","onWaitComplete",
              "onMessageEvent")


def prove_dialoguer_initialize(md,game,mono_methods):
    phase="dialoguer_native_playerdata_ctor_proof_unverified"
    try:
        receipt=prove_playerdata_dialogue(md,game,mono_methods)
        need(receipt["scoped_handler_count"]==8)
        phase="dialoguer_native_entry_fingerprint_unverified"
        pe=md.game
        entry=exact_method(pe.net.mdtables,0xb57,0x45f7,"Initialize","000001")
        need(entry.Flags.mdStatic and not entry.Flags.mdVirtual and not entry.Flags.mdAbstract
             and entry.ImplFlags.miManaged and entry.ImplFlags.miIL,
             phase)
        raw,_=exact_body(pe,game,0xb57,0x45f7,"Initialize","000001")
        fingerprint=sha256(b"".join(i.get_bytes() for i in raw)).hexdigest()
        need(fingerprint=="92fb0458eed103ec24f55a3880f5244b2dfbd1159fde2bbc63becc55a840506d",phase)
        phase="dialoguer_native_object_layout_unverified"
        t=pe.net.mdtables
        owner,events,manager,data=(at(t,"TypeDef",r) for r in (0xb57,0xb58,0xb62,0xb6d))
        for cls,name in ((events,"DialoguerEvents"),(manager,"DialoguerCore.DialoguerEventManager"),
                         (data,"DialoguerCore.DialoguerData")):
            need(type_name(cls)==name and cls.Flags.tdAutoLayout and not cls.Flags.tdExplicitLayout
                 and not cls.Flags.tdSequentialLayout and table_name(cls.Extends)=="TypeRef" and
                 not any(x.Parent.row is cls for x in rows(t,"ClassLayout")))
            signed_mscorlib(md,cls.Extends.row,"System.Object")
        phase="dialoguer_native_object_base_unverified"
        mono=md.load(md.directory/CLR)
        clr=at(mono.net.mdtables,"Assembly",1)
        need(sum(type_name(x)=="System.MulticastDelegate" for x in rows(mono.net.mdtables,"TypeDef"))==1)
        exact_body(mono,mono_methods,2,1,".ctor","200001","ret")
        signed_member(t,clr,0x18c,"System.Object",".ctor","200001")
        exact_body(pe,game,0xb58,0x4609,".ctor","200001","ldarg.0 call ret",{1:0x0a00018c})
        phase="dialoguer_native_static_accessors_unverified"
        for rid,name,sig,code,edges in (
            (0x45f5,"get_ready","000002","ldsfld ret",{0:0x04004c54}),
            (0x45f6,"set_ready","00010102","ldarg.0 stsfld ret",{1:0x04004c54}),
            (0x4607,"get_events","000012ad60","ldsfld ret",{0:0x04004c55}),
            (0x4608,"set_events","00010112ad60","ldarg.0 stsfld ret",{1:0x04004c55}),
        ):
            exact_body(pe,game,0xb57,rid,name,sig,code,edges)
        field(t,0xb57,0x04004c54,"<ready>k__BackingField","0602",True)
        field(t,0xb57,0x04004c55,"<events>k__BackingField","0612ad60",True)
        need(len(owner.FieldList)==2 and len(events.FieldList)==8 and len(manager.FieldList)==8 and len(data.FieldList)==3)
        for i,(name,event_field) in enumerate(zip(("globalVariables","dialogues","themes"),
                ("0612adbc","061512050112adb8","061512050112adc4"))):
            field(t,0xb6d,0x04004c70+i,name,event_field,False)
        phase="dialoguer_native_signed_combine_unverified"
        signed_member(t,clr,0x35d,"System.Delegate","Combine","0002127112711271")
        published=[]
        for i,name in enumerate(NAMES):
            phase=f"dialoguer_native_delegate_{i+1}_layout_unverified"
            managed=0xb63+i
            dtype=at(t,"TypeDef",managed)
            need(type_name(dtype)==name+"Handler" and table_name(dtype.Extends)=="TypeRef" and
                 any(e.NestedClass.row is dtype and e.EnclosingClass.row is manager for e in rows(t,"NestedClass")))
            base=dtype.Extends.row
            need(type_name(base)=="System.MulticastDelegate" and same_assembly(base.ResolutionScope,clr,"mscorlib"))
            sig=f"12{0xad8c+4*i:04x}"
            field(t,0xb58,0x04004c56+i,EVENT_FIELDS[i],f"0612{0xad64+4*i:04x}",False)
            static=0x04004c62+i
            field(t,0xb62,static,"on"+name,"06"+sig,True)
            exact_method(t,0xb58,0x460d+3*i,HANDLERS[i],HANDLER_SIGS[i])
            ctor=0x4665+4*i
            exact_method(t,managed,ctor,".ctor","2002011c18")
            exact_method(t,managed,ctor+1,"Invoke",HANDLER_SIGS[i])
            phase=f"dialoguer_native_delegate_{i+1}_cas_unverified"
            spec_rid=0x2e0+i
            spec=at(t,"MethodSpec",spec_rid)
            need(table_name(spec.Method)=="MemberRef" and blob(spec.Instantiation).hex()=="0a01"+sig
                 and any(spec.Method.row is member for member in rows(t,"MemberRef")))
            member_rid=next(index for index,m in enumerate(rows(t,"MemberRef"),1) if m is spec.Method.row)
            # CompareExchange<T>(ref T location, T value, T comparand) has
            # three parameters in addition to its T result.
            signed_member(t,clr,member_rid,"System.Threading.Interlocked","CompareExchange","1001031e00101e001e001e00")
            phase=f"dialoguer_native_delegate_{i+1}_add_body_unverified"
            exact_body(pe,game,0xb62,0x464d+3*i,"add_on"+name,"000101"+sig,
                "ldsfld stloc.0 ldloc.0 stloc.1 ldsflda ldloc.1 ldarg.0 call castclass ldloc.0 "
                "call stloc.0 ldloc.0 ldloc.1 bne.un ret",
                {0:static,4:static,7:0x0a00035d,8:0x02000000|managed,10:0x2b000000|spec_rid},{14:2})
            published.append((0x0600460d+3*i,0x06004665+4*i,0x0600464d+3*i,0x02000000|managed,static))
        return {"method":0x060045f7,"body_sha256":fingerprint,
                "verified_native_initialize_shape":True,"event_instance_bytes":32,
                "data_instance_bytes":12,"subscriptions":tuple(published),
                "requires_original_resources":True,"requires_delegate_binding":True,
                "runs_handler_bodies":False}
    except DialoguerInitializeProofError:
        raise
    except Exception:
        raise DialoguerInitializeProofError(phase) from None
