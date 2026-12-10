"""Original character-selection flag: signed provenance, not a runtime provider."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name, CilMethodBody, _DnfileMethodBodyReader
    from .cuphead_player_manager_store_proof import body_code_bytes
    from .cuphead_transform_list_proof import GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name, CilMethodBody, _DnfileMethodBodyReader
    from cuphead_player_manager_store_proof import body_code_bytes
    from cuphead_transform_list_proof import GAME, at, exact_body, exact_method


OWNER, FIELD, CCTOR = 0x02000ACB, 0x040048CA, 0x06004280
WRITER, GETTER, SOURCE_FIELD = 0x06003A10, 0x06003A1A, 0x04004258
SAVE_FIELD = 0x040017C0
WRITER_SITE, COPY_READ_SITE, COPY_STORE_SITE = 0x20E6E1, 0x20E6F1, 0x20E6F6
LEVELINIT_READS={0x06003D0A:(0x21B088,0x21B0A2),0x060040B8:(0x2313FF,0x231445)}
METHODS=(
    (0xacb,0x4280,"PlayerManager",".cctor","000001",
     "ff420e9e77e2f01e53b07c47062744ba85c25d82bae72170dacf085283f05741"),
    (0xa11,0x3d0a,"LevelPlayerAnimationController","LevelInit","200001",
     "3b45bb22cccbcd124b67c3979416acc54725ccd608c6d7e16e05657e601b7c68"),
    (0xa91,0x40b8,"PlanePlayerAnimationController","LevelInit","200001",
     "903cf82611e6c6d6d6323e29bbeb30194f25f95f57256663c9f9886563d7414b"),
    (0x9aa,0x3a10,"SlotSelectScreen","EnterGame","200001",
     "8fb8684e5376937e6cd06074c1dd95a8da2e32348428e01739bc89466eb30dd1"),
    (0x9af,0x3a1a,"SlotSelectScreenSlot","get_isPlayer1Mugman","200002",
     "97e54d16241bcc84b93e274cba9696d5254925d156474f66ee10539e4d5a8750"),
)


class PlayerMugmanFlagError(ValueError):
    pass


def need(ok,label):
    if not ok:
        raise PlayerMugmanFlagError(label)


def raw_token(i):
    return getattr(i.operand,"value",None)


def verify_flag_field(tables, owner, token, name, signature, static, public):
    cls=at(tables,"TypeDef",owner&0xffffff)
    field=at(tables,"Field",token&0xffffff)
    flags=field.Flags
    need(sum(e.row is field for e in cls.FieldList)==1 and str(field.Name)==name and
         blob(field.Signature).hex()==signature and bool(flags.fdStatic)==static and
         bool(flags.fdPublic)==public and bool(flags.fdPrivate)==(not public) and
         not flags.fdHasFieldRVA and not flags.fdHasDefault and not flags.fdInitOnly and
         not flags.fdLiteral,"player_mugman_field_shape_unverified")
    need(not any(table_name(getattr(c,"Parent",None))=="Field" and c.Parent.row is field
                 for c in rows(tables,"Constant")) and
         not any(getattr(getattr(r,"Field",None),"row",None) is field for r in rows(tables,"FieldRva")),
         "player_mugman_field_has_explicit_storage_initializer")
    return cls,field


def audit_sites(game):
    expected={}
    for tok,method in game.items():
        found=[]
        for i in method.get("instructions") or []:
            op=i.get("operand")
            if isinstance(op,dict) and op.get("table")=="Field" and op.get("rid")==FIELD&0xffffff:
                need(op.get("kind")=="metadata_token" and op.get("declaring_type_token")=="0x02000acb"
                     and op.get("symbol")=="PlayerManager::player1IsMugman",
                     "player_mugman_field_audit_identity_unverified")
                found.append((i["offset"],i["opcode"]))
        if found:
            expected[tok]=tuple(found)
    return expected


def verify_sites(actual, expected):
    need(actual==expected and len(actual)==36,"player_mugman_field_raw_audit_mismatch")
    sites=[(tok,off,op) for tok,items in actual.items() for off,op in items]
    need(all(op in ("ldsfld","stsfld") for _,_,op in sites)
         and sum(op=="ldsfld" for _,_,op in sites)==94
         and tuple((tok,off) for tok,off,op in sites if op=="stsfld")==((WRITER,WRITER_SITE),)
         and CCTOR not in actual,"player_mugman_static_use_set_unverified")
    need(all(actual.get(method)==tuple((off,"ldsfld") for off in offsets)
             for method,offsets in LEVELINIT_READS.items()) and
         actual.get(WRITER)==((WRITER_SITE,"stsfld"),(COPY_READ_SITE,"ldsfld")),
         "player_mugman_levelinit_or_selection_site_unverified")


def all_direct_uses(pe,tables,field=FIELD):
    wanted=field.to_bytes(4,"little")
    actual={}
    for rid,method in enumerate(rows(tables,"MethodDef"),1):
        if not method.Rva or not method.ImplFlags.miIL or method.Flags.mdPinvokeImpl:
            continue
        if wanted not in body_code_bytes(pe,int(method.Rva)):
            continue
        il=CilMethodBody(_DnfileMethodBodyReader(pe,method)).instructions
        found=tuple((i.offset,i.opcode.name) for i in il if raw_token(i)==field)
        if found:
            actual[0x06000000|rid]=found
    return actual


def verify_method_shape(tables,game,pe):
    results={}
    for owner,rid,title,name,sig,digest in METHODS:
        method=exact_method(tables,owner,rid,name,sig)
        tok=0x06000000|rid
        need(type_name(at(tables,"TypeDef",owner))==title and game[tok]["assembly"]==GAME and
             method.Flags.mdStatic==(tok==CCTOR) and not method.Flags.mdVirtual
             and not method.Flags.mdAbstract and not method.Flags.mdPinvokeImpl
             and method.ImplFlags.miIL and method.ImplFlags.miManaged and not method.ImplFlags.miInternalCall
             and (tok not in (CCTOR,GETTER) or method.Flags.mdSpecialName)
             and (tok!=CCTOR or method.Flags.mdRTSpecialName),
             "player_mugman_method_metadata_unverified")
        il,_=exact_body(pe,game,owner,rid,name,sig)
        need(sha256(b"".join(i.get_bytes() for i in il)).hexdigest()==digest,
             "player_mugman_method_fingerprint_unverified")
        results[tok]=il
    return results


def prove_player_mugman_flag(md,game):
    pe=md.game
    tables=pe.net.mdtables
    assembly=rows(tables,"Assembly")
    need(len(assembly)==1 and str(assembly[0].Name)=="Assembly-CSharp","player_mugman_original_image_unverified")
    manager,_=verify_flag_field(tables,OWNER,FIELD,"player1IsMugman","0602",True,True)
    need(sum(str(e.row.Name)==".cctor" for e in manager.MethodList)==1 and
         not any(str(m.Name)=="player1IsMugman" and blob(m.Signature).hex()=="0602"
                 for m in rows(tables,"MemberRef")),"player_mugman_initializer_or_member_alias_unverified")
    verify_flag_field(tables,0x020009af,SOURCE_FIELD,"<isPlayer1Mugman>k__BackingField","0602",False,False)
    # PlayerData persists a read of the chosen value; it is not a writer of
    # this static. The exact field owner follows this pinned MemberDef.
    need(type_name(at(tables,"TypeDef",0x40b))=="PlayerData","player_mugman_save_owner_unverified")
    verify_flag_field(tables,0x0200040b,SAVE_FIELD,"isPlayer1Mugman","0602",False,True)
    shape=verify_method_shape(tables,game,pe)
    il=shape[WRITER]
    tail={i.offset:(i.opcode.name,raw_token(i)) for i in il}
    need(tuple(tail.get(site) for site in (0x20e6dc,WRITER_SITE,COPY_READ_SITE,COPY_STORE_SITE))==
         (("callvirt",GETTER),("stsfld",FIELD),("ldsfld",FIELD),("stfld",SAVE_FIELD))
         and tuple((i.opcode.name,raw_token(i)) for i in shape[GETTER])==
         (("ldarg.0",None),("ldfld",SOURCE_FIELD),("ret",None)),
         "player_mugman_authored_selection_value_unverified")
    verify_sites(all_direct_uses(pe,tables),audit_sites(game))
    return {"field":FIELD,"owner":OWNER,"field_signature":"0602","cctor":CCTOR,
            "default_zero":True,"levelinit_reads":dict(LEVELINIT_READS),"sole_writer":(WRITER,WRITER_SITE),
            "writer_value_getter":GETTER,"writer_value_field":SOURCE_FIELD,
            "writer_read":(WRITER,COPY_READ_SITE),"save_copy":(COPY_READ_SITE,COPY_STORE_SITE),"save_field":SAVE_FIELD,
            "direct_read_count":94,"covers_cross_assembly_writes":False,"covers_runtime_storage":False}
