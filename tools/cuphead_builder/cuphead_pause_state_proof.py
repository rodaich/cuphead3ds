"""Prove the original PauseManager.state slot, not Pause/Unpause side effects."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name, CilMethodBody, _DnfileMethodBodyReader
    from .cuphead_player_manager_store_proof import body_code_bytes
    from .cuphead_player_mugman_flag_proof import verify_flag_field
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_playerdata_list_proof import prove_mono_storage
    from .cuphead_transform_list_proof import CLR, GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name, CilMethodBody, _DnfileMethodBodyReader
    from cuphead_player_manager_store_proof import body_code_bytes
    from cuphead_player_mugman_flag_proof import verify_flag_field
    from cuphead_playerdata_layout import signed_mscorlib
    from cuphead_playerdata_list_proof import prove_mono_storage
    from cuphead_transform_list_proof import CLR, GAME, at, exact_body, exact_method

OWNER, ENUM, FIELD = 0x020009CA, 0x020009CB, 0x040042A4
RESET, PAUSE, UNPAUSE, TOGGLE, CCTOR = 0x06003AE6,0x06003AE9,0x06003AEA,0x06003AEB,0x06003AED
WRITES={RESET:(0x21098c,0),PAUSE:(0x2109c9,1),UNPAUSE:(0x210a54,0)}
READS={0x06003d64:(0x21d157,),0x06004105:(0x233a73,),PAUSE:(0x2109bc,),
       UNPAUSE:(0x210a48,),TOGGLE:(0x210ac1,)}
SOURCES=(
    (0x9ca,RESET,"Reset","000001","542d691aff826c8b802d6a36ef8a0c005fcc623219a8b545ebca7fa1487c621d",None),
    (0x9ca,PAUSE,"Pause","000001","325af095c6feac18d52fc5b07fb4c1f4e306ade406f4351e889602bcd6f2c571",(55,91,91,105)),
    (0x9ca,UNPAUSE,"Unpause","000001","6b3cef0b7c753dbcf52ca1628077575e5a92740a12491892911adbd86a354d93",(44,80,80,94)),
    (0x9ca,TOGGLE,"Toggle","000001","c5bcb3e428ceda7f7a69b12d26d9c4044741911a25b9742df5327aad62c6b4cb",None),
    (0x9ca,CCTOR,".cctor","000001","b76ca4cc70e13de75be9a057629cf54d9e45d4372863bb50c0ac2b2f05405dd8",None),
    (0xa1d,0x06003d64,"OnDeath","20010111ab20","f9a447cef068b192244bfd372a7ef3ff7a6759af2e17ef9b901132c07e645355",None),
    (0xa99,0x06004105,"OnDeath","20010111ab20","a57cdee9c5b9f330c245e64605b2dabe592b93fa077f4f56b790974e67b7cd2f",None),
)


def need(ok,label):
    if not ok:
        raise ValueError(label)


def token(i):
    return getattr(i.operand,"value",None)


def read_uses(pe,tables,field=FIELD):
    result={}
    for rid,m in enumerate(rows(tables,"MethodDef"),1):
        if m.Rva and m.ImplFlags.miIL and not m.Flags.mdPinvokeImpl and field.to_bytes(4,"little") in body_code_bytes(pe,int(m.Rva)):
            source=CilMethodBody(_DnfileMethodBodyReader(pe,m)).instructions
            direct=tuple((i.offset,i.opcode.name) for i in source if token(i)==field)
            if direct:
                result[0x06000000|rid]=direct
    return result


def audit_uses(game):
    result={}
    for method,record in game.items():
        found=[]
        for i in record.get("instructions") or ():
            op=i.get("operand")
            if isinstance(op,dict) and op.get("table")=="Field" and op.get("rid")==FIELD&0xffffff:
                need((op.get("kind"),op.get("declaring_type_token"),op.get("symbol"))==
                     ("metadata_token","0x020009ca","PauseManager::state"),
                     "pause_state_wrong_audited_scope")
                found.append((i["offset"],i["opcode"]))
        if found:
            result[method]=tuple(found)
    return result


def verify_uses(actual,audit):
    need(actual==audit and CCTOR not in actual,"pause_state_raw_use_set_disagrees")
    need(all(op in ("ldsfld","stsfld") for uses in actual.values() for _,op in uses) and
         {m:site for m,uses in actual.items() for site,op in uses if op=="stsfld"}==
         {m:v[0] for m,v in WRITES.items()} and
         sum(op=="stsfld" for uses in actual.values() for _,op in uses)==len(WRITES),
         "pause_state_unverified_write_or_address")
    for method,sites in READS.items():
        need(tuple(site for site,op in actual.get(method,()) if op=="ldsfld")==sites,
             "pause_state_scoped_read_changed")


def checked_sources(md,table,game):
    out={}
    for owner,method,name,sig,digest,eh in SOURCES:
        target=exact_method(table,owner,method&0xffffff,name,sig)
        record=game[method]
        need(record.get("assembly")==GAME and bool(target.Flags.mdStatic)==(name!="OnDeath")
             and bool(target.Flags.mdVirtual)==(name=="OnDeath") and not target.Flags.mdAbstract
             and target.ImplFlags.miManaged and target.ImplFlags.miIL and target.Rva,
             "pause_state_wrong_source_method")
        if eh is None:
            code,_=exact_body(md.game,game,owner,method&0xffffff,name,sig)
        else:
            body=CilMethodBody(_DnfileMethodBodyReader(md.game,target))
            code=body.instructions
            observed=[(h.try_start,h.try_end,h.handler_start,h.handler_end) for h in body.exception_handlers]
            audit_eh=[dict(handler_type="2",try_start=eh[0],try_end=eh[1],handler_start=eh[2],handler_end=eh[3])]
            slots=body.local_var_sig_tok
            need(slots is not None and slots.table==0x11 and
                 blob(at(table,"StandAloneSig",slots.rid).Signature).hex()=="070212a7201511825d0112a720"
                 and observed==[eh] and body.exception_handlers[0].exception_type==2
                 and record.get("rva")==int(target.Rva) and record.get("signature_hex")==sig
                 and record.get("exception_handlers")==audit_eh and record.get("body_status")=="decoded"
                 and record.get("local_signature_hex")=="070212a7201511825d0112a720"
                 and len(code)==len(record["instructions"])
                 and all((i.offset,i.opcode.name,i.get_bytes().hex())==
                         (d["offset"],d["opcode"],d["bytes"]) for i,d in zip(code,record["instructions"])),
                 "pause_state_original_finally_scope_unverified")
        need(sha256(b"".join(i.get_bytes() for i in code)).hexdigest()==digest,
             "pause_state_original_method_fingerprint_unverified")
        out[method]=code
    return out


def verify_consumers(source):
    for method,(site,word) in WRITES.items():
        code=source[method]
        pos=next(i for i,x in enumerate(code) if x.offset==site)
        need(code[pos-1].opcode.name==f"ldc.i4.{word}" and code[pos].opcode.name=="stsfld" and
             token(code[pos])==FIELD,"pause_state_wrong_original_store")
    for method in (0x06003d64,0x06004105):
        code=source[method]
        pos=next(i for i,x in enumerate(code) if x.offset==READS[method][0])
        load,literal,branch,call=code[pos:pos+4]
        need(load.opcode.name=="ldsfld" and token(load)==FIELD and literal.opcode.name=="ldc.i4.1"
             and branch.opcode.name=="bne.un" and branch.operand==code[pos+4].offset
             and call.opcode.name=="call" and token(call)==UNPAUSE,"pause_state_death_consumer_changed")


def prove_pause_state(md,game,mono):
    pe=md.game
    table=pe.net.mdtables
    need(len(rows(table,"Assembly"))==1 and str(at(table,"Assembly",1).Name)=="Assembly-CSharp",
         "pause_state_wrong_original_image")
    cls,_=verify_flag_field(table,OWNER,FIELD,"state","0611a72c",True,True)
    enum=at(table,"TypeDef",ENUM&0xffffff)
    need(type_name(cls)=="PauseManager" and type_name(enum)=="State" and
         any(x.NestedClass.row is enum and x.EnclosingClass.row is cls for x in rows(table,"NestedClass"))
         and not any(str(x.Name)=="state" and str(blob(x.Signature).hex())=="0611a72c"
                     and getattr(getattr(x.Class,"row",None),"TypeName",None)=="PauseManager"
                     for x in rows(table,"MemberRef")),
         "pause_state_manager_or_enum_scope_unverified")
    need(table_name(enum.Extends)=="TypeRef" and len(enum.FieldList)==3,
         "pause_state_unexpected_enum_fields")
    signed_mscorlib(md,enum.Extends.row,"System.Enum")
    value=at(table,"Field",0x42a7)
    need(enum.FieldList[0].row is value and str(value.Name)=="value__"
         and blob(value.Signature).hex()=="0608" and not value.Flags.fdStatic and value.Flags.fdRTSpecialName
         and value.Flags.fdSpecialName and not value.Flags.fdLiteral and not value.Flags.fdHasFieldRVA,
         "pause_state_wrong_signed_enum_storage")
    names=("Unpaused","Paused")
    for i,n in enumerate(names):
        field=at(table,"Field",0x42a8+i)
        const=[c for c in rows(table,"Constant") if table_name(c.Parent)=="Field" and c.Parent.row is field]
        need(enum.FieldList[i+1].row is field and str(field.Name)==n and blob(field.Signature).hex()=="0611a72c"
             and field.Flags.fdStatic and field.Flags.fdLiteral and field.Flags.fdHasDefault
             and field.Flags.fdPublic and len(const)==1 and const[0].Type==8 and const[0].Padding==0
             and blob(const[0].Value)==i.to_bytes(4,"little"),"pause_state_enum_constant_changed")
    code=checked_sources(md,table,game)
    verify_consumers(code)
    cctor=at(table,"MethodDef",CCTOR&0xffffff)
    need(cctor.Flags.mdRTSpecialName and cctor.Flags.mdSpecialName and
         sum(str(e.row.Name)==".cctor" for e in cls.MethodList)==1 and
         tuple((i.opcode.name,token(i)) for i in code[CCTOR])==
         (("newobj",0x0a000aac),("stsfld",0x040042a6),("ret",None)),
         "pause_state_constructor_changed")
    children=at(table,"Field",0x42a6)
    lst=at(table,"MemberRef",0xaac)
    need(str(children.Name)=="children" and children.Flags.fdStatic and any(x.row is children for x in cls.FieldList)
         and blob(children.Signature).hex()=="061512050112a720"
         and table_name(lst.Class)=="TypeSpec" and blob(lst.Class.row.Signature).hex()=="1512050112a720"
         and str(lst.Name)==".ctor" and blob(lst.Signature).hex()=="200001"
         and type_name(at(table,"TypeDef",0x9c8))=="AbstractPausableComponent",
         "pause_state_authored_children_scope_changed")
    signed_mscorlib(md,at(table,"TypeRef",1),"System.Collections.Generic.List`1")
    prove_mono_storage(md.load(md.directory/CLR),mono)
    verify_uses(read_uses(pe,table),audit_uses(game))
    return {"field":FIELD,"owner":OWNER,"enum":ENUM,"values":(0,1),"cctor":CCTOR,
            "reads":READS,"writes":WRITES,"requires_real_cctor":True,"covers_cross_assembly_writes":False,
            "covers_unpause_execution":False}
