"""Check the original closed Weapon[] enumeration and Dictionary constructor.

Private named rows are available only in process; no values are logged or
persisted. The string filter and dictionary operations are not implemented here.
"""
from dataclasses import dataclass, field
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob,rows,table_name,type_name
    from .cuphead_levels_values_proof import check_mono_values,signed_member
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_transform_list_proof import CLR,GAME,at,exact_body,exact_method,same_assembly
except ImportError:
    from cuphead_collision_layout import blob,rows,table_name,type_name
    from cuphead_levels_values_proof import check_mono_values,signed_member
    from cuphead_playerdata_layout import signed_mscorlib
    from cuphead_transform_list_proof import CLR,GAME,at,exact_body,exact_method,same_assembly

METHOD,OWNER,WEAPON=0x06003E93,0x02000A40,0x02000357
ENUM_VALUES,SPEC,ARRAY_SITE=0x06000AFF,0x2B00029B,0x223BB9
LOCAL_SIGNATURE="0703118d5c1d118d5c08"
DICT_FIELD,DICT_CTOR=0x040045A8,0x0A000AE3
DICT_SPEC="15122502118d5c12a974"
FIRST_FIELD,COUNT=0x13f4,24


class WeaponPrefabsEnumProofError(ValueError):
    pass


@dataclass(frozen=True)
class PrivateWeaponNames:
    by_metadata_order: tuple[tuple[str,int], ...] = field(repr=False)
    # Equal-word alias order is private metadata order, not Mono ToString tie resolution.
    by_unsigned_value: tuple[tuple[str,int], ...] = field(repr=False)


def need(ok,tag):
    if not ok:
        raise WeaponPrefabsEnumProofError(tag)


def tok(i):
    return getattr(i.operand,"value",None)


def read_named_constants(t,enum):
    """Read authentic signed-i4 enum literals, retain same-width bits and aliases."""
    by_parent={}
    for c in rows(t,"Constant"):
        if table_name(c.Parent)=="Field":
            by_parent.setdefault(id(c.Parent.row),[]).append(c)
    named=[]
    names=set()
    need(len(enum.FieldList)==COUNT+1,"weapon_prefabs_wrong_literal_count")
    for rid,edge in enumerate(enum.FieldList,FIRST_FIELD):
        item=at(t,"Field",rid)
        name=str(item.Name)
        f=item.Flags
        constants=by_parent.get(id(item),[])
        need(item is edge.row and name and name not in names and not f.fdHasFieldRVA,
             "weapon_prefabs_wrong_literal_identity")
        names.add(name)
        if rid==FIRST_FIELD:
            need(name=="value__" and blob(item.Signature).hex()=="0608" and not f.fdStatic and
                 not f.fdLiteral and f.fdSpecialName and f.fdRTSpecialName and not constants,
                 "weapon_prefabs_wrong_enum_underlying_storage")
            continue
        need(blob(item.Signature).hex()=="06118d5c" and f.fdStatic and f.fdLiteral and f.fdHasDefault and
             len(constants)==1 and constants[0].Type==8 and constants[0].Padding==0,
             "weapon_prefabs_wrong_signed_enum_constant")
        raw=blob(constants[0].Value)
        need(len(raw)==4,"weapon_prefabs_wrong_enum_constant_width")
        named.append((name,int.from_bytes(raw,"little")))
    return PrivateWeaponNames(tuple(named),tuple(sorted(named,key=lambda x:x[1])))


def verify_flow(raw):
    anchors={
        0x223baf:("newobj",DICT_CTOR),0x223bb4:("stfld",DICT_FIELD),ARRAY_SITE:("call",SPEC),
        0x223bbe:("stloc.1",None),0x223bbf:("ldc.i4.0",None),0x223bc0:("stloc.2",None),
        0x223bc1:("br",None),0x223bc6:("ldloc.1",None),0x223bc7:("ldloc.2",None),
        0x223bc8:("ldelem.i4",None),0x223bc9:("stloc.0",None),0x223bcc:("constrained.",WEAPON),
        0x223bd2:("callvirt",0x0a000427),0x223bd7:("callvirt",0x0a000491),
        0x223be1:("callvirt",0x0a00078c),0x223be6:("brtrue",None),0x223beb:("br",None),
        0x223bf2:("call",0x06003e95),0x223bf7:("ldloc.2",None),0x223bf8:("ldc.i4.1",None),
        0x223bf9:("add",None),0x223bfa:("stloc.2",None),0x223bfb:("ldloc.2",None),
        0x223bfc:("ldloc.1",None),0x223bfd:("ldlen",None),0x223bfe:("conv.i4",None),
        0x223bff:("blt",None),0x223c04:("ret",None),
    }
    ins={i.offset:i for i in raw}
    need(all(off in ins and (ins[off].opcode.name,tok(ins[off]))==shape for off,shape in anchors.items()) and
         all(ins[i].operand==target for i,target in ((0x223bc1,0x223bfb),(0x223be6,0x223bf0),
                                                     (0x223beb,0x223bf7),(0x223bff,0x223bc6))),
         "weapon_prefabs_wrong_array_brand_or_loop_flow")


