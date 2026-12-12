"""Compile the verified original Cuphead.Awake stages."""
from . import cuphead_persistent_awake_proof as proof
from .cuphead_collision_layout import blob,table_name,type_name
from .cuphead_transform_list_proof import at,exact_body

BASE,SETTER=0x0600095f,0x0a000429


def verify_base(methods):
    row=methods[BASE]
    code=row["instructions"]
    call=code[2]["operand"]
    proof.need(row["assembly"]=="Assembly-CSharp.dll" and row["type"]=="AbstractMonoBehaviour" and
               row["declaring_type_token"]=="0x0200035c" and row["name"]=="Awake" and
               row["signature_hex"]=="200001" and row["is_virtual"] is True and not row["is_static"] and
               not row["exception_handlers"] and not row.get("local_signature_hex") and
               "".join(x["bytes"] for x in code)=="0216282904000a2a" and
               tuple(call[k] for k in ("table","rid","symbol","signature_hex","scope_assembly",
                                       "scope_public_key_token"))==
               ("MemberRef",0x429,"UnityEngine.MonoBehaviour::set_useGUILayout","20010102",
                "UnityEngine.CoreModule",""),"boot_prefab_exact_base_awake_unverified")


def prove_prefix(md,methods):
    proof.prove_persistent_awake(md,methods)
    prove_base(md,methods,0x3ed)


def prove_base(md,methods,derived_rid):
    """Prove the exact base and linked engine setter for a direct subclass."""
    verify_base(methods)
    tables=md.game.net.mdtables
    derived=at(tables,"TypeDef",derived_rid)
    base=at(tables,"TypeDef",0x35c)
    proof.need(table_name(derived.Extends)=="TypeDef" and derived.Extends.row is base and
               type_name(base)=="AbstractMonoBehaviour","boot_prefab_base_inheritance_unverified")
    raw=at(tables,"MemberRef",0x429)
    proof.need(str(raw.Name)=="set_useGUILayout" and blob(raw.Signature).hex()=="20010102" and
               table_name(raw.Class)=="TypeRef","boot_prefab_base_setter_unverified")
    core,owner,module=md.resolve_ref(tables,raw.Class.row)
    method=at(core,"MethodDef",0xa28)
    proof.need(module=="UnityEngine.CoreModule" and owner is at(core,"TypeDef",0x79) and
               type_name(owner)=="UnityEngine.MonoBehaviour" and any(e.row is method for e in owner.MethodList)
               and str(method.Name)=="set_useGUILayout" and blob(method.Signature).hex()=="20010102" and
               method.ImplFlags.miInternalCall and not method.Flags.mdStatic and not method.Rva,
               "boot_prefab_base_setter_unverified")
    method=at(tables,"MethodDef",BASE&0xffffff)
    proof.need(method.Flags.mdVirtual and not method.Flags.mdStatic,"boot_prefab_exact_base_awake_unverified")
    exact_body(md.game,methods,0x35c,BASE&0xffffff,"Awake","200001",edges={2:SETTER})


