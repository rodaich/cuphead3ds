"""Authenticate one authored on-foot WeaponPrefabs dictionary; no runtime behavior."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob,rows,table_name,type_name,CilMethodBody,_DnfileMethodBodyReader
    from .cuphead_player_manager_store_proof import body_code_bytes
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_transform_list_proof import CLR,GAME,at,exact_body,exact_method,same_assembly
    from .cuphead_weapon_prefabs_enum_proof import DICT_SPEC,DICT_FIELD,OWNER,WEAPON
except ImportError:
    from cuphead_collision_layout import blob,rows,table_name,type_name,CilMethodBody,_DnfileMethodBodyReader
    from cuphead_player_manager_store_proof import body_code_bytes
    from cuphead_playerdata_layout import signed_mscorlib
    from cuphead_transform_list_proof import CLR,GAME,at,exact_body,exact_method,same_assembly
    from cuphead_weapon_prefabs_enum_proof import DICT_SPEC,DICT_FIELD,OWNER,WEAPON

INIT,GET,SET,CLOSED_OWNER_CTOR=0x06003e93,0x06003e94,0x06003e95,0x06003e92
MANAGER,MANAGER_FIELD,VALUE=0x02000a39,0x0400456d,0x02000a5d
MONO_DICT=0x020000ff
METHODS={
    INIT:("Init","20020112a8e4120d","238ba2359c247aa998c1d52f7074e8f38d982bd247ef1588f8e8606ae516873f"),
    GET:("GetWeapon","200112a974118d5c","1d22af388bbb8a01f0309d000e138aeae3a1886307a030ff8cfe1ad05e05f4c7"),
    SET:("InitWeapon","200101118d5c","1c52fd6018d9f11dd27d6b7045380dbb364676ad6502095bbd9061e6c23d0362"),
    CLOSED_OWNER_CTOR:(".ctor","200001","35063fe8f70a26e6e6e5b76c461da04bb3d8e0c1d6196a646fdc62780e7259dd"),
}
MEMBERS=(
    (0x0a000ae3,".ctor","200001",0x06000c6f,"9b068c130caa88dc291a4756abe7c8c64b71e271cadb57b0fb52522455950acc"),
    (0x0a000ae4,"get_Item","200113011300",0x06000c8d,"5537817e30528dd1a05b3c6e7c7acdfaa749e329b70a09f9b28f76cd19bd71cb"),
    (0x0a000ae5,"set_Item","20020113001301",0x06000c8e,"c2e70a6440618e8a7ed50161edd76b6e5607c962c8303a4ca3b28fcef54ca065"),
)
DIRECT={
    INIT:((0x223bb4,"stfld"),),GET:((0x223c07,"ldfld"),),SET:((0x223d84,"ldfld"),)
}


class WeaponDictionaryProofError(ValueError):
    pass


def need(ok,why):
    if not ok:
        raise WeaponDictionaryProofError(why)


def token(i):
    return getattr(i.operand,"value",None)


def flow(bodies):
    def selected(il,first,last):
        return tuple((i.offset,i.opcode.name,token(i)) for i in il if first<=i.offset<=last)
    need(selected(bodies[INIT],0x223bae,0x223bb4)==(
         (0x223bae,"ldarg.0",None),(0x223baf,"newobj",MEMBERS[0][0]),(0x223bb4,"stfld",DICT_FIELD)) and
         selected(bodies[GET],0x223c06,0x223c12)==(
         (0x223c06,"ldarg.0",None),(0x223c07,"ldfld",DICT_FIELD),(0x223c0c,"ldarg.1",None),
         (0x223c0d,"callvirt",MEMBERS[1][0]),(0x223c12,"ret",None)) and
         selected(bodies[SET],0x223d83,0x223d90)==(
         (0x223d83,"ldarg.0",None),(0x223d84,"ldfld",DICT_FIELD),(0x223d89,"ldarg.1",None),
         (0x223d8a,"ldloc.1",None),(0x223d8b,"callvirt",MEMBERS[2][0]),(0x223d90,"ret",None)),
         "weapon_dictionary_publish_get_set_flow_unverified")
    need(selected(bodies[SET],0x223d3e,0x223d44)==(
         (0x223d3e,"ldloc.0",None),(0x223d3f,"call",0x2b00029c),(0x223d44,"stloc.1",None))
         and selected(bodies[SET],0x223d5b,0x223d63)==(
         (0x223d5b,"ldloc.1",None),(0x223d5c,"ldarg.0",None),(0x223d5d,"ldfld",0x040045a7),
         (0x223d62,"ldarg.1",None),(0x223d63,"callvirt",0x06003f45))
         and selected(bodies[SET],0x223d7e,0x223d7e)==((0x223d7e,"callvirt",0x0a00042b),),
         "weapon_dictionary_only_original_initialized_clone_is_stored")


def raw_direct_uses(pe):
    t=pe.net.mdtables
    need(not any(str(m.Name)=="weapons" and blob(m.Signature).hex()=="06"+DICT_SPEC
                 for m in rows(t,"MemberRef")),"weapon_dictionary_same_shape_field_alias_unverified")
    wanted=DICT_FIELD.to_bytes(4,"little")
    out={}
    for rid,m in enumerate(rows(t,"MethodDef"),1):
        if not m.Rva or not m.ImplFlags.miIL or m.Flags.mdPinvokeImpl or wanted not in body_code_bytes(pe,int(m.Rva)):
            continue
        il=CilMethodBody(_DnfileMethodBodyReader(pe,m)).instructions
        hits=tuple((i.offset,i.opcode.name) for i in il if token(i)==DICT_FIELD)
        if hits:
            out[0x06000000|rid]=hits
    need(out==DIRECT,"weapon_dictionary_additional_direct_access")
    return out


def prove_weapon_prefabs_dictionary(md,game,mono_audit):
    pe=md.game
    t=pe.net.mdtables
    owner,manager,enum,value=(at(t,"TypeDef",x&0xffffff) for x in (OWNER,MANAGER,WEAPON,VALUE))
    field=at(t,"Field",DICT_FIELD&0xffffff)
    source=at(t,"Field",MANAGER_FIELD&0xffffff)
    need(len(rows(t,"Assembly"))==1 and str(rows(t,"Assembly")[0].Name)=="Assembly-CSharp" and
         type_name(owner)=="WeaponPrefabs" and type_name(manager)=="LevelPlayerWeaponManager" and
         [n.EnclosingClass.row for n in rows(t,"NestedClass") if n.NestedClass.row is owner]==[manager] and
         owner.Flags.tdSerializable and table_name(owner.Extends)=="TypeRef" and
         type_name(owner.Extends.row)=="System.Object" and type_name(enum)=="Weapon" and
         type_name(value)=="AbstractLevelWeapon","weapon_dictionary_exact_onfoot_type_scope_unverified")
    need(sum(e.row is field for e in owner.FieldList)==1 and str(field.Name)=="weapons" and
         not field.Flags.fdStatic and field.Flags.fdPrivate and not field.Flags.fdInitOnly and
         not field.Flags.fdHasFieldRVA and blob(field.Signature).hex()=="06"+DICT_SPEC and
         sum(e.row is source for e in manager.FieldList)==1 and str(source.Name)=="weaponPrefabs" and
         not source.Flags.fdStatic and blob(source.Signature).hex()=="0612a900",
         "weapon_dictionary_exact_nested_owner_field_unverified")
    _,ct=signed_mscorlib(md,owner.Extends.row,"System.Object")
    mono=md.load(md.directory/CLR)
    need(mono.net.mdtables is ct,"weapon_dictionary_wrong_signed_mono_image")
    asm=at(ct,"Assembly",1)
    dref,dc=at(t,"TypeRef",9),at(ct,"TypeDef",MONO_DICT&0xffffff)
    need(type_name(dref)==type_name(dc)=="System.Collections.Generic.Dictionary`2" and
         same_assembly(dref.ResolutionScope,asm,"mscorlib") and
         sorted(g.Number for g in rows(ct,"GenericParam") if g.Owner.row is dc)==[0,1],
         "weapon_dictionary_wrong_signed_definition")
    for member,name,sig,definition,sha in MEMBERS:
        m=at(t,"MemberRef",member&0xffffff)
        target=exact_method(ct,MONO_DICT&0xffffff,definition&0xffffff,name,sig)
        need(table_name(m.Class)=="TypeSpec" and blob(m.Class.row.Signature).hex()==DICT_SPEC and
             str(m.Name)==name and blob(m.Signature).hex()==sig and target.Rva and target.Flags.mdPublic and
             not target.Flags.mdStatic and target.ImplFlags.miIL and target.ImplFlags.miManaged and
             mono_audit[definition]["assembly"]==CLR,"weapon_dictionary_closed_member_or_signed_method_unverified")
        il,_=exact_body(mono,mono_audit,MONO_DICT&0xffffff,definition&0xffffff,name,sig)
        need(sha256(b"".join(x.get_bytes() for x in il)).hexdigest()==sha,
             "weapon_dictionary_signed_method_body_unverified")
    bodies={}
    for method,(name,sig,sha) in METHODS.items():
        m=exact_method(t,OWNER&0xffffff,method&0xffffff,name,sig)
        need(not m.Flags.mdStatic and not m.Flags.mdVirtual and m.ImplFlags.miIL and m.ImplFlags.miManaged and
             game[method]["assembly"]==GAME,"weapon_dictionary_original_method_scope_unverified")
        il,_=exact_body(pe,game,OWNER&0xffffff,method&0xffffff,name,sig)
        need(sha256(b"".join(x.get_bytes() for x in il)).hexdigest()==sha,
             "weapon_dictionary_original_method_body_unverified")
        bodies[method]=il
    serial=bodies[CLOSED_OWNER_CTOR]
    need(tuple(i.opcode.name for i in serial)==("ldarg.0","call","ret") and
         (object_ctor:=at(t,"MemberRef",token(serial[1])&0xffffff)).Class.row is owner.Extends.row and
         str(object_ctor.Name)==".ctor" and blob(object_ctor.Signature).hex()=="200001" and
         table_name(object_ctor.Class)=="TypeRef",
         "weapon_dictionary_serial_constructor_does_not_publish")
    clone_spec=at(t,"MethodSpec",0x29c)
    clone_member=clone_spec.Method.row
    need(blob(clone_spec.Instantiation).hex()=="0a0112a974" and table_name(clone_spec.Method)=="MemberRef" and
         str(clone_member.Name)=="Instantiate" and blob(clone_member.Signature).hex()=="1001011e001e00" and
         table_name(clone_member.Class)=="TypeRef" and type_name(clone_member.Class.row)=="UnityEngine.Object",
         "weapon_dictionary_wrong_clone_type_at_insert")
    core,unity_object,scope=md.resolve_ref(t,clone_member.Class.row)
    need(scope=="UnityEngine.CoreModule" and unity_object is at(core,"TypeDef",0xc3),
         "weapon_dictionary_wrong_clone_core_scope")
    flow(bodies)
    return {"owner":OWNER,"manager":MANAGER,"manager_field":MANAGER_FIELD,"field":DICT_FIELD,
            "field_signature":"06"+DICT_SPEC,"closed_signature":DICT_SPEC,"key_type":WEAPON,"value_type":VALUE,
            "serial_owner_ctor":CLOSED_OWNER_CTOR,"alloc":(INIT,0x223baf,MEMBERS[0][0],MEMBERS[0][3]),
            "publish":(INIT,0x223bb4),"get":(GET,0x223c0d,MEMBERS[1][0],MEMBERS[1][3]),
            "set":(SET,0x223d8b,MEMBERS[2][0],MEMBERS[2][3]),"direct_uses":raw_direct_uses(pe),
            "covers_dictionary_runtime":False,"covers_prefab_materialization":False}