def _prove(md,game,mono_audit):
    t=md.game.net.mdtables
    enum=at(t,"TypeDef",WEAPON&0xffffff)
    owner=at(t,"TypeDef",OWNER&0xffffff)
    need(len(rows(t,"Assembly"))==1 and str(rows(t,"Assembly")[0].Name)=="Assembly-CSharp"
         and type_name(enum)=="Weapon" and table_name(enum.Extends)=="TypeRef" and
         type_name(owner)=="WeaponPrefabs" and game[METHOD]["assembly"]==GAME and
         game[METHOD]["local_signature_hex"]==LOCAL_SIGNATURE,"weapon_prefabs_wrong_original_scope")
    _,ct=signed_mscorlib(md,enum.Extends.row,"System.Enum")
    mono=md.load(md.directory/CLR)
    need(mono.net.mdtables is ct,"weapon_prefabs_wrong_signed_mono_image")
    assembly=at(ct,"Assembly",1)
    raw,_=exact_body(md.game,game,OWNER&0xffffff,METHOD&0xffffff,"Init","20020112a8e4120d")
    need(sha256(b"".join(i.get_bytes() for i in raw)).hexdigest()==
         "238ba2359c247aa998c1d52f7074e8f38d982bd247ef1588f8e8606ae516873f",
         "weapon_prefabs_original_body_unverified")
    verify_flow(raw)
    original=exact_method(t,0x391,ENUM_VALUES&0xffffff,"GetValues","1001001d1e00")
    spec=at(t,"MethodSpec",SPEC&0xffffff)
    need(type_name(at(t,"TypeDef",0x391))=="EnumUtils" and original.Flags.mdStatic and
         table_name(spec.Method)=="MethodDef" and spec.Method.row is original and
         blob(spec.Instantiation).hex()=="0a01118d5c" and
         [g.Number for g in rows(t,"GenericParam") if g.Owner.row is original]==[0],
         "weapon_prefabs_wrong_typed_enum_wrapper")
    for rid,expected in ((0x186,"1e00"),(0x187,"1d1e00")):
        need(blob(at(t,"TypeSpec",rid).Signature).hex()==expected,"weapon_prefabs_wrong_enum_array_cast")
    exact_body(md.game,game,0x391,ENUM_VALUES&0xffffff,"GetValues","1001001d1e00",
               "ldtoken call callvirt brtrue ldstr newobj throw ldtoken call call castclass ret",
               {0:0x1b000186,1:0x0a000366,2:0x0a0004f3,5:0x0a0004f4,7:0x1b000186,
                8:0x0a000366,9:0x0a0004f5,10:0x1b000187},{3:7})
    for rid,cls,name,sig in (
        (0x366,"System.Type","GetTypeFromHandle","0001126d1182ad"),(0x4f3,"System.Type","get_IsEnum","200002"),
        (0x4f4,"System.ArgumentException",".ctor","2001010e"),(0x4f5,"System.Enum","GetValues","0001128235126d"),
        (0x427,"System.Object","ToString","20000e"),(0x491,"System.String","ToLower","20000e"),
        (0x78c,"System.String","Contains","2001020e"),
    ):
        signed_member(t,assembly,rid,cls,name,sig)
    check_mono_values(mono,mono_audit)
    df=at(t,"Field",DICT_FIELD&0xffffff)
    mc=at(t,"MemberRef",DICT_CTOR&0xffffff)
    dt=at(t,"TypeRef",9)
    dc=at(ct,"TypeDef",0xff)
    need(any(e.row is df for e in owner.FieldList) and str(df.Name)=="weapons" and not df.Flags.fdStatic and
         blob(df.Signature).hex()=="06"+DICT_SPEC and table_name(mc.Class)=="TypeSpec" and
         blob(mc.Class.row.Signature).hex()==DICT_SPEC and str(mc.Name)==".ctor" and
         blob(mc.Signature).hex()=="200001" and type_name(dt)==type_name(dc)=="System.Collections.Generic.Dictionary`2"
         and same_assembly(dt.ResolutionScope,assembly,"mscorlib") and
         sorted(g.Number for g in rows(ct,"GenericParam") if g.Owner.row is dc)==[0,1] and
         type_name(at(t,"TypeDef",0xa5d))=="AbstractLevelWeapon",
         "weapon_prefabs_wrong_closed_dictionary_ctor_scope")
    names=read_named_constants(t,enum)
    receipt={"method":METHOD,"owner":OWNER,"local_signature":LOCAL_SIGNATURE,"enum":WEAPON,
             "array_site":ARRAY_SITE,"array_local":1,"array_brand":"Weapon[]","enum_storage":"signed_int32",
             "enum_order":"unsigned_word_order","enum_count":len(names.by_unsigned_value),
             "alias_count":len(names.by_metadata_order)-len({n for _,n in names.by_metadata_order}),
             "enum_wrapper":ENUM_VALUES,"enum_methodspec":SPEC,"array_element_site":0x223bc8,"array_length_site":0x223bfd,
             "dict_field":DICT_FIELD,"dict_ctor":DICT_CTOR,"dict_closed_signature":DICT_SPEC,
             "covers_native_enum_execution":False,"covers_culture_sensitive_filter":False,
             "equal_value_name_order_proven":False,"covers_dictionary_runtime":False}
    return receipt,names


def prove_weapon_prefabs_enum(md,game,mono_audit):
    return _prove(md,game,mono_audit)[0]


def read_private_weapon_prefabs_names(md,game,mono_audit):
    return _prove(md,game,mono_audit)[1]
