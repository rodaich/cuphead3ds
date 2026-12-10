"""Raw source proof for original CupheadButton and scoped Rewired reads."""
import argparse
from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path

from .cuphead_arm11_aot import read_methods
from .cuphead_collision_layout import Metadata, blob, identity, rows, table_name, type_name
from .cuphead_levels_private_data import exclusive_write
from .cuphead_playerdata_layout import signed_mscorlib
from .cuphead_transform_list_proof import GAME, at, exact_body, exact_method

REWIRED="Rewired_Core.dll"
PLAYER=0x0ac9
BUTTON=0x046e
FIRST_FIELD=0x1ae0
REWIRED_TYPE=0x028d
METHODS=((0x184a,"GetButton","933ffb6d32d35cbef469c16697ce3da0451e3e71e192cec68dbd131b5607fdc0"),
         (0x184c,"GetButtonDown","1ddf37a9410b9a3cbf6ebf815c7ef86d59fd1f86c6c120532f635a0f6dbf74d6"),
         (0x184e,"GetButtonUp","ffa83e543d73762ae0e185c8166da236f7d8ac752e374f418dde59359f6c772e"))


class ButtonProofError(ValueError):
    pass


def need(ok,why):
    if not ok:
        raise ButtonProofError(why)


@dataclass(frozen=True,repr=False)
class OriginalButtons:
    declarations: tuple = field(repr=False)
    receiver_typeref: int


def declarations(md,t,enum):
    need(type_name(enum)=="CupheadButton" and table_name(enum.Extends)=="TypeRef",
         "rewired_button_unsigned_enum")
    signed_mscorlib(md,enum.Extends.row,"System.Enum")
    owned=list(enum.FieldList)
    need(2<=len(owned)<=65,"rewired_button_enum_size")
    constants={}
    for entry in rows(t,"Constant"):
        if table_name(entry.Parent)=="Field":
            constants.setdefault(id(entry.Parent.row),[]).append(entry)
    values=[]
    for i,link in enumerate(owned):
        f=at(t,"Field",FIRST_FIELD+i)
        need(f is link.row,"rewired_button_enum_field_order")
        name=str(f.Name)
        matching=constants.get(id(f),())
        if not i:
            need(name=="value__" and blob(f.Signature)==b"\x06\x08" and
                 not f.Flags.fdStatic and not f.Flags.fdLiteral and f.Flags.fdSpecialName
                 and f.Flags.fdRTSpecialName and not matching,"rewired_button_unsigned_enum")
        else:
            need(name.isascii() and name.isidentifier() and blob(f.Signature).hex()=="061191b8" and
                 f.Flags.fdStatic and f.Flags.fdLiteral and f.Flags.fdHasDefault and
                 not f.Flags.fdHasFieldRVA and len(matching)==1 and matching[0].Type==8 and
                 matching[0].Padding==0,"rewired_button_unverified_literal")
            raw=blob(matching[0].Value)
            need(len(raw)==4,"rewired_button_unverified_literal_width")
            values.append((name,int.from_bytes(raw,"little",signed=True)))
    need(len({v[0] for v in values})==len(values),"rewired_button_duplicate_name")
    return tuple(values)


def fingerprint(items):
    return sha256(b"".join(i.get_bytes() for i in items)).hexdigest()


