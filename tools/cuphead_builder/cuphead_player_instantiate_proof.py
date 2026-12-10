"""Verify original factory generic clone sites; never clone or expose assets here."""
try:
    from .cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from .cuphead_player_find_binding import CORE, FACTORY, CONTROLLER, GAME, checked_method, checked_body, get, need
    from .cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader
except ImportError:
    from cuphead_collision_layout import blob, identity, rows, table_name, type_name
    from cuphead_player_find_binding import CORE, FACTORY, CONTROLLER, GAME, checked_method, checked_body, get, need
    from cuphead_deep_scan import CilMethodBody, _DnfileMethodBodyReader

SITE_TYPES = {
    0x211c9a: (0x282,0x02000a1d,"LevelPlayerController",0x1c8c,0x020004a9,"LevelResources","levelPlayer","12a874"),
    0x211cb4: (0x283,0x02000a99,"PlanePlayerController",0x1c8d,0x020004a9,"LevelResources","planePlayer","12aa64"),
    0x211cce: (0x284,0x020009dd,"ArcadePlayerController",0xd03,0x02000251,"RetroArcadeLevel","playerPrefab","12a774"),
}
SPEC_SIGNATURE = "1001011e001e00"
UNITY_OBJECT, WRAPPER, PRECHECK, CLONE = 0x020000c3, 0x06000fa7, 0x06000fae, 0x06000f82


def site_matches(operand, rid, type_argument):
    return isinstance(operand,dict) and (
        operand.get("kind"),operand.get("table"),operand.get("rid"),operand.get("declaring_symbol"),
        operand.get("scope_assembly"),operand.get("scope_public_key_token"),
        operand.get("signature_hex"),operand.get("instantiation_hex")) == (
        "metadata_token","MethodSpec",rid,"UnityEngine.Object::Instantiate","UnityEngine.CoreModule",
        "",SPEC_SIGNATURE,"0a01"+type_argument)


def prove_player_instantiation(md, tables, game, core):
    origin=checked_method(tables,CONTROLLER,FACTORY,"AbstractPlayerController","Create",
                          "000312a74811ab20112d11ab40",True)
    ops,raw=checked_body(md.game,origin,game[FACTORY],"000312a74811ab20112d11ab40",
                         "Create",GAME,"070112a748",{},keep_raw=True)
    positions={i["offset"]:idx for idx,i in enumerate(ops)}
    td=rows(tables,"TypeDef")
    controller=get(td,CONTROLLER)
    member=None
    for offset,(rid,tag,typename,fid,owner,owner_name,field_name,signature) in SITE_TYPES.items():
        at=positions.get(offset,-1)
        need(at>0 and at+1<len(ops) and tuple(i["opcode"] for i in ops[at-1:at+2])==
             ("ldfld","call","stloc.0") and site_matches(ops[at]["operand"],rid,signature)
             and getattr(raw[at].operand,"value",None)==(0x2b000000|rid)
             and getattr(raw[at-1].operand,"value",None)==(0x04000000|fid),"player_clone_factory_site_changed")
        exact,owner_row=get(td,tag),get(td,owner)
        f=get(rows(tables,"Field"),fid)
        need(type_name(exact)==typename and table_name(exact.Extends)=="TypeDef" and exact.Extends.row is controller
             and type_name(owner_row)==owner_name and any(edge.row is f for edge in owner_row.FieldList)
             and not f.Flags.fdStatic and str(f.Name)==field_name and blob(f.Signature).hex()=="06"+signature,
             "player_clone_wrong_typed_prototype_field")
        spec=get(rows(tables,"MethodSpec"),rid)
        need(blob(spec.Instantiation).hex()=="0a01"+signature and table_name(spec.Method)=="MemberRef"
             and (member is None or spec.Method.row is member),"player_clone_wrong_generic_target")
        member=spec.Method.row
    need(str(member.Name)=="Instantiate" and blob(member.Signature).hex()==SPEC_SIGNATURE
         and table_name(member.Class)=="TypeRef" and type_name(member.Class.row)=="UnityEngine.Object",
         "player_clone_wrong_engine_member")
    engine,obj,scope=md.resolve_ref(tables,member.Class.row)
    need(scope=="UnityEngine.CoreModule" and obj is get(rows(engine,"TypeDef"),UNITY_OBJECT),
         "player_clone_wrong_core_owner")
    unity_pe=md.load(md.directory/CORE)
    wrapper=checked_method(engine,UNITY_OBJECT,WRAPPER,"UnityEngine.Object","Instantiate",SPEC_SIGNATURE,True)
    guard=checked_method(engine,UNITY_OBJECT,PRECHECK,"UnityEngine.Object","CheckNullArgument","0002011c0e",True)
    clone=checked_method(engine,UNITY_OBJECT,CLONE,"UnityEngine.Object","Internal_CloneSingle",
                         "000112830c12830c",True)
    need(not clone.Rva and clone.ImplFlags.miInternalCall,"player_clone_expected_engine_only_boundary")
    seq=checked_body(unity_pe,wrapper,core[WRAPPER],SPEC_SIGNATURE,"Instantiate",CORE,"07011e00",
                     {2:0x1b000001,4:PRECHECK,6:0x1b000001,7:CLONE,8:0x1b000001})
    need(tuple(i["opcode"] for i in seq)==("nop","ldarg.0","box","ldstr","call","ldarg.0",
             "box","call","unbox.any","stloc.0","br","ldloc.0","ret")
         and seq[10]["operand"]==seq[11]["offset"]
         and blob(get(rows(engine,"TypeSpec"),0x1b000001).Signature)==b"\x1e\x00",
         "player_clone_generic_wrapper_changed")
    null_body=CilMethodBody(_DnfileMethodBodyReader(unity_pe,guard))
    guard_ops=null_body.instructions
    need(not null_body.exception_handlers and not null_body.local_var_sig_tok and
         tuple(i.opcode.name for i in guard_ops)==("nop","ldarg.0","brtrue","ldarg.1","newobj","throw","ret")
         and guard_ops[2].operand==guard_ops[6].offset
         and getattr(guard_ops[4].operand,"value",None)==0x0a00002c,"player_clone_null_guard_changed")
    exc=get(rows(engine,"MemberRef"),0x0a00002c)
    need(str(exc.Name)==".ctor" and blob(exc.Signature).hex()=="2001010e"
         and table_name(exc.Class)=="TypeRef" and type_name(exc.Class.row)=="System.ArgumentException",
         "player_clone_wrong_null_exception")
    reference=exc.Class.row.ResolutionScope
    need(table_name(reference)=="AssemblyRef" and str(reference.row.Name)=="mscorlib"
         and blob(reference.row.PublicKey).hex()=="b77a5c561934e089",
         "player_clone_wrong_clr_exception_scope")
    runtime=md.load(md.directory/"mscorlib.dll").net.mdtables
    clr=rows(runtime,"Assembly")
    need(len(clr)==1 and identity(clr[0])==identity(reference.row)
         and sum(type_name(entry)=="System.ArgumentException" for entry in rows(runtime,"TypeDef"))==1,
         "player_clone_unlinked_clr_exception_scope")
    return {offset:(rid,tag) for offset,(rid,tag,*_) in SITE_TYPES.items()}
