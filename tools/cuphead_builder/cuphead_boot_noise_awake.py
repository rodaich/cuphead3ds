"""Bind the original AudioNoiseHandler.Awake called synchronously by Instantiate."""
from hashlib import sha256

from .cuphead_boot_engine_member import exact_linked_member
from .cuphead_boot_noise_source import NOISE,need
from .cuphead_boot_prefab_awake_arm import prove_prefix,verify_base
from .cuphead_collision_layout import CilMethodBody,_DnfileMethodBodyReader,blob,table_name,type_name
from .cuphead_transform_list_proof import GAME,at,exact_body,exact_method

AWAKE=0x06000cad
EDGES={1:0x0600095f,3:0x0400163b,5:0x2b000054,7:0x0a0005db,9:0x0a00015c,10:0x0a000430}
DIGEST="ca7634878d099d62c8fa07533ef1e8976790c7a1a964511d7474481a11056295"


def verified_body(methods):
    verify_base(methods)
    row=methods[AWAKE]
    need(tuple(row.get(k) for k in ("assembly","type","declaring_type_token","name","signature_hex",
                                   "is_static","is_virtual","exception_handlers"))==
         (GAME,"AudioNoiseHandler","0x020003ce","Awake","200001",False,True,[])
         and not row.get("local_signature_hex") and
         sha256(bytes.fromhex("".join(i["bytes"] for i in row["instructions"]))).hexdigest()==DIGEST,
         "boot_noise_handler_original_awake_unverified")


def prove(md,methods):
    verified_body(methods)
    prove_prefix(md,methods)
    t=md.game.net.mdtables
    exact_body(md.game,methods,NOISE&0xffffff,AWAKE&0xffffff,"Awake","200001",edges=EDGES)
    owner=at(t,"TypeDef",NOISE&0xffffff)
    need(table_name(owner.Extends)=="TypeDef" and owner.Extends.row is at(t,"TypeDef",0x35c),
         "boot_noise_handler_base_unverified")
    static=at(t,"Field",0x163b)
    need(str(static.Name)=="noiseHandler" and static.Flags.fdStatic and
         blob(static.Signature).hex()=="06128f38" and any(f.row is static for f in owner.FieldList),
         "boot_noise_handler_static_unverified")
    setter=at(t,"MemberRef",0x5db)
    need(str(setter.Name)=="set_ignoreListenerPause" and blob(setter.Signature).hex()=="20010102"
         and table_name(setter.Class)=="TypeRef","boot_noise_pause_member_unverified")
    audio,image,scope=md.resolve_ref(t,setter.Class.row)
    matches=[m.row for m in image.MethodList if str(m.row.Name)=="set_ignoreListenerPause" and
             blob(m.row.Signature).hex()=="20010102" and not m.row.Flags.mdStatic]
    need(scope=="UnityEngine.AudioModule" and type_name(image)=="UnityEngine.AudioSource" and
         len(matches)==1 and matches[0].ImplFlags.miInternalCall and not matches[0].Rva,
         "boot_noise_pause_icall_unverified")
    from .cuphead_arm11_aot import class_token_at
    spec=at(t,"MethodSpec",0x54)
    sig=blob(spec.Instantiation)
    need(sig[:3]==b"\x0a\x01\x12" and table_name(spec.Method)=="MemberRef",
         "boot_noise_audio_query_methodspec")
    token,end=class_token_at(sig,3,allow_external=True)
    need(end==len(sig) and token.startswith("0x01") and
         md.resolve_ref(t,at(t,"TypeRef",int(token,16)&0xffffff))==(audio,image,scope),
         "boot_noise_audio_query_type")
    ref=spec.Method.row
    need(str(ref.Name)=="GetComponent" and blob(ref.Signature).hex()=="3001001e00" and
         table_name(ref.Class)=="TypeRef","boot_noise_audio_query_overload")
    core,component,scope=md.resolve_ref(t,ref.Class.row)
    need(scope=="UnityEngine.CoreModule" and component is at(core,"TypeDef",0x28) and
         type_name(component)=="UnityEngine.Component","boot_noise_audio_query_scope")
    wrapper=exact_method(core,0x28,0x363,"GetComponent","3001001e00")
    fast=exact_method(core,0x28,0x362,"GetComponentFastPath","200201121d18")
    pe=md.load(md.directory/"UnityEngine.CoreModule.dll")
    need(pe.net.mdtables is core and not wrapper.Flags.mdStatic and not wrapper.Flags.mdVirtual and wrapper.Rva and
         not fast.Flags.mdStatic and not fast.Flags.mdVirtual and fast.ImplFlags.miInternalCall and not fast.Rva,
         "boot_noise_audio_query_scope")
    body=CilMethodBody(_DnfileMethodBodyReader(pe,wrapper))
    ops="nop ldloca.s initobj ldarg.0 ldtoken call ldloca.s ldflda newobj call ldloca.s ldfld stloc.1 br ldloc.1 ret"
    edges={2:0x1b000005,4:0x1b000001,5:0x0a00000f,7:0x0a000040,8:0x0a000041,9:0x06000362,11:0x0a000042}
    code=body.instructions
    need(not body.exception_handlers and [ins.opcode.name for ins in code]==ops.split() and
         all(getattr(code[i].operand,"index",None)==0 for i in (1,6,10)) and
         all(code[i].operand.value==v for i,v in edges.items()) and code[13].operand==code[14].offset and
         blob(at(core,"TypeSpec",1).Signature).hex()=="1e00" and
         blob(at(core,"TypeSpec",5).Signature).hex()=="15118480011e00",
         "boot_noise_audio_query_wrapper")
    for token,declaring,name,sig,static in ((0x0a00015c,"UnityEngine.Component","get_gameObject","20001249",False),
        (0x0a000430,"UnityEngine.Object","DontDestroyOnLoad","000101128205",True)):
        need(exact_linked_member(md,t,token,declaring,name,sig,static),"boot_noise_awake_wrong_core_call")


def emit(methods):
    verified_body(methods)
    return r'''
#include "cuphead_boot_noise.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_audio_source_state.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

static uint32_t noise_generation;
static unsigned char *noise_current;

int cup_aot_boot_noise_read_current(unsigned char **out)
{
    if (!out || !cup_rt_generation()) return 0;
    *out=noise_generation==cup_rt_generation() ? noise_current : 0;
    return 1;
}

static int noise_awake(unsigned char *self,unsigned char *authenticated_audio)
{
    const uint32_t generation=cup_rt_generation();
    unsigned char *owner=0,*transform=0;
    uint32_t active=0;
    if (!cup_u_read_component_gameobject(self,&owner) ||
        !(transform=cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM)) ||
        !cup_u_scene_contains_live(generation,self,0x020003ceu,transform) ||
        !cup_u_read_transform_owner_active_in_hierarchy(transform,CUP_NATIVE_TRANSFORM,&active) || active!=1u ||
        !cup_u_set_monobehaviour_use_gui_layout(self,0))
        return 0;
    noise_generation=generation;
    noise_current=self;
    /* Serialized slot order alone does not prove which duplicate the
       original engine returns. Do not modify either source without proof. */
    unsigned char *audio=authenticated_audio ? authenticated_audio :
        cup_u_get_unique_exact_component(self,CUP_NATIVE_AUDIO_SOURCE);
    return audio && cup_u_audio_source_set_ignore_listener_pause(audio,1u) &&
           cup_u_scene_membership_mark_persistent(generation,owner);
}

int cup_aot_boot_noise_awake(unsigned char *self)
{
    return noise_awake(self,0);
}
'''
