"""Verify authenticated CharmCurse weapon-array initialization and use in LevelInit.

The public proof returns structure only. The separate private extraction API
returns the exact PE-backed bytes to an authorized builder, not to logs.
"""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name, CilMethodBody, _DnfileMethodBodyReader
    from .cuphead_levels_values_proof import signed_member
    from .cuphead_player_manager_store_proof import body_code_bytes
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_puzzle_random_proof import prove_original_puzzle_random
    from .cuphead_player_motor_layout import prove_signed_base
    from .cuphead_transform_list_proof import CLR, GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name, CilMethodBody, _DnfileMethodBodyReader
    from cuphead_levels_values_proof import signed_member
    from cuphead_player_manager_store_proof import body_code_bytes
    from cuphead_playerdata_layout import signed_mscorlib
    from cuphead_puzzle_random_proof import prove_original_puzzle_random
    from cuphead_player_motor_layout import prove_signed_base
    from cuphead_transform_list_proof import CLR, GAME, at, exact_body, exact_method

METHOD,OWNER,FIELD,CCTOR=0x06003E6D,0x02000A39,0x04001216,0x06000887
LOCAL_SIGNATURE="070212903c1d08"
RVA_FIELD,INIT_MEMBER,INT32_TYPE=0x0400576D,0x0A000036,0x01000090
RNG=0x0A000172
SITES=(0x222B51,0x222B5B,0x222B5D,0x222B62)
LENGTH=9
WIDTH=4
EXPECTED_ACCESS={CCTOR:((0x78828,"stsfld"),),METHOD:((SITES[0],"ldsfld"),),
                 0x06003e7f:((0x2231a4,"ldsfld"),)}


class WeaponLevelInitProofError(ValueError):
    pass


def need(ok,tag):
    if not ok:
        raise WeaponLevelInitProofError(tag)


def tok(i):
    return getattr(i.operand,"value",None)


def flow(il,ctor):
    need(tuple((i.offset,i.opcode.name,tok(i)) for i in il[6:35])==(
         (0x222b2a,"stloc.0",None),(0x222b2b,"ldloc.0",None),(0x222b2c,"ldfld",0x040017fa),
         (0x222b31,"ldc.i4",None),(0x222b36,"bne.un",None),(0x222b3b,"ldarg.0",None),
         (0x222b3c,"call",0x06003cdd),(0x222b41,"callvirt",0x06003b11),
         (0x222b46,"callvirt",0x06004299),(0x222b4b,"ldc.i4.m1",None),(0x222b4c,"ble",None),
         (0x222b51,"ldsfld",FIELD),(0x222b56,"stloc.1",None),(0x222b57,"ldarg.0",None),
         (0x222b58,"ldloc.1",None),(0x222b59,"ldc.i4.0",None),(0x222b5a,"ldloc.1",None),
         (0x222b5b,"ldlen",None),(0x222b5c,"conv.i4",None),(0x222b5d,"call",RNG),
         (0x222b62,"ldelem.i4",None),(0x222b63,"stfld",0x04004574),(0x222b68,"br",None),
         (0x222b6d,"ldarg.0",None),(0x222b6e,"ldloc.0",None),(0x222b6f,"ldfld",0x040017f7),
         (0x222b74,"stfld",0x04004574),(0x222b79,"ldarg.0",None),(0x222b7a,"ldfld",0x0400456d))
         and il[10].operand==il[16].operand==0x222b6d and il[28].operand==0x222b79,
         "weapon_levelinit_cursed_branch_or_slot_flow_unverified")
    need(tuple((i.offset,i.opcode.name,tok(i)) for i in ctor[6:12])==(
         (0x78816,"ldc.i4.s",None),(0x78818,"newarr",INT32_TYPE),(0x7881d,"dup",None),
         (0x7881e,"ldtoken",RVA_FIELD),(0x78823,"call",INIT_MEMBER),(0x78828,"stsfld",FIELD))
         and ctor[6].operand==LENGTH and il[9].operand==ctor[4].operand,
         "weapon_levelinit_cctor_initialization_order_unverified")


def pin(pe,audit,owner,method,name,sig,digest):
    il,_=exact_body(pe,audit,owner,method&0xffffff,name,sig)
    need(sha256(b"".join(i.get_bytes() for i in il)).hexdigest()==digest,
         "weapon_levelinit_original_il_fingerprint_unverified")
    return il


def direct_accesses(pe):
    t=pe.net.mdtables
    wanted=FIELD.to_bytes(4,"little")
    actual={}
    for rid,m in enumerate(rows(t,"MethodDef"),1):
        if not m.Rva or not m.ImplFlags.miIL or m.Flags.mdPinvokeImpl or wanted not in body_code_bytes(pe,int(m.Rva)):
            continue
        il=CilMethodBody(_DnfileMethodBodyReader(pe,m)).instructions
        hits=tuple((i.offset,i.opcode.name) for i in il if tok(i)==FIELD)
        if hits:
            actual[0x06000000|rid]=hits
    need(actual==EXPECTED_ACCESS,"weapon_levelinit_static_alias_or_writer_unverified")
    return actual


