"""Authentic global float prefix; does not allocate DialoguerData or parse via Python."""
from hashlib import sha256

from .cuphead_arm11_aot import read_methods
from .cuphead_collision_layout import Metadata, blob, identity, table_name, type_name
from .cuphead_dialoguer_resource import DialoguerResourceError, authored_payload, read_original, resource_phase
from .cuphead_stage_index import data_directory
from .cuphead_transform_list_proof import CLR, GAME, at, exact_body, same_assembly

ROOT=0x060045ca
BODY="81e35909319476b421b467176e050ba70d0756b87cbeb6d330dbc24c48a6a169"
STRONG_MONO=bytes.fromhex("b77a5c561934e089")


class DialoguerFloatError(DialoguerResourceError):
    pass


def need(ok,label):
    if not ok:
        raise DialoguerFloatError(label)


def verify_original_float_flow(nodes):
    need(len(nodes)==389 and sha256(bytes.fromhex("".join(n["bytes"] for n in nodes))).hexdigest()==BODY
         and nodes[49].get("opcode")=="brtrue" and nodes[49].get("operand")==nodes[50].get("offset")==0x24aff7,
         "dialoguer_float_original_flow_unverified")


def prove_original_float_prefix(md,game,clr):
    with resource_phase("dialoguer_float_assembly_or_flow_unverified"):
        _,nodes=exact_body(md.game,game,0xb44,ROOT&0xffffff,"getDialoguerData","200012adb4")
        verify_original_float_flow(nodes)
        t=md.game.net.mdtables
        path=md.directory/CLR
        need(path.is_file() and not path.is_symlink(),"dialoguer_float_clr_image_unverified")
        mono=md.load(path)
        mt=mono.net.mdtables
        asm=at(mt,"Assembly",1)
        ref=at(t,"MemberRef",0xbaf)
        need(str(ref.Name)=="TryParse" and blob(ref.Signature).hex()=="0002020e100c"
             and table_name(ref.Class)=="TypeRef" and type_name(ref.Class.row)=="System.Single"
             and identity(asm)[-1]==STRONG_MONO
             and same_assembly(ref.Class.row.ResolutionScope,asm,"mscorlib")
             and type_name(at(mt,"TypeDef",0x1f))=="System.Single",
             "dialoguer_float_clr_scope_unverified")
        wrapper,_=exact_body(mono,clr,0x1f,0x29a,"TryParse","0002020e100c",
                             "ldarg.0 ldc.i4 ldnull ldarg.1 call ret",{4:0x06000299})
        need(wrapper[1].operand==0x1ff,"dialoguer_float_current_culture_unverified")
        add=at(t,"MemberRef",0x1da)
        need(str(add.Name)=="Add" and blob(add.Signature).hex()=="2001011300"
             and table_name(add.Class)=="TypeSpec" and blob(add.Class.row.Signature).hex()=="151205010c",
             "dialoguer_float_closed_list_unverified")


def project_float_words(payload,signed_mono_try_parse):
    """Use the signed Mono leaf in its real current culture, including failure out words.

    The proof-bearing caller provides the leaf, not an approximation. No
    output is returned until every input was accepted by the provider.
    """
    authored_payload(payload)
    need(callable(signed_mono_try_parse),"dialoguer_float_mono_provider_required")
    words=[]
    for entry in payload["globals"]["floats"]["variables"]:
        text=entry["variable"].encode("utf-16le","surrogatepass")
        need(len(text)<=65536,"dialoguer_float_input_budget")
        try:
            actual=signed_mono_try_parse(text)
        except Exception:
            raise DialoguerFloatError("dialoguer_float_mono_provider_failed") from None
        need(type(actual) is tuple and len(actual)==2 and type(actual[0]) is bool and
             type(actual[1]) is int and 0<=actual[1]<=0xffffffff,"dialoguer_float_mono_result_unverified")
        # The original brtrue has displacement zero: both branches append.
        words.append(actual[1])
    return tuple(words)


def project_original(install,methods,signed_mono_try_parse,loader=None):
    _,payload=read_original(install,methods,loader)
    md=Metadata(data_directory(install)/"Managed"/GAME)
    try:
        prove_original_float_prefix(md,read_methods(methods,GAME),read_methods(methods,CLR))
    finally:
        md.close()
    return project_float_words(payload,signed_mono_try_parse)


class BundledMonoFloatParser:
    """Build-time provider restricted to the pre-authenticated original Mono domain."""

    def __init__(self,api,corlib,domain):
        from .cuphead_levels_mono_runtime_probe import available, exact_class
        need(available(api,"mono_get_method","mono_string_new_utf16","mono_runtime_invoke",
                       "mono_object_get_class","mono_object_unbox","mono_gchandle_new",
                       "mono_gchandle_get_target","mono_gchandle_free"),
             "dialoguer_float_mono_exports_unavailable")
        self.api,self.domain=api,domain
        self.method=api.mono_get_method(corlib,0x0600029a,None)
        self.boolean=exact_class(api,corlib,0x02000022,b"System",b"Boolean")
        need(domain and self.method and self.boolean,"dialoguer_float_mono_token_unverified")

    def __call__(self,text):
        import ctypes as c
        need(type(text) is bytes and len(text)<=65536 and len(text)%2==0,
             "dialoguer_float_mono_input_unverified")
        size=len(text)//2
        chars=(c.c_uint16*max(size,1))()
        for i in range(size):
            chars[i]=int.from_bytes(text[i*2:i*2+2],"little")
        api=self.api
        managed=api.mono_string_new_utf16(self.domain,chars,size)
        need(managed,"dialoguer_float_mono_string_unavailable")
        pin=api.mono_gchandle_new(managed,1)
        need(pin,"dialoguer_float_mono_string_pin_failed")
        try:
            managed=api.mono_gchandle_get_target(pin)
            need(managed,"dialoguer_float_mono_string_lost")
            out=c.c_uint32(0xabcd1357)
            args=(c.c_void_p*2)(managed,c.addressof(out))
            thrown=c.c_void_p()
            box=api.mono_runtime_invoke(self.method,None,args,c.byref(thrown))
            need(box and not thrown.value and api.mono_object_get_class(box)==self.boolean,
                 "dialoguer_float_mono_invoke_unverified")
            value=api.mono_object_unbox(box)
            need(value,"dialoguer_float_mono_boolean_missing")
            result=c.c_uint8.from_address(value).value
            need(result in (0,1),"dialoguer_float_mono_boolean_unverified")
            return bool(result),out.value
        finally:
            api.mono_gchandle_free(pin)
