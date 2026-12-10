"""Authenticate StartDead's original world position, local Y addition and Vector2 factory input."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, table_name, type_name
    from .cuphead_player_startdead_proof import METHOD, TYPE, check_prefix
    from .cuphead_transform_list_proof import CORE, GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, table_name, type_name
    from cuphead_player_startdead_proof import METHOD, TYPE, check_prefix
    from cuphead_transform_list_proof import CORE, GAME, at, exact_body, exact_method

WORLD_SITE, WORLD_MEMBER = 0x21D216, 0x0A000170
Y_SITES,Y_MEMBER=(0x21D21F,0x21D22A),0x0A0001A7
CONVERSION_SITE,CONVERSION_MEMBER=0x21D242,0x0A0001FD
FACTORY, FACTORY_SITE, FACTORY_SIG=0x06003CAB,0x21D254,"200612a82411ab2012ab24112d0811ab4002"
OFFSET_BITS=0x447A0000
CORE_GET, CORE_INTERNAL_GET, CORE_CONVERSION, CORE_CTOR=0x0600113A,0x0600113C,0x060016F2,0x060016CE


class StartDeadPositionProofError(ValueError):
    pass


def need(ok,tag):
    if not ok:
        raise StartDeadPositionProofError(tag)


def raw_token(i):
    return getattr(i.operand,"value",None)


FLOW=(
    (0x21D210,"ldarg.0",None),(0x21D211,"call",0x06000956),
    (WORLD_SITE,"callvirt",WORLD_MEMBER),(0x21D21B,"stloc.0",None),
    (0x21D21C,"ldloca.s",None),(0x21D21E,"dup",None),(Y_SITES[0],"ldfld",Y_MEMBER),
    (0x21D224,"ldc.r4",None),(0x21D229,"add",None),(Y_SITES[1],"stfld",Y_MEMBER),
    (0x21D22F,"ldarg.0",None),(0x21D230,"ldfld",0x040044AF),(0x21D235,"ldarg.0",None),
    (0x21D236,"call",0x06003B14),(0x21D23B,"ldarg.0",None),(0x21D23C,"call",0x06003B10),
    (0x21D241,"ldloc.0",None),(CONVERSION_SITE,"call",CONVERSION_MEMBER),
    (0x21D247,"ldarg.0",None),(0x21D248,"call",0x06003B11),(0x21D24D,"callvirt",0x060042A8),
    (0x21D252,"ldc.i4.0",None),(0x21D253,"ldc.i4.1",None),
    (FACTORY_SITE,"callvirt",FACTORY),(0x21D259,"stloc.1",None),
)


def exact_flow(raw):
    need(tuple((i.offset,i.opcode.name,raw_token(i)) for i in raw[4:29])==FLOW and
         raw[8].get_bytes()==bytes.fromhex("1200") and
         raw[11].get_bytes()==b"\x22"+OFFSET_BITS.to_bytes(4,"little"),
         "player_startdead_world_position_value_flow_unverified")


def bind_ref(md,t,ref_rid,typename,definition):
    source=at(t,"TypeRef",ref_rid)
    need(type_name(source)==typename,"player_startdead_world_position_typeref_unverified")
    rt,linked,module=md.resolve_ref(t,source)
    need(module=="UnityEngine.CoreModule" and linked is at(rt,"TypeDef",definition),
         "player_startdead_world_position_core_scope_unverified")
    return rt,linked


def bind_member(t,tok,name,sig,owner):
    row=at(t,"MemberRef",tok&0xffffff)
    need(str(row.Name)==name and blob(row.Signature).hex()==sig and table_name(row.Class)=="TypeRef" and
         row.Class.row is at(t,"TypeRef",owner),"player_startdead_world_position_member_unverified")


def verify_values(md,core,cls,labels,tokens):
    n=len(labels)
    need(md.value_layout(core,cls)==(4*n,4,(),tuple((i*4,4) for i in range(n))),
         "player_startdead_world_position_value_layout_unverified")
    fields=[e.row for e in cls.FieldList if not e.row.Flags.fdStatic]
    need(len(fields)==n and all(f is at(core,"Field",tok&0xffffff) and str(f.Name)==label and
                                blob(f.Signature).hex()=="060c" and f.Flags.fdPublic
                                for f,label,tok in zip(fields,labels,tokens)),
         "player_startdead_world_position_value_fields_unverified")


def pin_wrapper(pe,core,audit,tok,typ,name,sig,digest,static):
    target=exact_method(core,typ,tok&0xffffff,name,sig)
    need(target.Rva and target.Flags.mdStatic==static and not target.Flags.mdVirtual and
         not target.Flags.mdAbstract and target.ImplFlags.miManaged and target.ImplFlags.miIL and
         not target.ImplFlags.miInternalCall and audit[tok]["assembly"]==CORE,
         "player_startdead_world_position_managed_wrapper_unverified")
    body,_=exact_body(pe,audit,typ,tok&0xffffff,name,sig)
    need(sha256(b"".join(i.get_bytes() for i in body)).hexdigest()==digest,
         "player_startdead_world_position_wrapper_bytes_unverified")
    return body


def prove_player_startdead_position(md, methods, core_audit):
    t=md.game.net.mdtables
    src=exact_method(t,TYPE&0xffffff,METHOD&0xffffff,"StartDead","200001")
    need(type_name(at(t,"TypeDef",TYPE&0xffffff))=="LevelPlayerController" and
         not src.Flags.mdStatic and not src.Flags.mdVirtual and methods[METHOD]["assembly"]==GAME and
         methods[METHOD].get("local_signature_hex")=="0702112112a824",
         "player_startdead_world_position_caller_unverified")
    raw,_=exact_body(md.game,methods,TYPE&0xffffff,METHOD&0xffffff,"StartDead","200001")
    check_prefix(raw)
    exact_flow(raw)
    transform_accessor=exact_method(t,0x35c,0x956,"get_transform","2000120d")
    factory=exact_method(t,0xa09,FACTORY&0xffffff,"Create",FACTORY_SIG)
    need(type_name(at(t,"TypeDef",0x35c))=="AbstractMonoBehaviour" and
         type_name(at(t,"TypeDef",0xa09))=="PlayerDeathEffect" and
         not transform_accessor.Flags.mdStatic and not transform_accessor.Flags.mdVirtual and
         not factory.Flags.mdStatic and not factory.Flags.mdVirtual and factory.Rva,
         "player_startdead_world_position_consumer_unverified")
    bind_member(t,WORLD_MEMBER,"get_position","20001121",3)
    bind_member(t,Y_MEMBER,"y","060c",8)
    bind_member(t,CONVERSION_MEMBER,"op_Implicit","0001112d1121",11)
    core,_=bind_ref(md,t,3,"UnityEngine.Transform",0xe9)
    v3core,v3=bind_ref(md,t,8,"UnityEngine.Vector3",0x70)
    v2core,v2=bind_ref(md,t,11,"UnityEngine.Vector2",0x200)
    need(v2core is core and v3core is core,"player_startdead_world_position_cross_image_unverified")
    vx,vy,vz=0x040000BE,0x040000BF,0x040000C0
    sx,sy=0x040007FB,0x040007FC
    verify_values(md,core,v3,("x","y","z"),(vx,vy,vz))
    verify_values(md,core,v2,("x","y"),(sx,sy))
    pe=md.load(md.directory/CORE)
    need(pe.net.mdtables is core,"player_startdead_world_position_scope_image_unverified")
    n=exact_method(core,0xe9,CORE_INTERNAL_GET&0xffffff,"INTERNAL_get_position","200101101181c0")
    need(not n.Rva and n.ImplFlags.miInternalCall and n.ImplFlags.miManaged and not n.Flags.mdVirtual and
         not n.Flags.mdStatic,"player_startdead_world_position_icall_unverified")
    get=pin_wrapper(pe,core,core_audit,CORE_GET,0xe9,"get_position","20001181c0",
                    "bd608859d41161c6680553c4982a30c9ee942ca2d844646873d32631dd79972a",False)
    conv=pin_wrapper(pe,core,core_audit,CORE_CONVERSION,0x200,"op_Implicit","00011188001181c0",
                     "fb8363918d48e71e1a035e996b8ad13bb12a958657eaf588a65e5b8d51dea63b",True)
    ctor=pin_wrapper(pe,core,core_audit,CORE_CTOR,0x200,".ctor","2002010c0c",
                     "ffa0f3d7ae8ed08c33211cc80c553d72b3caa30aba063187dfa39b1033d5a3e7",False)
    need(tuple((i.opcode.name,raw_token(i)) for i in get if raw_token(i) is not None)==
         (("call",CORE_INTERNAL_GET),) and
         tuple((i.opcode.name,raw_token(i)) for i in conv if raw_token(i) is not None)==
         (("ldfld",vx),("ldfld",vy),("newobj",CORE_CTOR)) and
         tuple((i.opcode.name,raw_token(i)) for i in ctor if raw_token(i) is not None)==
         (("stfld",sx),("stfld",sy)),"player_startdead_world_position_projection_unverified")
    return {"method":METHOD,"owner":TYPE,"world_site":WORLD_SITE,"world_member":WORLD_MEMBER,
            "y_sites":Y_SITES,"y_member":Y_MEMBER,"local":0,"offset_bits":OFFSET_BITS,
            "conversion_site":CONVERSION_SITE,"conversion_member":CONVERSION_MEMBER,
            "factory_site":FACTORY_SITE,"factory":FACTORY,"factory_signature":FACTORY_SIG,
            "core_get_position":CORE_GET,"core_internal_get_position":CORE_INTERNAL_GET,
            "core_conversion":CORE_CONVERSION,"core_conversion_ctor":CORE_CTOR,
            "vector3":0x01000008,"vector2":0x0100000b,
            "covers_world_provider":False,"covers_factory_execution":False}
