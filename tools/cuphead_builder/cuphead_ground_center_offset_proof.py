"""Authenticate the exact original ground-player center offset native route."""
try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name
    from .cuphead_transform_list_proof import GAME, at, exact_method, exact_body
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name
    from cuphead_transform_list_proof import GAME, at, exact_method, exact_body

PHYSICS="UnityEngine.Physics2DModule"
CORE="UnityEngine.CoreModule"
OWNER=0x02000a1d
CENTER=0x06003d5d
SITES=(0x21ce28,0x21ce3b)
GET_COLLIDER=0x06003b1d
GRAVITY=0x06003d8c
MEMBER=0x0a0003b8
WRAPPER=0x060001e5
INJECTED=0x060001f9
SHAPE=("ldarg.0 call ldnull call brfalse call ret ldarg.0 call callvirt ldarg.0 call callvirt "
       "stloc.0 ldloca.s ldfld ldarg.0 call callvirt stloc.1 ldloca.s ldfld ldarg.0 call callvirt "
       "mul ldc.r4 newobj call ret")
EDGES={1:0x06000956,3:0x0a000003,5:0x0a000174,8:0x06000956,9:0x0a000170,
       11:GET_COLLIDER,12:MEMBER,15:0x0a0001fa,17:GET_COLLIDER,18:MEMBER,21:0x0a00022c,
       23:0x06003d58,24:GRAVITY,27:0x0a0001fb,28:0x0a0001fc}


class GroundCenterOffsetProofError(ValueError):
    pass


def need(ok,reason):
    if not ok:
        raise GroundCenterOffsetProofError(reason)


def verify_wrapper_flow(code):
    need(tuple(i.opcode.name for i in code)==("ldarg.0","ldloca.s","call","ldloc.0","ret")
         and getattr(code[1].operand,"index",None)==0
         and getattr(code[2].operand,"value",None)==INJECTED,
         "ground_center_offset_wrapper_flow_unverified")


def verify_vector(md,tables,ref):
    core,value,scope=md.resolve_ref(tables,ref)
    need(scope==CORE and value is at(core,"TypeDef",0x200) and type_name(value)=="UnityEngine.Vector2" and
         md.value_layout(core,value)==(8,4,(),((0,4),(4,4))),"ground_center_offset_vector_abi_unverified")
    fields=[e.row for e in value.FieldList if not e.row.Flags.fdStatic]
    need([(str(f.Name),blob(f.Signature).hex()) for f in fields]==[("x","060c"),("y","060c")],
         "ground_center_offset_vector_words_unverified")
    return value


def linked_member_owner(md,tables,member,expected,name,signature,label):
    # The metadata can contain multiple TypeRef rows for one linked type.
    # Compare their authenticated destination tuples, not game-table RIDs.
    need(str(member.Name)==name and blob(member.Signature).hex()==signature and
         table_name(member.Class)=="TypeRef",label)
    actual_tables,actual_type,actual_scope=md.resolve_ref(tables,member.Class.row)
    target_tables,target_type,target_scope=md.resolve_ref(tables,expected)
    need(actual_tables is target_tables and actual_type is target_type and
         actual_scope==target_scope,label)
    return actual_tables,actual_type,actual_scope


def prove_ground_center_offset(md,game,physics):
    tables=md.game.net.mdtables
    need(game[CENTER]["assembly"]==GAME and str(at(tables,"Assembly",1).Name)=="Assembly-CSharp"
         and type_name(at(tables,"TypeDef",OWNER&0xffffff))=="LevelPlayerController",
         "ground_center_offset_game_owner_unverified")
    raw,_=exact_body(md.game,game,OWNER&0xffffff,CENTER&0xffffff,"get_center","20001121",SHAPE,EDGES,{4:7})
    need(tuple(raw[i].offset for i in (12,18))==SITES and
         game[CENTER]["local_signature_hex"]=="0702112d112d" and
         getattr(raw[14].operand,"index",None)==0 and getattr(raw[20].operand,"index",None)==1,
         "ground_center_offset_original_sites_unverified")
    exact_method(tables,0x9d2,GET_COLLIDER&0xffffff,"get_collider","20001229")
    exact_body(md.game,game,0xa1f,GRAVITY&0xffffff,"get_GravityReversalMultiplier","20000c",
               "ldarg.0 call brfalse ldc.i4.m1 br ldc.i4.1 conv.r4 ret",{1:0x06003d86},{2:5,4:6})
    ref=at(tables,"MemberRef",MEMBER&0xffffff)
    need(str(ref.Name)=="get_offset" and blob(ref.Signature).hex()=="2000112d" and
         table_name(ref.Class)=="TypeRef","ground_center_offset_original_member_unverified")
    # Authenticate the MemberRef's own target below. The return type of
    # get_collider is a different reference (BoxCollider2D).
    pt,owner,scope=md.resolve_ref(tables,ref.Class.row)
    need(scope==PHYSICS and owner is at(pt,"TypeDef",4) and type_name(owner)=="UnityEngine.Collider2D",
         "ground_center_offset_original_unity_scope_unverified")
    box=at(pt,"TypeDef",0x20)
    bp,linked_box,box_scope=md.resolve_ref(tables,at(tables,"TypeRef",10))
    need(bp is pt and linked_box is box and box_scope==PHYSICS and type_name(box)=="UnityEngine.BoxCollider2D" and table_name(box.Extends)=="TypeDef" and
         box.Extends.row is owner,"ground_center_offset_box_inheritance_unverified")
    for rid,name in ((0x1fa,"x"),(0x22c,"y")):
        field=at(tables,"MemberRef",rid)
        linked_member_owner(md,tables,field,at(tables,"TypeRef",11),name,"060c",
                            "ground_center_offset_component_edges_unverified")
    game_vector=verify_vector(md,tables,at(tables,"TypeRef",11))
    need(verify_vector(md,pt,at(pt,"TypeRef",3)) is game_vector,
         "ground_center_offset_linked_vector_mismatch")
    wrapper=exact_method(pt,4,WRAPPER&0xffffff,"get_offset","2000110d")
    injected=exact_method(pt,4,INJECTED&0xffffff,"get_offset_Injected","20010110110d")
    need(wrapper.Flags.mdSpecialName and wrapper.Flags.mdPublic and not wrapper.Flags.mdStatic and
         not wrapper.Flags.mdVirtual and not injected.Flags.mdStatic and not injected.Flags.mdVirtual and
         injected.ImplFlags.miInternalCall and not injected.Rva,
         "ground_center_offset_injected_abi_unverified")
    pe=md.load(md.directory/(PHYSICS+".dll"))
    need(pe.net.mdtables is pt and physics[WRAPPER]["assembly"]==PHYSICS+".dll" and
         physics[WRAPPER]["local_signature_hex"]=="0701110d","ground_center_offset_engine_image_unverified")
    code,_=exact_body(pe,physics,4,WRAPPER&0xffffff,"get_offset","2000110d")
    verify_wrapper_flow(code)
    return {"method":CENTER,"sites":SITES,"member":MEMBER,"collider_getter":GET_COLLIDER,
            "wrapper":WRAPPER,"injected":INJECTED,"gravity_getter":GRAVITY,"vector_bytes":8,
            "covers_runtime_geometry":False}


