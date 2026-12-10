"""Link the authored PlayerDeathEffect factory to its exact typed clone boundary."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from .cuphead_player_startdead_proof import check_prefix
    from .cuphead_player_instantiate_proof import SPEC_SIGNATURE, WRAPPER, PRECHECK, CLONE
    from .cuphead_transform_list_proof import CORE, CLR, GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from cuphead_player_startdead_proof import check_prefix
    from cuphead_player_instantiate_proof import SPEC_SIGNATURE, WRAPPER, PRECHECK, CLONE
    from cuphead_transform_list_proof import CORE, CLR, GAME, at, exact_body, exact_method

OWNER, FACTORY, INIT, START_DEAD = 0x02000A09,0x06003CAB,0x06003CB3,0x06003D66
SPEC, SITE = 0x2B000293,0x1C8B05
SIG="200612a82411ab2012ab24112d0811ab4002"
INIT_SIG="20060111ab2012ab24112d0811ab4002"
GET_NAME,SET_NAME,EMPTY,REPLACE=0x0A000160,0x0A00042B,0x0A00000E,0x0A00042A
FIELD=0x040044AF


class DeathFactoryProofError(ValueError):
    pass


def need(ok,tag):
    if not ok:
        raise DeathFactoryProofError(tag)


def tok(i):
    return getattr(i.operand,"value",None)


def validate_factory_flow(il):
    need(tuple((i.opcode.name,tok(i)) for i in il)==(
            ("ldarg.0",None),("call",SPEC),("stloc.0",None),("ldloc.0",None),("ldloc.0",None),
            ("callvirt",GET_NAME),("ldstr",0x70018462),("ldsfld",EMPTY),("callvirt",REPLACE),("callvirt",SET_NAME),
            ("ldloc.0",None),("ldarg.1",None),("ldarg.2",None),("ldarg.3",None),
            ("ldarg.s",None),("ldarg.s",None),("ldarg.s",None),("callvirt",INIT),("ldloc.0",None),("ret",None)) and
         il[1].offset==SITE and [i.get_bytes().hex() for i in il[14:17]]==["0e04","0e05","0e06"],
         "player_death_factory_wrong_clone_or_argument_flow")


def original_body(pe,audit,owner,rid,name,sig,digest):
    il,_=exact_body(pe,audit,owner,rid,name,sig)
    need(sha256(b"".join(i.get_bytes() for i in il)).hexdigest()==digest,
         "player_death_factory_wrong_original_body_fingerprint")
    return il


def member(t,token,name,sig,owner):
    m=at(t,"MemberRef",token&0xffffff)
    need(str(m.Name)==name and blob(m.Signature).hex()==sig and table_name(m.Class)=="TypeRef" and
         type_name(m.Class.row)==owner,"player_death_factory_wrong_scoped_member")
    return m


def signed_clr(md,ref,name):
    link=ref.ResolutionScope
    clr=md.load(md.directory/CLR).net.mdtables
    asm=rows(clr,"Assembly")
    need(table_name(link)=="AssemblyRef" and str(link.row.Name)=="mscorlib" and
         identity(link.row)[-1]==bytes.fromhex("b77a5c561934e089") and len(asm)==1 and
         identity(asm[0])==identity(link.row) and
         sum(type_name(c)==name for c in rows(clr,"TypeDef"))==1,
         "player_death_factory_wrong_linked_clr")
    return clr


def prove_player_death_factory(md,game,core_audit):
    t=md.game.net.mdtables
    effect=at(t,"TypeDef",OWNER&0xffffff)
    creator=exact_method(t,OWNER&0xffffff,FACTORY&0xffffff,"Create",SIG)
    init=exact_method(t,OWNER&0xffffff,INIT&0xffffff,"Init",INIT_SIG)
    need(len(rows(t,"Assembly"))==1 and str(rows(t,"Assembly")[0].Name)=="Assembly-CSharp" and
         game[FACTORY]["assembly"]==GAME and game[INIT]["assembly"]==GAME and
         game[FACTORY].get("local_signature_hex")=="070112a824" and
         type_name(effect)=="PlayerDeathEffect" and not effect.Flags.tdAbstract and
         all(m.Rva and not m.Flags.mdStatic and not m.Flags.mdVirtual and not m.Flags.mdAbstract and
             m.ImplFlags.miManaged and m.ImplFlags.miIL for m in (creator,init)),
         "player_death_factory_wrong_original_type_or_flags")
    src=original_body(md.game,game,OWNER&0xffffff,FACTORY&0xffffff,"Create",SIG,
                     "1ba6c28201735aef0181e42a12c93c9d84776545af2b50f4a0a92684c8163409")
    validate_factory_flow(src)
    literal=md.game.net.user_strings.get(0x018462)
    need(getattr(literal,"value",None)=="(Clone)" and
         game[FACTORY]["instructions"][6].get("operand")=={"kind":"string","value":"(Clone)"},
         "player_death_factory_wrong_original_name_literal")
    dead,_=exact_body(md.game,game,0xa1d,START_DEAD&0xffffff,"StartDead","200001")
    check_prefix(dead)
    need(tuple((i.offset,i.opcode.name,tok(i)) for i in dead if tok(i) in (FACTORY,FIELD))==
         ((0x21d230,"ldfld",FIELD),(0x21d254,"callvirt",FACTORY)),
         "player_death_factory_wrong_original_consumer")
    prefab=at(t,"Field",FIELD&0xffffff)
    need(any(e.row is prefab for e in at(t,"TypeDef",0xa1d).FieldList) and
         str(prefab.Name)=="deathEffect" and not prefab.Flags.fdStatic and blob(prefab.Signature).hex()=="0612a824",
         "player_death_factory_wrong_original_prefab_field")
    spec=at(t,"MethodSpec",SPEC&0xffffff)
    need(blob(spec.Instantiation).hex()=="0a0112a824" and table_name(spec.Method)=="MemberRef",
         "player_death_factory_wrong_closed_generic")
    instantiate=spec.Method.row
    need(str(instantiate.Name)=="Instantiate" and blob(instantiate.Signature).hex()==SPEC_SIGNATURE and
         table_name(instantiate.Class)=="TypeRef" and type_name(instantiate.Class.row)=="UnityEngine.Object",
         "player_death_factory_wrong_generic_target")
    core,engine_object,module=md.resolve_ref(t,instantiate.Class.row)
    need(module=="UnityEngine.CoreModule" and engine_object is at(core,"TypeDef",0xc3),
         "player_death_factory_wrong_instantiation_core_scope")
    local_base=at(t,"TypeDef",0x35c)
    need(table_name(effect.Extends)=="TypeDef" and effect.Extends.row is local_base and
         type_name(local_base)=="AbstractMonoBehaviour" and table_name(local_base.Extends)=="TypeRef",
         "player_death_factory_wrong_effect_base")
    c,mono,module=md.resolve_ref(t,local_base.Extends.row)
    need(c is core and module=="UnityEngine.CoreModule" and type_name(mono)=="UnityEngine.MonoBehaviour",
         "player_death_factory_wrong_effect_engine_scope")
    parent=mono
    for rid,name in ((0x1e,"UnityEngine.Behaviour"),(0x28,"UnityEngine.Component"),(0xc3,"UnityEngine.Object")):
        expected=at(core,"TypeDef",rid)
        need(table_name(parent.Extends)=="TypeDef" and parent.Extends.row is expected and type_name(expected)==name,
             "player_death_factory_wrong_effect_engine_inheritance")
        parent=expected
    for tok_,name,signature,rid in ((GET_NAME,"get_name","20000e",0xf8f),(SET_NAME,"set_name","2001010e",0xf90)):
        m=member(t,tok_,name,signature,"UnityEngine.Object")
        l,o,s=md.resolve_ref(t,m.Class.row)
        target=exact_method(core,0xc3,rid,name,signature)
        need(l is core and o is engine_object and s=="UnityEngine.CoreModule" and not target.Rva and
             target.ImplFlags.miInternalCall and not target.Flags.mdStatic and not target.Flags.mdVirtual,
             "player_death_factory_wrong_name_icall")
    empty=member(t,EMPTY,"Empty","060e","System.String")
    replace=member(t,REPLACE,"Replace","20020e0e0e","System.String")
    need(empty.Class.row is replace.Class.row,"player_death_factory_wrong_string_owner")
    signed_clr(md,replace.Class.row,"System.String")
    pe=md.load(md.directory/CORE)
    need(pe.net.mdtables is core,"player_death_factory_wrong_engine_image")
    wrapper=exact_method(core,0xc3,WRAPPER&0xffffff,"Instantiate",SPEC_SIGNATURE)
    generic=[g for g in rows(core,"GenericParam") if g.Owner.row is wrapper]
    need(wrapper.Flags.mdStatic and len(generic)==1 and generic[0].Number==0,
         "player_death_factory_wrong_generic_arity")
    constraint=[g.Constraint for g in rows(core,"GenericParamConstraint") if g.Owner.row is generic[0]]
    need(len(constraint)==1 and table_name(constraint[0])=="TypeDef" and constraint[0].row is engine_object,
         "player_death_factory_wrong_generic_constraint")
    clone=exact_method(core,0xc3,CLONE&0xffffff,"Internal_CloneSingle","000112830c12830c")
    need(clone.Flags.mdStatic and not clone.Rva and clone.ImplFlags.miInternalCall and
         core_audit[WRAPPER]["assembly"]==CORE and core_audit[PRECHECK]["assembly"]==CORE,
         "player_death_factory_wrong_clone_icall")
    projection=original_body(pe,core_audit,0xc3,WRAPPER&0xffffff,"Instantiate",SPEC_SIGNATURE,
                             "2466147c9276fda5f3d7472817a6cda9b2f3ff25a5b3386171f5fe7b7173d030")
    guard=original_body(pe,core_audit,0xc3,PRECHECK&0xffffff,"CheckNullArgument","0002011c0e",
                        "e5b96cf9499d3c0524bcee855acbd461eac0980620e79eb7d9f544e16d43802b")
    exc=member(core,0x0A00002C,".ctor","2001010e","System.ArgumentException")
    signed_clr(md,exc.Class.row,"System.ArgumentException")
    need(tuple((i.opcode.name,tok(i)) for i in projection if i.opcode.name=="call")==
         (("call",PRECHECK),("call",CLONE)) and
         tuple(i.opcode.name for i in guard)==("nop","ldarg.0","brtrue","ldarg.1","newobj","throw","ret") and
         guard[2].operand==guard[6].offset and tok(guard[4])==0x0A00002C,
         "player_death_factory_wrong_generic_native_route")
    return {"factory":FACTORY,"type":OWNER,"template_field":FIELD,"instantiate_site":SITE,
            "method_spec":SPEC,"wrapper":WRAPPER,"null_check":PRECHECK,"native_clone":CLONE,
            "name_get":GET_NAME,"name_set":SET_NAME,"name_replace":REPLACE,"name_empty":EMPTY,
            "init":INIT,"init_site":0x1c8b30,
            "covers_prefab_materialization":False,"covers_factory_execution":False}
