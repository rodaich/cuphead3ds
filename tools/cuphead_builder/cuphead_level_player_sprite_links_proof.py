"""Prove SetSprites' exact linked Unity calls and managed field flow only."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name
    from .cuphead_transform_list_proof import CORE, GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name
    from cuphead_transform_list_proof import CORE, GAME, at, exact_body, exact_method

SET_SPRITES, OWNER = 0x06003D0B, 0x02000A11
RENDERER_SET, RENDERER_GET = 0x06003CE6, 0x06003CE5
RENDERER_FIELD, MATERIAL_FIELD = 0x04004452, 0x0400445B
SET_ACTIVE, COMPONENT_SPEC, MATERIAL_MEMBER = 0x0A00015D, 0x2B00001B, 0x0A0002F4
FOCUS = (
    (0x21B0DF,0x04004437,"argument"),
    (0x21B0EE,0x04004438,"not_argument"),
    (0x21B0FA,0x04004439,"false"),
)
QUERIES=((0x21B10C,0x04004437),(0x21B122,0x04004438))
MATERIAL_SITE=0x21B133
CORE_SET_ACTIVE, CORE_QUERY, CORE_QUERY_ICALL, CORE_MATERIAL, CORE_MATERIAL_ICALL = (
    0x06000489,0x0600046A,0x06000469,0x060005D5,0x0600059F)


class SpriteLinksProofError(ValueError):
    pass


def need(ok,label):
    if not ok:
        raise SpriteLinksProofError(label)


def raw_token(op):
    return getattr(op.operand,"value",None)


def exact_flow(code):
    rows_at={op.offset:op for op in code}
    def sequence(offsets, expected):
        need(len(rows_at)==len(code) and all(i in rows_at for i in offsets) and
             tuple((rows_at[i].opcode.name,raw_token(rows_at[i])) for i in offsets)==expected,
             "player_sprite_stack_flow_unverified")
    sequence((0x21B0D8,0x21B0D9,0x21B0DE,0x21B0DF,0x21B0E4,0x21B0E5,0x21B0EA,0x21B0EB,
              0x21B0EC,0x21B0EE,0x21B0F3,0x21B0F4,0x21B0F9,0x21B0FA),
             (("ldarg.0",None),("ldfld",0x04004437),("ldarg.1",None),("callvirt",SET_ACTIVE),
              ("ldarg.0",None),("ldfld",0x04004438),("ldarg.1",None),("ldc.i4.0",None),("ceq",None),
              ("callvirt",SET_ACTIVE),("ldarg.0",None),("ldfld",0x04004439),("ldc.i4.0",None),
              ("callvirt",SET_ACTIVE)))
    sequence((0x21B0FF,0x21B100,0x21B105,0x21B106,0x21B107,0x21B10C,0x21B111,0x21B116,
              0x21B11B,0x21B11C,0x21B11D,0x21B122,0x21B127,0x21B12C,0x21B12D,0x21B12E,0x21B133,
              0x21B138,0x21B13D),
             (("ldarg.1",None),("brfalse",None),("ldarg.0",None),("ldarg.0",None),("ldfld",0x04004437),
              ("callvirt",COMPONENT_SPEC),("call",RENDERER_SET),("br",None),("ldarg.0",None),("ldarg.0",None),
              ("ldfld",0x04004438),("callvirt",COMPONENT_SPEC),("call",RENDERER_SET),("ldarg.0",None),
              ("ldarg.0",None),("call",RENDERER_GET),("callvirt",MATERIAL_MEMBER),("stfld",MATERIAL_FIELD),
              ("ret",None)))
    need(len(code)==33 and (rows_at[0x21B100].operand,rows_at[0x21B116].operand)==(0x21B11B,0x21B12C),
         "player_sprite_branch_targets_unverified")


def pin_body(pe, audit, owner, token, name, sig, digest=None):
    raw,_=exact_body(pe,audit,owner,token&0xffffff,name,sig)
    if digest is not None:
        need(sha256(b"".join(i.get_bytes() for i in raw)).hexdigest()==digest,
             "player_sprite_original_cil_fingerprint_unverified")
    return raw


def field(tables, cls, tok, name, sig):
    f=at(tables,"Field",tok&0xffffff)
    need(sum(e.row is f for e in cls.FieldList)==1 and str(f.Name)==name and
         blob(f.Signature).hex()==sig and not f.Flags.fdStatic and not f.Flags.fdLiteral and
         not f.Flags.fdInitOnly and not f.Flags.fdHasFieldRVA,"player_sprite_typed_instance_field_unverified")


def resolve_game_ref(md,tables,ref,name,rid):
    need(type_name(ref)==name,"player_sprite_game_typeref_unverified")
    core,other,module=md.resolve_ref(tables,ref)
    need(module=="UnityEngine.CoreModule" and other is at(core,"TypeDef",rid),
         "player_sprite_engine_scope_unverified")
    return core,other


def bind_member(md,t,member, name, signature, owner_ref, typename, type_rid):
    m=at(t,"MemberRef",member&0xffffff)
    need(str(m.Name)==name and blob(m.Signature).hex()==signature and table_name(m.Class)=="TypeRef",
         "player_sprite_member_signature_unverified")
    ref=at(t,"TypeRef",owner_ref) if owner_ref is not None else m.Class.row
    need(m.Class.row is ref,"player_sprite_member_receiver_unverified")
    return resolve_game_ref(md,t,ref,typename,type_rid)


def native_method(core,owner,tok,name,sig,public):
    m=exact_method(core,owner,tok&0xffffff,name,sig)
    need(not m.Rva and m.ImplFlags.miInternalCall and m.ImplFlags.miIL and m.ImplFlags.miManaged and
         not m.Flags.mdStatic and not m.Flags.mdVirtual and not m.Flags.mdAbstract
         and bool(m.Flags.mdPublic)==public,"player_sprite_native_internal_call_unverified")
    return m


def prove_engine_linkage(md,t,core_audit):
    core,gameobject=bind_member(md,t,SET_ACTIVE,"SetActive","20010102",0x12,"UnityEngine.GameObject",0x3c)
    other,renderer=bind_member(md,t,MATERIAL_MEMBER,"get_material","2000124d",None,"UnityEngine.Renderer",0x48)
    need(other is core,"player_sprite_inconsistent_core_identity")
    spec=at(t,"MethodSpec",COMPONENT_SPEC&0xffffff)
    need(blob(spec.Instantiation).hex()=="0a011241" and table_name(spec.Method)=="MemberRef",
         "player_sprite_getcomponent_closed_instantiation_unverified")
    member=spec.Method.row
    need(str(member.Name)=="GetComponent" and blob(member.Signature).hex()=="3001001e00" and
         table_name(member.Class)=="TypeRef" and member.Class.row is at(t,"TypeRef",0x12),
         "player_sprite_getcomponent_scope_unverified")
    component_core,sprite=resolve_game_ref(md,t,at(t,"TypeRef",0x10),"UnityEngine.SpriteRenderer",0xab)
    material_core,material=resolve_game_ref(md,t,at(t,"TypeRef",0x13),"UnityEngine.Material",0x9d)
    obj=at(core,"TypeDef",0xc3)
    component=at(core,"TypeDef",0x28)
    need(component_core is core and material_core is core and
         all(table_name(x.Extends)=="TypeDef" and x.Extends.row is y for x,y in
             ((sprite,renderer),(renderer,component),(component,obj),(gameobject,obj),(material,obj))),
         "player_sprite_assignable_engine_hierarchy_unverified")
    native_method(core,0x3c,CORE_SET_ACTIVE,"SetActive","20010102",True)
    native_method(core,0x3c,CORE_QUERY_ICALL,"GetComponentFastPath","200201121d18",False)
    native_method(core,0x48,CORE_MATERIAL_ICALL,"GetMaterial","2000128274",False)
    native_method(core,0x48,0x060005A0,"GetSharedMaterial","2000128274",False)
    pe=md.load(md.directory/CORE)
    need(pe.net.mdtables is core,"player_sprite_engine_image_unverified")
    for owner,tok,name,sig,digest,callee in (
        (0x3c,CORE_QUERY,"GetComponent","3001001e00",
         "7fbfc6661ce72020cf4268f1792d8e9fcc9a013a3e8fe8600b95b90216179e02",CORE_QUERY_ICALL),
        (0x48,CORE_MATERIAL,"get_material","2000128274",
         "c130db6c4e22c053de634a3fb98c429c1bbd7ec6b4640e617ec1a601d5def791",CORE_MATERIAL_ICALL),
    ):
        wrapper=exact_method(core,owner,tok&0xffffff,name,sig)
        need(wrapper.Rva and wrapper.Flags.mdPublic and not wrapper.Flags.mdStatic and not wrapper.Flags.mdVirtual
             and wrapper.ImplFlags.miIL and wrapper.ImplFlags.miManaged and not wrapper.ImplFlags.miInternalCall
             and core_audit[tok]["assembly"]==CORE,"player_sprite_core_wrapper_flags_unverified")
        il=pin_body(pe,core_audit,owner,tok,name,sig,digest)
        need(sum(op.opcode.name=="call" and raw_token(op)==callee for op in il)==1,
             "player_sprite_core_wrapper_native_target_unverified")
        if tok==CORE_QUERY:
            need([g.Number for g in rows(core,"GenericParam") if g.Owner.row is wrapper]==[0],
                 "player_sprite_core_getcomponent_generic_arity_unverified")
    return 0x0a000000|next(i for i,row in enumerate(rows(t,"MemberRef"),1) if row is member)


def prove_level_player_sprite_links(md,game,core_audit):
    pe=md.game
    t=pe.net.mdtables
    cls=at(t,"TypeDef",OWNER&0xffffff)
    need(len(rows(t,"Assembly"))==1 and str(rows(t,"Assembly")[0].Name)=="Assembly-CSharp" and
         type_name(cls)=="LevelPlayerAnimationController" and game[SET_SPRITES]["assembly"]==GAME,
         "player_sprite_original_identity_unverified")
    for tok,name,sig in ((0x04004437,"cuphead","061249"),(0x04004438,"mugman","061249"),
                          (0x04004439,"chalice","061249"),(RENDERER_FIELD,"<spriteRenderer>k__BackingField","061241"),
                          (MATERIAL_FIELD,"tempMaterial","06124d")):
        field(t,cls,tok,name,sig)
    source=pin_body(pe,game,OWNER&0xffffff,SET_SPRITES,"SetSprites","20010102",
                    "8f4c4695ccbfcec4b94a92ada506884e0dcfa275c26b2de640505311b46fb67c")
    exact_flow(source)
    for tok,name,sig,access in ((RENDERER_SET,"set_spriteRenderer","2001011241","stfld"),
                                (RENDERER_GET,"get_spriteRenderer","20001241","ldfld")):
        m=exact_method(t,OWNER&0xffffff,tok&0xffffff,name,sig)
        il=pin_body(pe,game,OWNER&0xffffff,tok,name,sig)
        expected=(("ldarg.0",None),)+((("ldarg.1",None),) if access=="stfld" else ())+(
            (access,RENDERER_FIELD),("ret",None))
        need(tuple((op.opcode.name,raw_token(op)) for op in il)==expected and
             m.Flags.mdSpecialName and not m.Flags.mdStatic and not m.Flags.mdVirtual,
             "player_sprite_managed_accessor_unverified")
    generic_member=prove_engine_linkage(md,t,core_audit)
    return {"caller":SET_SPRITES,"set_active_member":SET_ACTIVE,"set_active_sites":FOCUS,
            "set_active_icall":CORE_SET_ACTIVE,"component_spec":COMPONENT_SPEC,"component_member":generic_member,
            "component_sites":QUERIES,"component_wrapper":CORE_QUERY,"component_icall":CORE_QUERY_ICALL,
            "sprite_renderer_type":0x01000010,"renderer_get":RENDERER_GET,"renderer_set":RENDERER_SET,
            "renderer_field":RENDERER_FIELD,"get_material_site":MATERIAL_SITE,"get_material_member":MATERIAL_MEMBER,
            "get_material_wrapper":CORE_MATERIAL,"get_material_icall":CORE_MATERIAL_ICALL,
            "material_type":0x01000013,"material_field":MATERIAL_FIELD,
            "material_semantics":"renderer_instance_not_shared","covers_material_instancing":False,
            "covers_set_active_lifecycle":False,"covers_native_execution":False}