def prove_ground_center_vector3(md,core_audit):
    """Retain the real zero fallback and the three authored binary32 adds."""
    tables=md.game.net.mdtables
    vector_ref=at(tables,"TypeRef",8)
    core,vector,scope=md.resolve_ref(tables,vector_ref)
    need(scope==CORE and vector is at(core,"TypeDef",0x70) and type_name(vector)=="UnityEngine.Vector3"
         and md.value_layout(core,vector)==(12,4,(),((0,4),(4,4),(8,4))),
         "ground_center_vector3_abi_unverified")
    for rid,name,signature in ((0x174,"get_zero","00001121"),(0x1fb,".ctor","2003010c0c0c"),
                               (0x1fc,"op_Addition","0002112111211121")):
        ref=at(tables,"MemberRef",rid)
        linked_member_owner(md,tables,ref,vector_ref,name,signature,
                            "ground_center_vector3_game_binding_unverified")
    for rid,name,sig in ((0xbe,"x","060c"),(0xbf,"y","060c"),(0xc0,"z","060c"),
                         (0xc1,"zeroVector","061181c0")):
        field=at(core,"Field",rid)
        need(str(field.Name)==name and blob(field.Signature).hex()==sig and
            any(e.row is field for e in vector.FieldList) and
            bool(field.Flags.fdStatic)==(rid==0xc1) and
            (rid!=0xc1 or field.Flags.fdPrivate and field.Flags.fdInitOnly),
            "ground_center_vector3_backing_unverified")
    image=md.load(md.directory/(CORE+".dll"))
    need(image.net.mdtables is core,"ground_center_vector3_source_unverified")
    exact_body(image,core_audit,0x70,0x8c4,".ctor","2003010c0c0c",
        "nop ldarg.0 ldarg.1 stfld ldarg.0 ldarg.2 stfld ldarg.0 ldarg.3 stfld ret",
        {3:0x040000be,6:0x040000bf,9:0x040000c0})
    exact_body(image,core_audit,0x70,0x8f2,"get_zero","00001181c0",
        "nop ldsfld stloc.0 br ldloc.0 ret",{1:0x040000c1},{3:4})
    cold,_=exact_body(image,core_audit,0x70,0x908,".cctor","000001")
    need(len(cold)>5 and all(i.get_bytes().hex()=="2200000000" for i in cold[:3])
         and [(i.opcode.name,getattr(i.operand,"value",None)) for i in cold[3:5]]==
            [("newobj",0x060008c4),("stsfld",0x040000c1)] and
         sum(getattr(i.operand,"value",None)==0x040000c1 for i in cold)==1,
         "ground_center_vector3_zero_constructor_unverified")
    add,_=exact_body(image,core_audit,0x70,0x8fc,"op_Addition","00021181c01181c01181c0",
        "nop "+"ldarga.s ldfld ldarga.s ldfld add "*3+"newobj stloc.0 br ldloc.0 ret",
        {2:0x040000be,4:0x040000be,7:0x040000bf,9:0x040000bf,12:0x040000c0,14:0x040000c0,
         16:0x060008c4},{18:19})
    need(tuple(getattr(add[i].operand,"index",None) for i in (1,3,6,8,11,13))==(0,1,0,1,0,1),
         "ground_center_vector3_add_order_unverified")
    return {"zero":0x060008f2,"zero_bits":(0,0,0),"cctor":0x06000908,"ctor":0x060008c4,"add":0x060008fc}
