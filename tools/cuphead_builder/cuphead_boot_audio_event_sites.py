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
            result.append((0x04001574,0x06000000|callback,handler_sig,"predicate_list",0x02f002b1))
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
        result.append((field,0x06000000|callback,handler_sig,"scene" if index>=25 else "audio",
                       0x02f002b2 if type_tok==0x01000002 else type_tok))
    need(accessor_count==24 and len({row[0] for row in result[:25]})==25,
         "boot_audio_event_slot_count_unverified")
    return tuple(result)


LOADER_COMPLETION=0x06008665
LOADER_HASH="b0a371607767bbd5c1cc7dcdb124ec2005d0664f2156064dcd7cd04abf96bcfa"
LOADER_EVENT=0x040049dd
ACTION_INVOKE=0x0a0003c4


def verify_loader_completion_archive(game):
    row=game[LOADER_COMPLETION]
    code=row["instructions"]
    label="boot_audio_loader_completion_unverified"
    need(row["declaring_type_token"]=="0x020015c3" and row["name"]=="MoveNext" and
         not row["is_static"] and row["signature_hex"]=="200002" and not row["exception_handlers"] and
         len(code)==114 and sha256(bytes.fromhex("".join(i["bytes"] for i in code))).hexdigest()==LOADER_HASH and
         tuple(i["opcode"] for i in code[101:112])==tuple(
             "ldsfld brfalse ldsfld callvirt ldnull stsfld ldarg.0 ldc.i4.m1 stfld ldc.i4.0 ret".split())
         and code[102]["operand"]==code[105]["offset"],label)


def prove_loader_completion(md,game,verified_plan):
    """Authenticate only the loader tail; never replace the coroutine."""
    verify_loader_completion_archive(game)
    t=md.game.net.mdtables
    label="boot_audio_loader_completion_unverified"
    raw,_=exact_body(md.game,game,0x15c3,LOADER_COMPLETION&0xffffff,"MoveNext","200002",
                     edges={101:LOADER_EVENT,103:LOADER_EVENT,104:ACTION_INVOKE,
                            106:LOADER_EVENT,109:0x0400912e},branches={102:105})
    need(sha256(b"".join(i.get_bytes() for i in raw)).hexdigest()==LOADER_HASH and
         len(verified_plan)==27 and all(x[0]==LOADER_EVENT and x[2]=="200001"
                                      and x[3:]==("scene",0x02f002b2) for x in verified_plan[25:]),label)
    iterator=at(t,"TypeDef",0x15c3)
    pc=at(t,"Field",0x912e)
    need(type_name(iterator).endswith("<out_cr>c__Iterator3") and
         str(pc.Name)=="$PC" and not pc.Flags.fdStatic and blob(pc.Signature).hex()=="0608" and
         any(x.row is pc for x in iterator.FieldList),label)
    field=at(t,"Field",LOADER_EVENT&0xffffff)
    invoke=at(t,"MemberRef",ACTION_INVOKE&0xffffff)
    action=at(t,"TypeRef",2)
    need(str(field.Name)=="OnLoaderCompleteEvent" and field.Flags.fdStatic and
         blob(field.Signature).hex()=="061209" and any(x.row is field for x in at(t,"TypeDef",0xafc).FieldList) and
         table_name(invoke.Class)=="TypeRef" and invoke.Class.row is action and
         str(invoke.Name)=="Invoke" and blob(invoke.Signature).hex()=="200001" and
         type_name(action)=="System.Action",label)