def validate_rva_carrier(t,carrier,value,slot):
    """Verify the exact compiler-generated opaque fixed-size CLI value carrier."""
    need(type_name(carrier)=="<PrivateImplementationDetails>" and
         str(value.TypeName)=="$ArrayType=36" and sum(e.row is slot for e in carrier.FieldList)==1,
         "weapon_levelinit_rva_carrier_identity_unverified")
    need([n.EnclosingClass.row for n in rows(t,"NestedClass") if n.NestedClass.row is value]==[carrier],
         "weapon_levelinit_rva_nested_owner_unverified")
    f=slot.Flags
    need(blob(slot.Signature).hex()=="0611b414" and f.fdStatic and f.fdInitOnly and f.fdHasFieldRVA and
         not f.fdLiteral and not f.fdHasDefault,
         "weapon_levelinit_rva_handle_signature_or_flags_unverified")
    # ECMA-335 II.22.8 permits ClassLayout on Sequential as well as Explicit
    # TypeDefs. This compiler-owned blob is an empty, sized value carrier:
    # there are no fields for either layout to reposition, and ClassSize is
    # the authored width. Do not validate it like a managed record.
    flags=value.Flags
    need(not flags.tdAutoLayout and bool(flags.tdSequentialLayout)!=bool(flags.tdExplicitLayout) and
         not value.FieldList,
         "weapon_levelinit_rva_opaque_value_shape_unverified")
    layouts=[r for r in rows(t,"ClassLayout") if r.Parent.row is value]
    need(len(layouts)==1 and layouts[0].ClassSize==LENGTH*WIDTH and
         layouts[0].PackingSize in (0,1,2,4,8,16,32,64,128),
         "weapon_levelinit_rva_value_size_unverified")


def checked_pe_file_backing(pe,rva):
    size=LENGTH*WIDTH
    need(type(rva) is int and rva>0,"weapon_levelinit_rva_location_unverified")
    section=pe.get_section_by_rva(rva)
    need(section is not None and section.VirtualAddress<=rva and
         rva+size<=section.VirtualAddress+section.SizeOfRawData and section.PointerToRawData>0,
         "weapon_levelinit_rva_data_not_file_backed")
    # Reject read-through into another section/overlay or synthetic virtual
    # zero-padding. pefile's translated span must be the exact raw file span.
    offset=section.PointerToRawData+(rva-section.VirtualAddress)
    need(pe.get_offset_from_rva(rva)==offset and pe.get_offset_from_rva(rva+size-1)==offset+size-1 and
         offset+size<=len(pe.__data__),
         "weapon_levelinit_rva_file_span_unverified")
    need(pe.get_data(rva,size)==pe.__data__[offset:offset+size],"weapon_levelinit_rva_mapping_unverified")
    return rva


def private_data_span(md,t):
    carrier=at(t,"TypeDef",0xcf8)
    value=at(t,"TypeDef",0xd05)
    slot=at(t,"Field",RVA_FIELD&0xffffff)
    validate_rva_carrier(t,carrier,value,slot)
    prove_signed_base(md,value,"ValueType")
    rvas=[int(r.Rva) for r in rows(t,"FieldRva") if r.Field.row is slot]
    need(len(rvas)==1,"weapon_levelinit_rva_location_unverified")
    return checked_pe_file_backing(md.game,rvas[0])


