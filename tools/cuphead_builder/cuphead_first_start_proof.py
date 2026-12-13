"""Authenticate the original scene-0 StartCoroutine and its first two yields."""
from hashlib import sha256

from .cuphead_arm11_aot import Unsupported, compressed_uint
from .cuphead_collision_layout import blob, identity, rows, table_name, type_name
from .cuphead_first_awake_proof import GAME, OWNER, START, need, source_receiver
from .cuphead_transform_list_proof import at, exact_body, same_assembly
from .cuphead_stage_managed_storage import RawStorage, field_shape

FACTORY, ITERATOR, CTOR, MOVE = 0x06000d9d, 0x02000e8e, 0x06005b59, 0x06005b5a
COROUTINE = 0x0a00016c
BODIES = {
    START: (OWNER,"Start","200001","979e7bc94544758a99329e0fa4a020f55bd455a575b1fc7d105de184d9f85a97",
            {2:FACTORY,3:COROUTINE}),
    FACTORY: (OWNER,"start_cr","20001251","47d0af4bc2c00cf378caf7018b58efa23f9a007491593042f03496e9fc98939f",
              {0:CTOR,4:0x04006057}),
    CTOR: (ITERATOR,".ctor","200001","35063fe8f70a26e6e6e5b76c461da04bb3d8e0c1d6196a646fdc62780e7259dd",
           {1:0x0a00018c}),
    MOVE: (ITERATOR,"MoveNext","200002","8b7da1c5c94d373c28aaac891b1ae80de7f6fde041990c5f2e627e990006aa71",
           {1:0x0400605a,5:0x0400605a,11:0x04006058,13:0x04006059,17:0x0400605a,
            21:0x04006058,23:0x04006059,27:0x0400605a}),
}


def verify_archive(methods):
    for token,(owner,name,signature,digest,edges) in BODIES.items():
        row=methods[token]
        need(tuple(row.get(k) for k in ("assembly","declaring_type_token","name",
                                        "signature_hex","is_static","exception_handlers"))==
             (GAME,f"0x{owner:08x}",name,signature,False,[]) and
             sha256(bytes.fromhex("".join(i["bytes"] for i in row["instructions"]))).hexdigest()==digest,
             "first_start_original_body_unverified")
        for index,expected in edges.items():
            inst=row["instructions"][index]
            operand=inst.get("operand")
            # CIL metadata operands are four little-endian bytes after the opcode.
            # Cross-check archive bytes and decoded operand for each raw pin.
            need(isinstance(operand,dict) and operand.get("rid")==expected&0xffffff and
                 operand.get("table")=={0x04:"Field",0x06:"MethodDef",0x0a:"MemberRef"}[expected>>24] and
                 int.from_bytes(bytes.fromhex(inst["bytes"])[-4:],"little")==expected,
                 "first_start_original_edge_unverified")
    call=methods[START]["instructions"][3]["operand"]
    need(tuple(call.get(k) for k in ("table","rid","symbol","signature_hex","scope_assembly",
                                     "scope_public_key_token"))==
         ("MemberRef",COROUTINE&0xffffff,"UnityEngine.MonoBehaviour::StartCoroutine",
          "200112451251","UnityEngine.CoreModule",""),"first_start_original_call_unverified")
    return MOVE


def prove_first_start(md,methods,plan,digest):
    source_receiver(plan,digest)
    verify_archive(methods)
    tables=md.game.net.mdtables
    for token,(owner,name,signature,_,edges) in BODIES.items():
        try:
            exact_body(md.game,methods,owner&0xffffff,token&0xffffff,name,signature,edges=edges)
        except (ValueError,OSError,KeyError,TypeError,AttributeError):
            label={START:"start",FACTORY:"factory",CTOR:"ctor",MOVE:"move"}[token]
            raise ValueError("first_start_raw_"+label) from None
    member=at(tables,"MemberRef",COROUTINE&0xffffff)
    need(str(member.Name)=="StartCoroutine" and blob(member.Signature)==bytes.fromhex("200112451251")
         and table_name(member.Class)=="TypeRef" and type_name(member.Class.row)=="UnityEngine.MonoBehaviour",
         "first_start_wrong_engine_ref")
    try:
        core,owner,module=md.resolve_ref(tables,member.Class.row)
        mono=md.load(md.directory/"mscorlib.dll").net.mdtables
    except (ValueError,OSError,KeyError):
        raise ValueError("first_start_raw_dependency") from None
    mono_assembly=at(mono,"Assembly",1)
    enum_defs=[r for r in rows(mono,"TypeDef") if type_name(r)=="System.Collections.IEnumerator"]
    need(identity(mono_assembly)[-1].hex()=="b77a5c561934e089" and
         len(enum_defs)==1 and enum_defs[0].Flags.tdInterface,
         "first_start_wrong_monoclr_enumerator")

    def enumerator_ref(row):
        return type_name(row)=="System.Collections.IEnumerator" and same_assembly(
            row.ResolutionScope,mono_assembly,"mscorlib")

    caller_coroutine=at(tables,"TypeRef",0x11)
    try:
        linked_core,coroutine,coroutine_module=md.resolve_ref(tables,caller_coroutine)
    except (ValueError,OSError,KeyError):
        raise ValueError("first_start_wrong_signature_types") from None
    need(linked_core is core and type_name(coroutine)=="UnityEngine.Coroutine" and coroutine_module==module=="UnityEngine.CoreModule" and
         enumerator_ref(at(tables,"TypeRef",0x14)),"first_start_wrong_signature_types")

    def read_class(sig,pos):
        if sig[pos:pos+1]!=b"\x12":
            raise Unsupported("expected a class signature")
        return compressed_uint(sig,pos+1)

    def matches(entry):
        r=entry.row
        sig=blob(r.Signature)
        if str(r.Name)!="StartCoroutine" or r.Flags.mdStatic or sig[:2]!=b"\x20\x01":
            return False
        try:
            ret,pos=read_class(sig,2)
            param,end=read_class(sig,pos)
        except Unsupported:
            return False
        return (end==len(sig) and ret&3==0 and param&3==1 and
                at(core,"TypeDef",ret>>2) is coroutine and enumerator_ref(at(core,"TypeRef",param>>2)))

    need(sum(matches(i) for i in owner.MethodList)==1,"first_start_wrong_engine_overload")
    nested=at(tables,"TypeDef",ITERATOR&0xffffff)
    outer=at(tables,"TypeDef",OWNER&0xffffff)
    need(type_name(nested)=="<start_cr>c__Iterator0" and
         [r.EnclosingClass.row for r in rows(tables,"NestedClass") if r.NestedClass.row is nested]==[outer] and
         any(r.Class.row is nested and table_name(r.Interface)=="TypeRef" and
             enumerator_ref(r.Interface.row) for r in rows(tables,"InterfaceImpl")),
         "first_start_wrong_iterator_type")
    return MOVE


