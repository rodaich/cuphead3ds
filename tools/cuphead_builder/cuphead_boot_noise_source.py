"""Bind the original Cuphead.Awake AudioNoiseHandler slot and prefab source."""
from .cuphead_collision_layout import CilMethodBody,_DnfileMethodBodyReader,blob,table_name,type_name
from .cuphead_persistent_awake_proof import OWNER_AWAKE,verify_caller
from .cuphead_startup_prefab_source import OWNER,COMPONENT,prefab_node,numbered,one_ref,resolve,need
from .cuphead_transform_list_proof import GAME,at,exact_body

NOISE=0x020003ce
FIELD="0x0400170b"


def prove_noise_call(md,methods):
    t=md.game.net.mdtables
    verify_caller(OWNER_AWAKE,methods[OWNER_AWAKE])
    body,_=exact_body(md.game,methods,OWNER&0xffffff,OWNER_AWAKE&0xffffff,"Awake","200001")
    decoded={ins.offset:ins for ins in body}
    need({offset:getattr(decoded[offset].operand,"value",0) for offset in (
        0x8c9a7,0x8c9ac,0x8c9b1,0x8c9b7,0x8c9bc,0x8c9c2,0x8c9c7)}=={
        0x8c9a7:0x0400170b,0x8c9ac:0x2b000072,0x8c9b1:0x0400170b,0x8c9b7:0x0400170b,
        0x8c9bc:0x06000956,0x8c9c2:0x06000956,0x8c9c7:0x0a00041e},
        "boot_noise_wrong_awake_edges")
    field=at(t,"Field",0x170b)
    need(str(field.Name)=="noiseHandler" and blob(field.Signature).hex()=="06128f38" and
         not field.Flags.fdStatic and not field.Flags.fdNotSerialized and
         any(x.row is field for x in at(t,"TypeDef",OWNER&0xffffff).FieldList) and
         type_name(at(t,"TypeDef",NOISE&0xffffff))=="AudioNoiseHandler","boot_noise_wrong_field_type")
    spec=at(t,"MethodSpec",0x72)
    need(blob(spec.Instantiation).hex()=="0a01128f38" and table_name(spec.Method)=="MemberRef",
         "boot_noise_wrong_instantiate_type")
    ref=spec.Method.row
    need(table_name(ref.Class)=="TypeRef" and str(ref.Name)=="Instantiate" and
         blob(ref.Signature).hex()=="1001011e001e00","boot_noise_wrong_instantiate_signature")
    core,unity_object,module=md.resolve_ref(t,ref.Class.row)
    need(module=="UnityEngine.CoreModule" and unity_object is at(core,"TypeDef",0xc3) and
         type_name(unity_object)=="UnityEngine.Object" and
         sum(str(e.row.Name)=="Instantiate" and e.row.Flags.mdStatic and
             blob(e.row.Signature).hex()=="1001011e001e00" for e in unity_object.MethodList)==1,
         "boot_noise_wrong_instantiate_scope")
    parent=at(t,"MemberRef",0x41e)
    need(table_name(parent.Class)=="TypeRef" and parent.Class.row is at(t,"TypeRef",3) and
         str(parent.Name)=="SetParent" and blob(parent.Signature).hex()=="200101120d",
         "boot_noise_wrong_setparent_ref")
    linked,transform,engine=md.resolve_ref(t,parent.Class.row)
    need(linked is core and engine==module and transform is at(core,"TypeDef",0xe9) and
         type_name(transform)=="UnityEngine.Transform","boot_noise_wrong_parent_scope")
    wrapper,native=(at(core,"MethodDef",rid) for rid in (0x1160,0x1161))
    need(all(str(m.Name)=="SetParent" and not m.Flags.mdStatic and any(e.row is m for e in transform.MethodList)
             for m in (wrapper,native)) and blob(wrapper.Signature).hex()=="2001011283a4" and
         blob(native.Signature).hex()=="2002011283a402" and native.ImplFlags.miInternalCall and not native.Rva,
         "boot_noise_wrong_setparent_target")
    core_pe=md.load(md.directory/"UnityEngine.CoreModule.dll")
    need(core_pe.net.mdtables is core,"boot_noise_wrong_setparent_image")
    impl=CilMethodBody(_DnfileMethodBodyReader(core_pe,wrapper))
    need(not impl.exception_handlers and [i.opcode.name for i in impl.instructions]==
         ["nop","ldarg.0","ldarg.1","ldc.i4.1","call","ret"] and
         impl.instructions[4].operand.value==0x06001161,"boot_noise_setparent_not_world_stays")


def source_noise_prefab(resources,source):
    r=resources.resolver
    cup=prefab_node(r,source)
    need(cup["status"] in {"decoded","script_generated"},"boot_noise_unverified_source_payload")
    target,_=resolve(source,one_ref(cup,"/noiseHandler"),{"MonoBehaviour"})
    dep=prefab_node(r,target)
    owner,_=resolve(target,one_ref(dep,"/m_GameObject"),{"GameObject"})
    owner_node=prefab_node(r,owner)
    need(owner_node["type"]=="GameObject" and
         sum(resolve(owner,edge)[0]==target for edge in numbered(owner_node,COMPONENT))==1,
         "boot_noise_unbound_prefab_owner")
    script,_=resolve(target,one_ref(dep,"/m_Script"),{"MonoScript"})
    record=resources.read(script)
    need(record.get("m_AssemblyName") in (GAME,"Assembly-CSharp") and
         (record.get("m_Namespace"),record.get("m_ClassName"))==("","AudioNoiseHandler"),
         "boot_noise_wrong_prefab_script")
    return {"component":target,"owner":owner,"type_tag":NOISE}


def noise_slot(layout):
    row=layout.get("fields",{}).get(FIELD,{})
    size=layout.get("object_sizes",{}).get("0x020003ed")
    off=row.get("offset")
    need(row.get("owner_token")=="0x020003ed" and row.get("symbol")=="Cuphead::noiseHandler" and
         row.get("signature_hex")=="06128f38" and row.get("object_size")==size and
         type(off) is int and type(size) is int and 0<=off<=size-4 and not off%4,
         "boot_noise_wrong_native_slot")
    return size,off


def emit_noise_resume(slot):
    size,offset=slot
    need(type(size) is int and type(offset) is int and 0<=offset<=size-4<=65528 and not offset%4,
         "boot_noise_wrong_native_slot")
    return f'''
#include "cuphead_boot_noise.h"
#include "cuphead_object_arena.h"
int cup_aot_boot_noise_resume(unsigned char *cuphead,unsigned char *prototype,
                              CupBootNoiseInstantiate instantiate,void *context)
{{
    static const CupBootNoiseSlot slot={{{size}u,{offset}u}};
    return cup_boot_noise_install(cup_rt_generation(),cuphead,&slot,prototype,instantiate,context);
}}
'''
