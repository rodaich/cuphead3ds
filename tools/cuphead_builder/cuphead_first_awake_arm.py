"""Private native entry for the exact scene-0 Awake → Init(true) call."""
from . import cuphead_first_awake_proof as awake
from . import cuphead_boot_statics_proof as statics
from . import cuphead_startup_prefab_source as prefab
from .cuphead_arm11_aot import class_token_at
from .cuphead_collision_layout import blob,table_name,type_name
from .cuphead_transform_list_proof import at


def bootstrap_key(md,methods,boot,digest,source):
    awake.prove_first_awake(md,methods,boot,digest)
    statics.prove_boot_statics(md,methods)
    key=prefab.bound_resource(md,methods)
    awake.need(source.get("schema")=="cuphead-startup-prefab-source-v1" and
               source.get("original_assembly_sha256")==digest and source.get("closed_resource_type")==prefab.OWNER and
               source.get("resource_key")==key and source.get("owners") and source.get("resource_component"),
               "first_awake_light_prefab_source_unverified")
    tables=md.game.net.mdtables
    member=at(tables,"MemberRef",3)
    sig=blob(member.Signature)
    awake.need(str(member.Name)=="op_Equality" and sig.hex()=="000202128205128205" and
               table_name(member.Class)=="TypeRef","first_awake_light_equality_unverified")
    core,owner,module=md.resolve_ref(tables,member.Class.row)
    tok,end=class_token_at(sig,4,allow_external=True)
    linked,second=class_token_at(sig,end+1,allow_external=True)
    method=at(core,"MethodDef",0xfb0)
    awake.need(tok==linked and second==len(sig) and sig[end]==0x12 and
               at(tables,"TypeRef",int(tok,16)&0xffffff) is member.Class.row and
               module=="UnityEngine.CoreModule" and type_name(owner)=="UnityEngine.Object" and
               owner is at(core,"TypeDef",0xc3) and any(x.row is method for x in owner.MethodList) and
               str(method.Name)=="op_Equality" and method.Flags.mdStatic and
               blob(method.Signature).hex()=="00020212830c12830c",
               "first_awake_light_equality_unverified")
    return key


def emit_light_entry(methods,key):
    # The only caller in this translation is the original scene callback,
    # whose CIL always pushes true. The general Init(false) remains separate.
    awake.verify_awake(methods[awake.AWAKE])
    prefab.verify_init_calls(methods[prefab.INIT])
    statics.scoped_sites(prefab.INIT,methods[prefab.INIT])
    code=methods[prefab.INIT]["instructions"]
    expected={0x8c873:0x8c88d,0x8c888:0x8c8a3,0x8c892:0x8c8a2,0x8c89d:0x8c8a3,
              0x8c8a4:0x8c8b4,0x8c8af:0x8c921}
    awake.need({i["offset"]:i["operand"] for i in code if i["offset"] in expected}==expected,
               "first_awake_light_original_branches_unverified")
    awake.need(type(key) is str and 0<len(key)<=240 and all(0x20<=ord(c)<0x7f for c in key)
               and code[4]["operand"]["value"]==key,"first_awake_light_wrong_resource_key")
    units=",".join(str(ord(ch))+"u" for ch in key)
    return f'''
/* PRIVATE generated from the original assembly. */
#include "cuphead_first_awake.h"
#include "cuphead_boot_resource.h"
#include "cuphead_boot_statics.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

int cup_aot_06000d9b(unsigned char *receiver)
{{
    const uint32_t generation=cup_rt_generation();
    unsigned char *owner=0,*current=0,*transform=0;
    uint32_t active=0;
    if (!cup_u_read_component_gameobject(receiver,&owner) ||
        !(transform=cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM)) ||
        !cup_u_scene_contains_live(generation,receiver,0x020003eeu,transform) ||
        !cup_u_read_transform_owner_active_in_hierarchy(transform,CUP_NATIVE_TRANSFORM,&active) ||
        active!=1u || !cup_u_first_awake_request_frame_rate(60u) ||
        !cup_u_boot_read_current(&current))
        return 0;
    if (cup_u_equal(current,0)) {{
        static const uint16_t key[]={{{units}}};
        unsigned char *literal=cup_rt_intern_string(key,{len(key)}u),*asset=0,*discarded_clone=0;
        if (!literal || !cup_u_boot_resource_load(literal,&asset) ||
            !cup_u_boot_resource_instantiate(asset,&discarded_clone))
            return 0;
    }} else {{
        uint32_t light;
        if (!cup_u_boot_read_flag(0x04001708u,&light)) return 0;
        if (!light) return 1; /* Original early return for an existing full initialization. */
        if (!cup_u_boot_store_flag(0x8c898u,0u)) return 0;
    }}
    return cup_u_boot_store_flag(0x8c8aau,1u);
}}
'''