ITERATOR_NAME="<start_cr>c__Iterator0"
ITERATOR_TAG=f"0x{ITERATOR:08x}"
ENUMERATOR_TAG="0x01000014"
CAPTURE="0x04006057"
FIELD_DIGEST="ff5e833c27d6ee0b420993d3a9ba3046808d0fef4e0ffedd4d6c5d6b06d47172"


def iterator_storage(entries,*,move_fields=False,preload_fields=False):
    # Remaining fields establish the offset and allocation size, not dispatch.
    entries=tuple(entries)
    need(len(entries)==23 and sha256("\n".join(f"{tok} {name} {sig.hex()}" for tok,name,sig in entries)
                                    .encode()).hexdigest()==FIELD_DIGEST,
         "first_start_iterator_fields_unverified")
    def class_word(kind,coded):
        need(kind==0x12,"first_start_iterator_value_class_unsupported")
        return 4,4,coded,"class"
    offset=0
    selected={}
    for tok,name,sig in entries:
        width,alignment,_,_=field_shape(sig,class_word)
        offset=(offset+alignment-1)&-alignment
        if tok==CAPTURE or (move_fields and tok in {"0x04006044","0x04006045","0x04006046","0x04006047","0x04006048","0x04006049",
                                             "0x04006058","0x04006059","0x0400605a"}) or (
             preload_fields and 0x0400604a<=int(tok,16)<=0x04006056):
            selected[tok]={"owner":ITERATOR_NAME,"owner_token":ITERATOR_TAG,
                      "symbol":ITERATOR_NAME+"::"+name,"signature_hex":sig.hex(),"offset":offset}
        offset+=width
    size=(offset+3)&-4
    need(CAPTURE in selected and selected[CAPTURE]["offset"]==76 and size==92,
         "first_start_iterator_layout_unverified")
    return {tok:{**field,"object_size":size} for tok,field in selected.items()}, {ITERATOR_TAG:size}


def prove_iterator_storage(md,digest,*,move_fields=False,preload_fields=False):
    raw=RawStorage(md,digest)
    t=md.game.net.mdtables
    iterator=at(t,"TypeDef",ITERATOR&0xffffff)
    base=iterator.Extends
    mono=md.load(md.directory/"mscorlib.dll").net.mdtables
    mono_assembly=at(mono,"Assembly",1)
    need(iterator.Flags.tdAutoLayout and not iterator.Flags.tdExplicitLayout
         and not iterator.Flags.tdSequentialLayout and not iterator.Flags.tdInterface
         and not iterator.Flags.tdAbstract and id(iterator) not in raw.explicit and id(iterator) not in raw.generic
         and table_name(base)=="TypeRef" and type_name(base.row)=="System.Object"
         and same_assembly(base.row.ResolutionScope,mono_assembly,"mscorlib")
         and identity(mono_assembly)[-1].hex()=="b77a5c561934e089"
         and sum(type_name(r)=="System.Object" and not r.FieldList for r in rows(mono,"TypeDef"))==1,
         "first_start_iterator_storage_root_unverified")
    return iterator_storage(raw.row_fields(iterator),move_fields=move_fields,preload_fields=preload_fields)


def factory_receipt():
    return {"factory":FACTORY,"iterator":ITERATOR,"ctor":CTOR,"interface":ENUMERATOR_TAG,
            "captured":CAPTURE,"size":92}