def prove(md,game,library):
    t=md.game.net.mdtables
    need(len(rows(t,"Assembly"))==1 and str(at(t,"Assembly",1).Name)=="Assembly-CSharp" and
         type_name(at(t,"TypeDef",PLAYER))=="PlayerInput","rewired_button_wrong_player_scope")
    enum=declarations(md,t,at(t,"TypeDef",BUTTON))
    owned=at(t,"Field",0x48b9)
    need(any(q.row is owned for q in at(t,"TypeDef",PLAYER).FieldList) and
         str(owned.Name)=="<actions>k__BackingField" and not owned.Flags.fdStatic and
         blob(owned.Signature).hex()=="061280e1","rewired_button_wrong_actions_field")
    getter,_=exact_body(md.game,game,PLAYER,0x4245,"get_actions","20001280e1",
                        "ldarg.0 ldfld ret",{1:0x040048b9})
    wrapper,_=exact_body(md.game,game,PLAYER,0x424d,"GetButton","2001021191b8",
                         "ldarg.0 call ldarg.1 callvirt ret",{1:0x06004245,3:0x0a000797})
    need(fingerprint(getter)=="f04d25cf989548e0ee4c4069211e93d40384970cbfc98ca5e5331ae29127997c" and
         fingerprint(wrapper)=="1a3810018bd45bf2349016ebdf7b57ff979cd09ccf5c073038682b49bbe15b98" and
         wrapper[3].offset==0x23a961,"rewired_button_wrong_original_body")
    ref=at(t,"TypeRef",0x38)
    member=at(t,"MemberRef",0x797)
    scope=ref.ResolutionScope
    need(table_name(member.Class)=="TypeRef" and member.Class.row is ref and
         table_name(scope)=="AssemblyRef" and type_name(ref)=="Rewired.Player" and
         str(member.Name)=="GetButton" and blob(member.Signature).hex()=="20010208",
         "rewired_button_wrong_external_member")
    path=md.directory/REWIRED
    need(path.is_file() and not path.is_symlink(),"rewired_button_missing_original_module")
    image=md.load(path)
    external=image.net.mdtables
    refs=rows(external,"Assembly")
    need(len(refs)==1 and identity(scope.row)==identity(refs[0]) and
         identity(refs[0])[0]=="Rewired_Core" and identity(refs[0])[-1]==b"" and
         type_name(at(external,"TypeDef",REWIRED_TYPE))=="Rewired.Player",
         "rewired_button_wrong_linked_receiver")
    for rid,name,digest in METHODS:
        need((0x06000000|rid) in library,"rewired_button_missing_canonical_linked_method")
        method=exact_method(external,REWIRED_TYPE,rid,name,"20010208")
        need(method.Flags.mdPublic and not method.Flags.mdStatic and method.ImplFlags.miIL and
             method.ImplFlags.miManaged,"rewired_button_wrong_linked_query")
        body,_=exact_body(image,library,REWIRED_TYPE,rid,name,"20010208")
        need(fingerprint(body)==digest,"rewired_button_wrong_linked_query_body")
    return OriginalButtons(enum,0x01000038)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("assembly",type=Path)
    p.add_argument("private_methods",type=Path)
    output=p.add_mutually_exclusive_group()
    output.add_argument("--private-output",type=Path)
    output.add_argument("--private-digital-profile",type=Path)
    p.add_argument("--explicit-digital-mapping",type=Path,
                   help="Private JSON with required_actions and explicit button assignments")
    a=p.parse_args(argv)
    if bool(a.private_digital_profile)!=bool(a.explicit_digital_mapping):
        p.error("--private-digital-profile and --explicit-digital-mapping must be provided together")
    md=None
    try:
        md=Metadata(a.assembly)
        proof=prove(md,read_methods(a.private_methods,GAME),read_methods(a.private_methods,REWIRED))
        if a.private_output:
            exclusive_write(a.private_output,json.dumps({"schema":1,"actions":proof.declarations}).encode("ascii"))
        if a.private_digital_profile:
            from .cuphead_3ds_digital_profile import compile_profile, emit
            with a.explicit_digital_mapping.open("rb") as source:
                config=json.loads(source.read(16*1024))
            need(isinstance(config,dict) and set(config)=={"required_actions","assign"} and
                 type(config["required_actions"]) is list,"rewired_button_invalid_digital_mapping")
            profile=compile_profile(proof.declarations,config["assign"],tuple(config["required_actions"]))
            exclusive_write(a.private_digital_profile,emit(profile).encode("ascii"))
    except ButtonProofError as exc:
        print(json.dumps({"status":"original_rewired_button_scope_unverified","reason":str(exc)}))
        return 1
    except Exception:
        print(json.dumps({"status":"original_rewired_button_scope_unverified","reason":"linked_proof_refused"}))
        return 1
    finally:
        if md is not None:
            md.close()
    print(json.dumps({"status":"verified_original_rewired_button_scope","actions":len(proof.declarations),
                      "query_forms":3,"covers_controller_mapping":False}))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
