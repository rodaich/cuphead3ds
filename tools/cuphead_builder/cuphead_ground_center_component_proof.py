"""Authenticate the original collider and motor typed GetComponent caches."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name
    from .cuphead_transform_list_proof import GAME, at, exact_method, exact_body
    from .cuphead_player_controller_layout import layout_from_metadata as controller_layout
    from .cuphead_player_motor_layout import layout_from_metadata as motor_layout
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name
    from cuphead_transform_list_proof import GAME, at, exact_method, exact_body
    from cuphead_player_controller_layout import layout_from_metadata as controller_layout
    from cuphead_player_motor_layout import layout_from_metadata as motor_layout

CORE="UnityEngine.CoreModule"
WRAPPER=0x06000363
FAST=0x06000362
GETTERS=(
    (0x06003b1d,0x020009d2,"AbstractPlayerController","get_collider","20001229",
     0x040042d0,"_collider",0x211e06,0x2b000087,0x0100000a,"0a011229"),
    (0x06003d58,0x02000a1d,"LevelPlayerController","get_motor","200012a87c",
     0x040044aa,"_motor",0x21cd4c,0x2b000015,0x02000a1f,"0a0112a87c"),
)
BODY="ldarg.0 ldfld ldnull call brfalse ldarg.0 ldarg.0 call stfld ldarg.0 ldfld ret"


class GroundCenterComponentError(ValueError):
    pass


def need(ok,reason):
    if not ok:
        raise GroundCenterComponentError(reason)


def verify_cache_flow(code,site,field,spec):
    expected={1:field,3:0x0a000003,7:spec,8:field,10:field}
    need(" ".join(i.opcode.name for i in code)==BODY and
         all(getattr(code[i].operand,"value",None)==token for i,token in expected.items()) and
         code[4].operand==code[9].offset and code[7].offset==site,
         "ground_center_component_cache_flow_unverified")


def exact_chain(t,child,parents):
    node=at(t,"TypeDef",child)
    for rid,name in parents:
        parent=at(t,"TypeDef",rid)
        need(table_name(node.Extends)=="TypeDef" and node.Extends.row is parent and
             type_name(parent)==name,"ground_center_component_inheritance_unverified")
        node=parent
    return node


def prove_ground_center_components(md,game,core_archive):
    t=md.game.net.mdtables
    need(str(at(t,"Assembly",1).Name)=="Assembly-CSharp","ground_center_component_game_unverified")
    base=((0x9c8,"AbstractPausableComponent"),(0x35c,"AbstractMonoBehaviour"))
    for child in (0xa1d,0xa99,0x9dd):
        exact_chain(t,child,((0x9d2,"AbstractPlayerController"),*base))
    mono=exact_chain(t,0xa1f,((0xa0f,"AbstractLevelPlayerComponent"),(0x9d1,"AbstractPlayerComponent"),
                            (0x3ea,"AbstractCollidableObject"),*base))
    need(table_name(mono.Extends)=="TypeRef","ground_center_component_engine_root_unverified")
    core,root,scope=md.resolve_ref(t,mono.Extends.row)
    need(scope==CORE and
         root is at(core,"TypeDef",0x79) and type_name(root)=="UnityEngine.MonoBehaviour",
         "ground_center_component_engine_root_unverified")
    behaviour=at(core,"TypeDef",0x1e)
    component=exact_chain(core,0x79,((0x1e,"UnityEngine.Behaviour"),(0x28,"UnityEngine.Component")))
    pt,box,physics=md.resolve_ref(t,at(t,"TypeRef",10))
    need(physics=="UnityEngine.Physics2DModule" and box is at(pt,"TypeDef",0x20) and
         type_name(box)=="UnityEngine.BoxCollider2D",
         "ground_center_component_collider_type_unverified")
    collider=exact_chain(pt,0x20,((4,"UnityEngine.Collider2D"),))
    need(table_name(collider.Extends)=="TypeRef","ground_center_component_collider_base_unverified")
    cbase,cbeh,cscope=md.resolve_ref(pt,collider.Extends.row)
    need(cbase is core and cbeh is behaviour and cscope==CORE,
         "ground_center_component_collider_base_unverified")
    source=md.load(md.directory/(CORE+".dll"))
    need(source.net.mdtables is core,"ground_center_component_core_image_unverified")
    wrapper=exact_method(core,0x28,WRAPPER&0xffffff,"GetComponent","3001001e00")
    target=exact_method(core,0x28,FAST&0xffffff,"GetComponentFastPath","200201121d18")
    need(not wrapper.Flags.mdStatic and not wrapper.Flags.mdVirtual and wrapper.Rva and
         not target.Flags.mdStatic and not target.Flags.mdVirtual and not target.Rva and
         target.ImplFlags.miInternalCall and target.ImplFlags.miManaged and
         core_archive[WRAPPER]["assembly"]==CORE+".dll","ground_center_component_fastpath_unverified")
    body,_=exact_body(source,core_archive,0x28,WRAPPER&0xffffff,"GetComponent","3001001e00",
        "nop ldloca.s initobj ldarg.0 ldtoken call ldloca.s ldflda newobj call ldloca.s ldfld stloc.1 br ldloc.1 ret",
        {2:0x1b000005,4:0x1b000001,5:0x0a00000f,7:0x0a000040,8:0x0a000041,9:FAST,11:0x0a000042},{13:14})
    need(all(getattr(body[i].operand,"index",None)==0 for i in (1,6,10)) and
         blob(at(core,"TypeSpec",1).Signature).hex()=="1e00" and
         blob(at(core,"TypeSpec",5).Signature).hex()=="15118480011e00" and
         core_archive[WRAPPER]["local_signature_hex"]=="070215118480011e001e00",
         "ground_center_component_cast_helper_unverified")
    digest=sha256(bytes(md.game.__data__)).hexdigest()
    slots={}
    exact_fields={}
    ctrl=controller_layout(md,digest)
    motor=motor_layout(md,digest)
    for method,owner,title,name,sig,fid,field_name,site,spec_token,target_type,inst in GETTERS:
        need(game[method]["assembly"]==GAME and game[method]["local_signature_hex"]=="" and
             type_name(at(t,"TypeDef",owner&0xffffff))==title,"ground_center_component_original_owner_unverified")
        field=at(t,"Field",fid&0xffffff)
        need(str(field.Name)==field_name and not field.Flags.fdStatic and
             blob(field.Signature).hex()=="0612"+sig[6:] and
             any(e.row is field for e in at(t,"TypeDef",owner&0xffffff).FieldList),
             "ground_center_component_cache_field_unverified")
        code,_=exact_body(md.game,game,owner&0xffffff,method&0xffffff,name,sig)
        verify_cache_flow(code,site,fid,spec_token)
        spec=at(t,"MethodSpec",spec_token&0xffffff)
        need(table_name(spec.Method)=="MemberRef" and blob(spec.Instantiation).hex()==inst,
             "ground_center_component_closed_argument_unverified")
        member=spec.Method.row
        need(table_name(member.Class)=="TypeRef","ground_center_component_member_scope_unverified")
        mt,mowner,library=md.resolve_ref(t,member.Class.row)
        need(str(member.Name)=="GetComponent" and blob(member.Signature).hex()=="3001001e00" and
             mt is core and mowner is component and library==CORE,
             "ground_center_component_member_scope_unverified")
        key=f"0x{fid:08x}"
        value=ctrl["fields"][key]
        shape=ctrl["reference_slot_shapes"][key]
        need(shape=={"shape":"class","raw_type_token":f"0x{target_type:08x}","width":4} and
             value["owner_token"]==f"0x{owner:08x}","ground_center_component_cache_layout_unverified")
        exact_fields[key]=value
        slots[method]={"site":site,"spec":spec_token,"field":fid,"result":target_type,
                       "offset":value["offset"],"payload_bytes":value["object_size"]}
    exact_fields["0x040044bb"]=motor["fields"]["0x040044bb"]
    need(exact_fields["0x040044bb"]["owner_token"]=="0x02000a1f" and
         exact_fields["0x040044bb"]["signature_hex"]=="0602","ground_center_component_gravity_layout_unverified")
    return {"wrapper":WRAPPER,"fast":FAST,"slots":slots,"fields":exact_fields,
            "covers_original_registry_materialization":False}