def _prove_weapon_levelinit(md,methods,core_audit,*,consumer_only):
    pe=md.game
    t=pe.net.mdtables
    owner,curse=(at(t,"TypeDef",rid) for rid in (OWNER&0xffffff,0x304))
    field=at(t,"Field",FIELD&0xffffff)
    f=field.Flags
    need(len(rows(t,"Assembly"))==1 and str(rows(t,"Assembly")[0].Name)=="Assembly-CSharp" and
         type_name(owner)=="LevelPlayerWeaponManager" and type_name(curse)=="CharmCurse" and
         str(field.Name)=="availableWeaponIDs" and blob(field.Signature).hex()=="061d08" and
         f.fdPublic and f.fdStatic and f.fdInitOnly and not f.fdHasFieldRVA and not f.fdLiteral and
         any(e.row is field for e in curse.FieldList) and not any(str(m.Name)=="availableWeaponIDs" and
               blob(m.Signature).hex()=="061d08" for m in rows(t,"MemberRef")),
         "weapon_levelinit_wrong_original_static_scope")
    c=exact_method(t,0x304,CCTOR&0xffffff,".cctor","000001")
    need(c.Flags.mdStatic and c.Flags.mdRTSpecialName and c.Flags.mdSpecialName and
         c.ImplFlags.miManaged and c.ImplFlags.miIL and methods[CCTOR]["assembly"]==GAME and
         sum(str(e.row.Name)==".cctor" for e in curse.MethodList)==1 and methods[METHOD]["assembly"]==GAME and
         methods[METHOD]["local_signature_hex"]==LOCAL_SIGNATURE,"weapon_levelinit_original_local_or_cctor_unverified")
    il=pin(pe,methods,OWNER&0xffffff,METHOD,"LevelInit","20010111ab20",
           "c1826b4f882b3962cfc23051b494f6474dad8a46d1ec82e1d3ef0d6b21956f10")
    ci=pin(pe,methods,0x304,CCTOR,".cctor","000001",
           "24b205537044ee3cf37dd0447d59fc05c6cf6315c719432555d876ca54f8b7b1")
    flow(il,ci)
    ints,clr_t=signed_mscorlib(md,at(t,"TypeRef",INT32_TYPE&0xffffff),"System.Int32")
    need(type_name(ints)=="System.Int32","weapon_levelinit_original_array_element_unverified")
    mono=md.load(md.directory/CLR)
    need(mono.net.mdtables is clr_t,"weapon_levelinit_signed_mono_image_unverified")
    uses=direct_accesses(pe)
    random=prove_original_puzzle_random(md,methods,core_audit)
    need(random["member"]==RNG,"weapon_levelinit_unlinked_rng")
    checked={"method":METHOD,"owner":OWNER,"local_signature":LOCAL_SIGNATURE,"array_local":1,
        "array_field":FIELD,"cctor":CCTOR,"length":LENGTH,"sites":SITES,"rva_field":RVA_FIELD,
        "initialization_byte_count":LENGTH*WIDTH,"rng_member":RNG,"rng_wrapper":random["wrapper"],
        "rng_native":random["native_draw"],"raw_field_accesses":uses,"covers_native_rng":False,
        "covers_cctor_execution":False,"covers_live_array_mutation":False}
    if consumer_only:
        # Compiling the consumer does not authorize publishing static state.
        # The generated native getter still rejects an unenrolled array.
        return {**checked,"initializer_verified":False}
    signed_member(t,at(clr_t,"Assembly",1),INIT_MEMBER&0xffffff,
                  "System.Runtime.CompilerServices.RuntimeHelpers","InitializeArray","000201128235118239")
    need(type_name(at(clr_t,"TypeDef",0x61))=="System.Runtime.CompilerServices.RuntimeHelpers",
         "weapon_levelinit_signed_initializer_owner_unverified")
    wrapper=exact_method(clr_t,0x61,0x6c1,"InitializeArray","0002011280a41180ec")
    native=exact_method(clr_t,0x61,0x6c0,"InitializeArray","0002011280a418")
    need(wrapper.Flags.mdStatic and native.Flags.mdStatic and wrapper.Rva and not native.Rva and
         native.ImplFlags.miManaged and native.ImplFlags.miInternalCall,
         "weapon_levelinit_signed_initializer_boundary_unverified")
    wrap=CilMethodBody(_DnfileMethodBodyReader(mono,wrapper))
    need(not wrap.exception_handlers and sha256(b"".join(i.get_bytes() for i in wrap.instructions)).hexdigest()==
         "98a4a7ed67d7ec0acfb457cbfa9c82de20b064126fd8a3519b4c3d338c719ca4" and
         wrap.instructions[-2].opcode.name=="call" and tok(wrap.instructions[-2])==0x060006c0,
         "weapon_levelinit_signed_initializer_wrapper_unverified")
    private_data_span(md,t)
    return {**checked,"initializer_verified":True,"initializer_member":INIT_MEMBER,
            "initializer":0x060006c1,"initializer_native":0x060006c0}


def prove_player_weapon_levelinit_consumer(md,methods,core_audit):
    """Prove CIL read scope and stack semantics, not loading of private static data."""
    return _prove_weapon_levelinit(md,methods,core_audit,consumer_only=True)


def prove_player_weapon_levelinit(md,methods,core_audit):
    """Prove both the consumer and the exact original InitializeArray input path."""
    return _prove_weapon_levelinit(md,methods,core_audit,consumer_only=False)


def extract_private_weapon_init_bytes(md,methods,core_audit):
    """Authorized private builder only: exact serialized Int32 words as bytes."""
    prove_player_weapon_levelinit(md,methods,core_audit)
    rva=private_data_span(md,md.game.net.mdtables)
    raw=md.game.get_data(rva,LENGTH*WIDTH)
    need(len(raw)==LENGTH*WIDTH,"weapon_levelinit_private_data_short_read")
    return raw