def emit_registration(sites,manager,receipt):
    """Join raw callbacks to the observed first registration's exact scope."""
    import re
    label="boot_audio_event_registration_unverified"
    flags=tuple(manager[n] for n in ("autoplayBGM","autoplayBGMPlaylist"))
    need(all(type(f) in (bool,int) and f in (0,1) for f in flags) and len(sites)==27 and
         len(receipt)==25+int(any(flags)),label)
    for i,(prior,added) in enumerate(receipt):
        need(type(prior) is int and prior==0 and type(added) is int and
             added==(sum(flags) if i==25 else 1),label)
    site_rows=[]
    for i,(field,method,signature,kind,tag) in enumerate(sites):
        expected="predicate_list" if i==3 else ("scene" if i>=25 else "audio")
        need(all(type(n) is int and 0<=n<=0xffffffff for n in (field,method,tag)) and
             type(signature) is str and re.fullmatch(r"20(?:[0-9a-f]{2}){2,24}",signature) is not None and
             kind==expected,label)
        site_rows.append(f"{{{field:#010x}u,{method:#010x}u,{tag:#010x}u}}")
    return r"""
#define VERIFY_NATIVE_NOISE_EVENT_REGISTRATION 1
#include "cuphead_boot_audio_events.h"
static const CupBootAudioSite original_audio_site_plan[]={@ROWS@};
static CupBootAudioEvents original_audio_event_state;

static int verify_observed_event_registration(uint32_t g)
{
    unsigned char *manager=original_group_bindings.manager;
    const uint32_t *m=noise_manager_fields;
    if (!cup_rt_matches_payload(manager,0x020003c9u,m[0]) ||
        manager[m[6]]!=@MUSIC@ || manager[m[7]]!=@PLAYLIST@ ||
        !cup_boot_audio_register_first(&original_audio_event_state,g,manager,original_audio_site_plan,
                                       manager[m[6]],manager[m[7]]) ||
        cup_boot_audio_register_first(&original_audio_event_state,g,manager,original_audio_site_plan,
                                      manager[m[6]],manager[m[7]])) return 0;
    for (uint32_t i=0;i<25u;++i) {
        uint32_t method=0;
        unsigned char *target=0;
        if (!cup_boot_audio_read_registration(&original_audio_event_state,g,i,0,&method,&target) ||
            target!=manager || method!=original_audio_site_plan[i].method ||
            cup_boot_audio_read_registration(&original_audio_event_state,g,i,1,&method,&target)) return 0;
    }
    uint32_t method=0;
    unsigned char *target=0;
    uint32_t ordinal=0;
    if (manager[m[6]]) {
        if (!cup_boot_audio_read_registration(&original_audio_event_state,g,25,ordinal++,&method,&target) ||
            target!=manager || method!=original_audio_site_plan[25].method) return 0;
    }
    if (manager[m[7]]) {
        if (!cup_boot_audio_read_registration(&original_audio_event_state,g,25,ordinal++,&method,&target) ||
            target!=manager || method!=original_audio_site_plan[26].method) return 0;
    }
    return !cup_boot_audio_read_registration(&original_audio_event_state,g,25,ordinal,&method,&target);
}
""".replace("@ROWS@",",".join(site_rows)).replace("@MUSIC@",str(int(flags[0]))+"u").replace(
        "@PLAYLIST@",str(int(flags[1]))+"u")

def emit_completion_contract_test():
    """Fixture thunks only: no claim about the real audio callback bodies."""
    return r"""
#define VERIFY_NATIVE_LOADER_EVENT_CONTRACT 1
static uint32_t completion_calls[8],completion_count,completion_fail;
static int completion_thunk(void *ctx,unsigned char *target,uint32_t method)
{
    const uint32_t g=*(const uint32_t *)ctx;
    if (target!=original_group_bindings.manager || completion_count>=8u ||
        !original_audio_event_state.dispatching ||
        cup_boot_audio_finish_loader_event(&original_audio_event_state,g,0,0,ctx)) return 0;
    completion_calls[completion_count++]=method;
    return method!=completion_fail;
}
static int completion_music(void *ctx,unsigned char *target) { return completion_thunk(ctx,target,1u); }
static int completion_playlist(void *ctx,unsigned char *target) { return completion_thunk(ctx,target,2u); }

static int verify_loader_event_contract(uint32_t g)
{
    CupBootAudioEvents *s=&original_audio_event_state;
    const uint32_t n=s->scene_count;
    unsigned char *saved0=s->scene[0],*saved1=s->scene[1],*target=0;
    uint32_t method=0;
    const unsigned char *manager=original_group_bindings.manager;
    const uint32_t first=manager[noise_manager_fields[6]] ? 1u : 2u;
    const uint32_t last=manager[noise_manager_fields[7]] ? 2u : 1u;
    if (n) {
        /* An omitted thunk may not cause even a partial invocation. */
        if (cup_boot_audio_finish_loader_event(s,g,0,0,&g) || completion_count) return 0;
        if (n==2u) {
            s->scene[0]=saved1; s->scene[1]=saved0;
            int accepted=cup_boot_audio_finish_loader_event(s,g,completion_music,completion_playlist,&g);
            s->scene[0]=saved0; s->scene[1]=saved1;
            if (accepted || completion_count) return 0;
        }
        completion_fail=first;
        if (cup_boot_audio_finish_loader_event(s,g,completion_music,completion_playlist,&g) ||
            completion_count!=1u || completion_calls[0]!=first || s->dispatching ||
            s->scene_count!=n || s->scene[0]!=saved0 || s->scene[1]!=saved1) return 0;
        if (n==2u) {
            completion_count=0;
            completion_fail=last;
            if (cup_boot_audio_finish_loader_event(s,g,completion_music,completion_playlist,&g) ||
                completion_count!=2u || completion_calls[0]!=first || completion_calls[1]!=last ||
                s->scene_count!=n || s->scene[0]!=saved0 || s->scene[1]!=saved1) return 0;
        }
    }
    completion_count=completion_fail=0;
    if (cup_boot_audio_finish_loader_event(s,g+1u,completion_music,completion_playlist,&g) ||
        !cup_boot_audio_finish_loader_event(s,g,completion_music,completion_playlist,&g) ||
        completion_count!=n || (n && (completion_calls[0]!=first || completion_calls[n-1u]!=last)) ||
        s->dispatching || s->scene_count || s->scene[0] || s->scene[1] ||
        !cup_boot_audio_finish_loader_event(s,g,0,0,&g) || completion_count!=n) return 0;
    for (uint32_t i=0;i<25u;++i)
        if (!cup_boot_audio_read_registration(s,g,i,0,&method,&target) || target!=s->manager ||
            method!=original_audio_site_plan[i].method) return 0;
    return 1;
}
"""
