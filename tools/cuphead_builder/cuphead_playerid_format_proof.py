"""Authenticate the original LevelInit constrained PlayerId name conversion."""
from hashlib import sha256

try:
    from .cuphead_collision_layout import blob, rows, table_name, type_name
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_player_levelinit_proof import DECLARATION, PLAYER_ID
    from .cuphead_playerinput_layout import prove_local_enum_i4
    from .cuphead_transform_list_proof import CLR, GAME, at, exact_body, exact_method
except ImportError:
    from cuphead_collision_layout import blob, rows, table_name, type_name
    from cuphead_playerdata_layout import signed_mscorlib
    from cuphead_player_levelinit_proof import DECLARATION, PLAYER_ID
    from cuphead_playerinput_layout import prove_local_enum_i4
    from cuphead_transform_list_proof import CLR, GAME, at, exact_body, exact_method

NAMES=("PlayerOne","PlayerTwo","Any","None")
SITES=(0x21218c,0x21218e,0x212194,0x212199)


class PlayerIdFormatError(ValueError):
    pass


def need(ok, reason):
    if not ok:
        raise PlayerIdFormatError(reason)


def raw_token(op):
    return getattr(op.operand,"value",None)


def playerid_literal_rows(tables, enum):
    need(not any(table_name(a.Parent)=="TypeDef" and a.Parent.row is enum
                 for a in rows(tables,"CustomAttribute")),"playerid_custom_format_attributes_unverified")
    fields=[x.row for x in enum.FieldList]
    need(len(fields)==5 and str(fields[0].Name)=="value__"
         and not fields[0].Flags.fdStatic,"playerid_fields_unverified")
    values=[]
    for rid,field,name in zip(range(0x48b3,0x48b7),fields[1:],NAMES):
        need(field is at(tables,"Field",rid) and str(field.Name)==name
             and blob(field.Signature).hex()=="0611ab20" and field.Flags.fdStatic
             and field.Flags.fdPublic and field.Flags.fdLiteral and field.Flags.fdHasDefault
             and not field.Flags.fdHasFieldRVA,"playerid_literal_field_unverified")
        choices=[c for c in rows(tables,"Constant") if table_name(c.Parent)=="Field" and c.Parent.row is field]
        need(len(choices)==1 and choices[0].Type==8 and choices[0].Padding==0 and
             len(blob(choices[0].Value))==4,"playerid_literal_constant_unverified")
        values.append((int.from_bytes(blob(choices[0].Value),"little",signed=True),name))
    need(len({x[0] for x in values})==4,"playerid_literal_alias_unverified")
    return tuple(values)


def prove_playerid_format(md, game_methods, mono_methods):
    tables=md.game.net.mdtables
    caller=game_methods[DECLARATION]
    need(caller["assembly"]==GAME and caller.get("is_static") is False,"playerid_original_scope_unverified")
    raw,_=exact_body(md.game,game_methods,0x9d2,DECLARATION&0xffffff,"LevelInit","20010111ab20")
    need(len(raw)==30 and tuple((i.offset,i.opcode.name,raw_token(i)) for i in raw[5:8])==(
            (SITES[1],"constrained.",PLAYER_ID),(SITES[2],"callvirt",0x0a000427),
            (SITES[3],"call",0x0a00042b))
         and raw[4].offset==SITES[0] and raw[4].get_bytes().hex()=="0f01"
         and raw[3].opcode.name=="ldarg.0","playerid_format_consumer_unverified")
    prove_local_enum_i4(md,rows(tables,"TypeDef"),0x2b20)
    names=playerid_literal_rows(tables,at(tables,"TypeDef",PLAYER_ID&0xffffff))
    member=at(tables,"MemberRef",0x427)
    need(str(member.Name)=="ToString" and blob(member.Signature).hex()=="20000e"
         and table_name(member.Class)=="TypeRef" and type_name(member.Class.row)=="System.Object",
         "playerid_tostring_member_unverified")
    obj,clr=signed_mscorlib(md,member.Class.row,"System.Object")
    mono=md.load(md.directory/CLR)
    need(mono.net.mdtables is clr and obj is at(clr,"TypeDef",2),"playerid_tostring_clr_unverified")
    base=exact_method(clr,2,8,"ToString","20000e")
    enum=at(clr,"TypeDef",0x28)
    override=exact_method(clr,0x28,0x3d8,"ToString","20000e")
    need(type_name(enum)=="System.Enum" and base.Flags.mdVirtual and base.Flags.mdNewSlot and
         override.Flags.mdVirtual and override.Flags.mdReuseSlot and not override.Flags.mdStatic
         and not override.Flags.mdAbstract,"playerid_tostring_slot_unverified")
    for rid,name,sig,digest in (
        (0x3d8,"ToString","20000e","ad4d0d848909a07a85d0908369d48ea938efc108e955928ed85eef8f0d1798ab"),
        (0x3da,"ToString","20010e0e","e1f57b7dafeb1c6266110b39b2f3e83d2282be17f9284cef192fecb528ef8187"),
        (0x3ea,"Format","00030e1280cc1c0e","bb411c56bc88a55c1e967718968701f5e8ca400cd0b402c3b3f224a8a2f35d68"),
        (0x3ce,"GetName","00020e1280cc1c","a2b7b88299e0e7f8788438c30a44992eeb30ecc9d950ad2fbad350fe3f7c006a"),
        (0x3cd,"FindPosition","0002081c1280a4","a7c82b080d36961ba1b0ce25e8ab06fe8532a9e73bf81076c9cdde661e56fdb3"),
    ):
        code,_=exact_body(mono,mono_methods,0x28,rid,name,sig)
        need(sha256(b"".join(i.get_bytes() for i in code)).hexdigest()==digest,
             "playerid_tostring_mono_body_unverified")
        if rid in (0x3d8,0x3da):
            strings=[i for i in code if i.opcode.name=="ldstr"]
            need(len(strings)==1 and getattr(mono.net.user_strings.get(raw_token(strings[0])&0xffffff),
                                             "value",None)=="G","playerid_tostring_format_literal_unverified")
    return {"caller":DECLARATION,"sites":SITES,"names":names,"default_numeric_implemented":False}
