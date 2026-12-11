"""Verify exact boot calls in both CLR metadata token namespaces."""
from .cuphead_arm11_aot import class_token_at
from .cuphead_collision_layout import blob, table_name, type_name
from .cuphead_transform_list_proof import at

_SIGNATURES={
    "get_gameObject":("20001249","20001280f0","UnityEngine.GameObject",3,0x360),
    "Destroy":("000101128205","00010112830c","UnityEngine.Object",4,0xf8b),
    "get_name":("20000e","20000e",None,None,0xf8f),
    "set_name":("2001010e","2001010e",None,None,0xf90),
    "SetActive":("20010102","20010102",None,None,0x489),
    "DontDestroyOnLoad":("000101128205","00010112830c","UnityEngine.Object",4,0xf91),
}


def exact_linked_member(md,caller,token,declaring,name,signature,is_static):
    caller_sig,core_sig,target,offset,core_rid=_SIGNATURES[name]
    ref=at(caller,"MemberRef",token&0xffffff)
    if (signature!=caller_sig or blob(ref.Signature).hex()!=caller_sig or str(ref.Name)!=name or
        table_name(ref.Class)!="TypeRef" or type_name(ref.Class.row)!=declaring):
        return False
    core,owner,module=md.resolve_ref(caller,ref.Class.row)
    if module!="UnityEngine.CoreModule" or type_name(owner)!=declaring:
        return False
    method=at(core,"MethodDef",core_rid)
    if (str(method.Name)!=name or blob(method.Signature).hex()!=core_sig or
        bool(method.Flags.mdStatic)!=is_static or
        sum(r.row is method for r in owner.MethodList)!=1):
        return False
    if target is not None:
        call_type,end=class_token_at(bytes.fromhex(caller_sig),offset,allow_external=True)
        core_type,last=class_token_at(bytes.fromhex(core_sig),offset)
        if not call_type.startswith("0x01") or end*2!=len(caller_sig) or last*2!=len(core_sig):
            return False
        tref=at(caller,"TypeRef",int(call_type,16)&0xffffff)
        t,linked,scope=md.resolve_ref(caller,tref)
        return (t is core and scope==module and type_name(tref)==type_name(linked)==target and
                linked is at(core,"TypeDef",int(core_type,16)&0xffffff))
    return True