def emit_prefix(methods):
    verify_base(methods)
    proof.verify_caller(proof.OWNER_AWAKE,methods[proof.OWNER_AWAKE])
    at_offset={i["offset"]:i for i in methods[proof.OWNER_AWAKE]["instructions"]}
    target=at_offset[0x8c949]["operand"]
    proof.need(target["table"]=="MethodDef" and target["rid"]==0x95f and
               at_offset[0x8c959]["operand"]==0x8c969 and at_offset[0x8c964]["operand"]==0x8c975 and
               at_offset[0x8c974]["opcode"]=="ret" and at_offset[0x8c9a5]["opcode"]=="ldarg.0",
               "boot_prefab_prefix_unverified")
    return r'''
/* PRIVATE generated original Cuphead.Awake prefix. */
#include "cuphead_boot_prefab_awake.h"
#include "cuphead_boot_statics.h"
#include "cuphead_death_effect_name.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_destroy.h"
#include "cuphead_unity_objects.h"

CupBootPrefabAwake cup_aot_boot_prefab_awake_prefix(unsigned char *cuphead)
{
    const uint32_t generation=cup_rt_generation();
    unsigned char *owner=0,*transform=0,*current=0,*name=0,*new_name=0;
    uint32_t enabled=0;
    static const uint16_t suffix[]={'(','C','l','o','n','e',')'};
    if (!cup_u_read_component_gameobject(cuphead,&owner) ||
        !(transform=cup_u_get_transform(owner,CUP_NATIVE_TRANSFORM)) ||
        !cup_u_scene_contains_live(generation,cuphead,0x020003edu,transform) ||
        !cup_u_read_transform_owner_active_in_hierarchy(transform,CUP_NATIVE_TRANSFORM,&enabled) ||
        enabled!=1u || !cup_u_set_monobehaviour_use_gui_layout(cuphead,0) ||
        !cup_u_boot_read_current(&current))
        return CUP_PREFAB_AWAKE_FAULT;
    if (!cup_u_equal(current,0))
        return cup_u_schedule_gameobject_destroy_zero_delay(owner) ?
            CUP_PREFAB_AWAKE_DUPLICATE_RETURN : CUP_PREFAB_AWAKE_FAULT;
    if (!cup_u_boot_store_current(cuphead) || !cup_u_read_boot_owner_name(owner,&name))
        return CUP_PREFAB_AWAKE_FAULT;
    unsigned char *literal=cup_rt_intern_string(suffix,7u), *empty=cup_rt_intern_string(0,0);
    if (!literal || !empty || !cup_u_replace_death_effect_clone_suffix(name,literal,empty,&new_name) ||
        !cup_u_set_boot_owner_name(owner,new_name) ||
        !cup_u_scene_membership_mark_persistent(generation,owner))
        return CUP_PREFAB_AWAKE_FAULT;
    /* Continue at IL_8c9a5. The original noise prefab, parent transform,
     * settings, and conditional toast are required before successful Awake. */
    return CUP_PREFAB_AWAKE_CONTINUE;
}
'''


def emit_complete(methods):
    from .cuphead_boot_settings_source import verify_archive
    verify_archive(methods)
    offsets={i["offset"]:i for i in methods[proof.OWNER_AWAKE]["instructions"]}
    proof.need(offsets[0x8c9c7]["opcode"]=="callvirt" and
               offsets[0x8c9cc]["opcode"]=="call",
               "boot_prefab_noise_settings_boundary_unverified")
    return r'''
#include "cuphead_boot_prefab_awake.h"
#include "cuphead_boot_statics.h"
#include "cuphead_object_arena.h"

CupBootPrefabAwake cup_aot_boot_prefab_awake(unsigned char *cuphead,
    unsigned char *noise_prototype,CupBootNoiseInstantiate instantiate,void *noise_context,
    CupBootSettingsGetData get_data,void *settings_context)
{
    const uint32_t generation=cup_rt_generation();
    const CupBootPrefabAwake prefix=cup_aot_boot_prefab_awake_prefix(cuphead);
    if (prefix!=CUP_PREFAB_AWAKE_CONTINUE)
        return prefix==CUP_PREFAB_AWAKE_DUPLICATE_RETURN ? prefix : CUP_PREFAB_AWAKE_FAULT;
    unsigned char *current=0;
    if (!cup_aot_boot_noise_resume(cuphead,noise_prototype,instantiate,noise_context) ||
        !cup_aot_boot_settings_resume(cuphead,get_data,settings_context) ||
        generation!=cup_rt_generation() || !cup_u_boot_read_current(&current) || current!=cuphead)
        return CUP_PREFAB_AWAKE_FAULT;
    return CUP_PREFAB_AWAKE_COMPLETE;
}
'''
