"""Bind source-order startup component records to independently proved ABIs."""
from collections import Counter
import re

from .cuphead_prefab_binding import ENGINE_TAGS,size_ok
from .cuphead_stage_managed_storage import RawStorage,StageStorageError,UNITY_UI
from .cuphead_startup_prefab_source import GAME,need


# Reserve this one bank for proof-linked UnityEngine.UI TypeDefs.
# Game TypeDefs, engine component wrappers, and generic CLR objects use
# disjoint ranges. The image digest remains part of each binding receipt.
UI_NATIVE_BASE=0x02a00000
UI_NATIVE_LIMIT=0x02b00000

# Public SDK names only; other class/field identities remain private.
SAFE_UI_REFERENCE_FAMILIES={
    "UnityEngine.Events.UnityAction":"event_action","UnityEngine.Events.UnityEvent":"event",
    "UnityEngine.Events.UnityEventBase":"event_base","UnityEngine.UI.VertexHelper":"vertex_helper",
    "UnityEngine.UI.ICanvasElement":"canvas_element","UnityEngine.TextGenerator":"text_generator",
    "UnityEngine.Font":"font","UnityEngine.CanvasRenderer":"canvas_renderer",
    "UnityEngine.Material":"material","UnityEngine.RectTransform":"rect_transform",
    "UnityEngine.DrivenRectTransformTracker":"driven_rect_tracker","UnityEngine.UIVertex":"ui_vertex",
    "UnityEngine.UI.Navigation":"ui_navigation","UnityEngine.UI.SpriteState":"sprite_state",
    "UnityEngine.Color32":"color32","UnityEngine.Rect":"rect",
    "UnityEngine.TextAnchor":"text_anchor","UnityEngine.FontStyle":"font_style",
    "UnityEngine.HorizontalWrapMode":"horizontal_wrap","UnityEngine.VerticalWrapMode":"vertical_wrap",
    "UnityEngine.DrivenTransformProperties":"driven_transform_flags",
    "CullStateChangedEvent":"cull_state_event","UnityEngine.RectOffset":"rect_offset","UnityEngine.AnimationCurve":"animation_curve",
    "UnityEngine.UI.CoroutineTween.TweenRunner`1":"tween_runner",
}

SAFE_MANAGED_MODULE_FAMILIES={"UnityEngine.UI":"unity_ui","Rewired_Core":"rewired",
                              "Rewired_Core.dll":"rewired","mscorlib":"clr"}
SAFE_MANAGED_BASE_TYPES={
    "UnityEngine.EventSystems.PointerInputModule":"ui_pointer_input",
    "UnityEngine.EventSystems.BaseInputModule":"ui_base_input",
    "UnityEngine.UI.BaseMeshEffect":"ui_mesh_effect","UnityEngine.EventSystems.UIBehaviour":"ui_behaviour",
    "UnityEngine.UI.CanvasScaler":"ui_canvas_scaler","UnityEngine.UI.Button":"ui_button",
    "UnityEngine.UI.Slider":"ui_slider","UnityEngine.UI.Toggle":"ui_toggle",
    "UnityEngine.UI.Text":"ui_text","UnityEngine.UI.MaskableGraphic":"ui_maskable_graphic",
}

SAFE_MANAGED_TYPE_FAMILIES={
    "AssetLoader`1":"asset_loader","System.Action`1":"action1","System.Action`2":"action2","System.Func`1":"func1","System.Func`2":"func2",
    "System.Collections.Generic.List`1":"list","System.Collections.Generic.Dictionary`2":"dictionary",
    "System.Collections.Generic.HashSet`1":"hashset","UnityEngine.Events.UnityEvent`1":"unity_event1",
    "UnityEngine.UI.Navigation":"ui_navigation","UnityEngine.UI.SpriteState":"sprite_state",
}

SAFE_SCOPE_TYPES={
    "System.Object":"clr_object","System.ValueType":"clr_value","System.Enum":"clr_enum",
    "System.MulticastDelegate":"clr_delegate","System.Action":"clr_action","System.Action`1":"action1",
    "UnityEngine.MonoBehaviour":"engine_behaviour","UnityEngine.Behaviour":"engine_behaviour_base",
    "UnityEngine.ScriptableObject":"engine_scriptable","UnityEngine.Object":"engine_object",
    "UnityEngine.EventSystems.UIBehaviour":"ui_behaviour","UnityEngine.RectOffset":"rect_offset",
    "UnityEngine.Events.UnityEventBase":"event_base","UnityEngine.Events.UnityAction":"event_action",
    "UnityEngine.Font":"engine_font","UnityEngine.RectTransform":"rect_transform",
    "UnityEngine.Events.UnityEvent`1":"unity_event1","UnityEngine.Events.UnityEvent`2":"unity_event2",
    "UnityEngine.Events.UnityAction`1":"unity_action1","UnityEngine.Events.UnityAction`2":"unity_action2",
    "UnityEngine.Texture2D":"texture2d","UnityEngine.AudioClip":"audio_clip",
    "UnityEngine.U2D.SpriteAtlas":"sprite_atlas","System.Collections.Generic.List`1":"list",
}

SAFE_SCOPE_PROOFS={
    "asset_loader_prefix":"asset_loader","sprite_atlas_request_storage":"atlas_request",
    "ui_pointer_input_prefix":"ui_pointer","prove_ui_nested_event_reference":"ui_event",
    "driven_rect_tracker":"rect_tracker","resolve_closed_container":"generic_container",
    "prove_closed_clr_parent":"generic_parent","prove_engine_object":"engine_inheritance",
    "prove_plain_engine_reference":"engine_class","value_shape":"engine_value",
}
SAFE_OPAQUE_ORIGINS={"linked","nested","local_struct","local_enum","local_other"}
SAFE_OPAQUE_MODULES={"UnityEngine":"unity_facade","UnityEngine.CoreModule":"core",
    "UnityEngine.UI":"ui","UnityEngine.AnimationModule":"animation","UnityEngine.UIModule":"ui_engine",
    "UnityEngine.TextRenderingModule":"text","UnityEngine.Physics2DModule":"physics2d",
    "System":"system","mscorlib":"clr","Rewired_Core":"rewired"}


SAFE_STORAGE_GAPS={
    "unverified_component_inheritance","unverified_asset_loader_prefix","unverified_sprite_atlas_request_storage","unverified_language_value_layout","unverified_game_sequential_value","unverified_component_layout","managed_storage_capacity",
    "unsupported_field_storage","unsupported_generic_storage","unsupported_reference_external_image",
    "unverified_tmp_tag_stack_storage","unverified_color32_storage","unverified_engine_bounds_storage",
    "unsupported_reference_base_shape","unsupported_reference_clr_class","opaque_value_storage",
    "unverified_script_typedef","linked_reference_image_unavailable","linked_reference_identity_mismatch",
    "linked_ui_prefix_image_mismatch","linked_ui_prefix_identity_mismatch",
    "linked_ui_reference_unverified","declared_reference_module_mismatch","unverified_engine_forwarder",
    "unverified_plain_engine_reference","unverified_ui_pointer_input_prefix","unverified_ui_tween_storage","unverified_rewired_store_prefix","unverified_rewired_input_prefix","unverified_rewired_reference_storage",
    "unverified_driven_rect_tracker","unverified_driven_rect_tracker_empty_size",
    "unverified_ui_embedded_value","unverified_ui_vertex_array","unverified_engine_i32_enum",
    "unverified_ui_closed_event_receiver","unverified_ui_closed_event_spec","unverified_ui_closed_event_signature",
    "unverified_ui_closed_event_format","unverified_ui_closed_event_argument","unverified_ui_closed_event_generic",
    "unverified_ui_closed_event_parent",
    "unverified_engine_event_reference","unverified_ui_zero_prefix","unsupported_value_type","unsupported_field_signature",
    "unverified_concrete_script","linked_reference_typedef_not_unique","linked_reference_metadata_unavailable",
    "unsupported_direct_reference_scope_kind","unsupported_module_local_typeref","unsupported_module_ref_typeref",
    "unresolved_assembly_ref_typeref","misdeclared_reference_storage","unresolved_reference_base",
    "unexpected_nested_reference_scope","unsigned_clr_scope","engine_reference_inheritance_unverified",
    "engine_reference_unverified_root","nested_reference_clr_storage_unverified",
    "nested_reference_external_image_unverified","nested_reference_linked_owner_unverified",
    "nested_reference_open_generic_unverified","nested_reference_source_chain_unverified",
    "nested_reference_terminal_scope_kind_unverified","unsupported_ui_value_layout",
    "unsupported_ui_value_reference","unsupported_ui_value_capacity","noncanonical_field_order",
    "noncanonical_instance_field","canonical_parent_missing","canonical_parent_conflict",
    "declared_reference_name_mismatch","unverified_linked_layout","linked_ui_wrong_origin",
}


def collect(prefab,digest,engine_sizes,managed):
    need(prefab.get("original_assembly_sha256")==digest and 1<=len(prefab["owners"])<=128 and
         set(engine_sizes)<=set(ENGINE_TAGS) and size_ok(engine_sizes.get("GameObject")),
         "boot_prefab_abi_wrong_source")
    resolved,counts,engine_missing,managed_missing=[],Counter(),Counter(),Counter()
    memo={}
    identities={}
    reasons={}
    details={}
    managed_families=Counter()
    for owner_index,owner in enumerate(prefab["owners"]):
        for component in owner["components"]:
            kind=component["kind"]
            if kind=="MonoBehaviour":
                identity=tuple(component.get("script") or ())
                need(len(identity)==3 and all(type(p) is str for p in identity),
                     "boot_prefab_abi_invalid_script")
                asm,namespace,type_name=identity
                abi=None
                if asm not in (GAME,"Assembly-CSharp"):
                    counts["foreign_script"]+=1
                else:
                    key=(GAME,namespace,type_name)
                    if key not in memo:
                        try:
                            value=managed(key)
                        except StageStorageError as exc:
                            value=None
                            reasons[key]=str(exc) if str(exc) in SAFE_STORAGE_GAPS else "other"
                            details[key]=dict(exc.private)
                        if value is not None:
                            need(tuple(value.get(k) for k in ("abi","assembly","assembly_sha256",
                                      "inherits_verified_engine_monobehaviour","namespace","class"))==
                                 ("cuphead-arm32-source-component-v1",GAME,digest,True,namespace,type_name),
                                 "boot_prefab_abi_script_identity_mismatch")
                            tag,size=(value.get(k) for k in ("typedef_token","instance_payload_bytes"))
                            need(type(tag) is int and 0x02000000<tag<UI_NATIVE_BASE and size_ok(size) and
                                 (tag not in identities or identities[tag]==key),
                                 "boot_prefab_abi_bad_managed_layout")
                            identities[tag]=key
                            value=(tag,size)
                        memo[key]=value
                    abi=memo[key]
                    counts["managed" if abi else "managed_unverified"]+=1
                    if not abi:
                        managed_missing[reasons.get(key,"other")]+=1
                        evidence=details.get(key,{})
                        if "base_module" in evidence:
                            managed_families[SAFE_MANAGED_MODULE_FAMILIES.get(evidence["base_module"],"other_base")]+=1
                        if "base_type" in evidence:
                            managed_families[SAFE_MANAGED_BASE_TYPES.get(evidence["base_type"],"other_base_type")]+=1
                        for context in ("expected","actual"):
                            if "scope_"+context in evidence:
                                managed_families[context+"_"+SAFE_SCOPE_TYPES.get(evidence["scope_"+context],"other")]+=1
                        if "scope_proof" in evidence:
                            managed_families["proof_"+SAFE_SCOPE_PROOFS.get(evidence["scope_proof"],"other")]+=1
                        if "opaque_origin" in evidence:
                            origin=evidence["opaque_origin"]
                            managed_families["opaque_"+(origin if origin in SAFE_OPAQUE_ORIGINS else "other")]+=1
                        if "opaque_module" in evidence:
                            managed_families["opaque_module_"+SAFE_OPAQUE_MODULES.get(evidence["opaque_module"],"other")]+=1
                        if "type_name" in evidence:
                            name=evidence["type_name"]
                            alias=SAFE_MANAGED_TYPE_FAMILIES.get(name) or SAFE_UI_REFERENCE_FAMILIES.get(name)
                            managed_families[alias or "other_type"]+=1
            elif kind!="GameObject" and kind in engine_sizes:
                tag,size=ENGINE_TAGS[kind],engine_sizes[kind]
                need(size_ok(size),"boot_prefab_abi_bad_engine_layout")
                abi=(tag,size)
                counts["engine"]+=1
            else:
                abi=None
                counts["engine_unmapped"]+=1
                engine_missing[kind]+=1
            resolved.append(None if abi is None else (owner_index,*abi))
    need(1<=len(resolved)<=1024,"boot_prefab_abi_component_count")
    return {"owner_count":len(prefab["owners"]),"owner_size":engine_sizes["GameObject"],
            "components":resolved,"counts":counts,"engine_missing":engine_missing,"managed_missing":managed_missing,
            "managed_families":managed_families,"private_managed_refusals":[
                {"identity":key,"gap":reasons[key],**details[key]} for key in sorted(details)]}


def linked_ui_layouts(prefab,raw,canonical):
    """Scoped private layouts; never substitute a foreign RID for a game tag."""
    ui_rows={}
    components=(comp for owner in prefab["owners"] for comp in owner["components"])
    for slot,comp in enumerate(components):
        script=tuple(comp.get("script") or ())
        if (comp["kind"]=="MonoBehaviour" and len(script)==3
                and script[0] in (UNITY_UI,UNITY_UI+".dll")):
            ui_rows.setdefault((UNITY_UI+".dll",*script[1:]),[]).append(slot)
    result={"source_rows":sum(map(len,ui_rows.values())),"verified_rows":0,
            "layouts":[],"component_slots":[],"execution":False,"linked_image_sha256":None,
            "layout_gaps":Counter(),"reference_families":Counter(),"private_refusals":[]}
    if not ui_rows:
        return result
    try:
        linked=raw.linked_ui()
    except StageStorageError as exc:
        result["layout_gaps"][str(exc) if str(exc) in SAFE_STORAGE_GAPS else "unlinked_ui_image"]+=result["source_rows"]
        return result
    result["linked_image_sha256"]=linked.digest
    for scope in sorted(ui_rows):
        try:
            layout=linked.build(scope,canonical)
        except StageStorageError as exc:
            label=str(exc) if str(exc) in SAFE_STORAGE_GAPS else "other"
            result["layout_gaps"][label]+=len(ui_rows[scope])
            result["private_refusals"].append({"identity":scope,"reason":label,**exc.private})
            if "type_name" in exc.private:
                family=SAFE_UI_REFERENCE_FAMILIES.get(exc.private["type_name"],"other")
                result["reference_families"][family]+=len(ui_rows[scope])
            continue
        layout_index=len(result["layouts"])
        result["layouts"].append(layout)
        result["component_slots"].extend([slot,layout_index] for slot in ui_rows[scope])
        result["verified_rows"]+=len(ui_rows[scope])
    result["component_slots"].sort()
    return result


def verify_ui_storage_layouts(proofs,digest):
    """Validate linked UI image proofs and allocate disjoint native tags."""
    need(type(digest) is str and re.fullmatch(r"[a-f0-9]{64}",digest),"boot_ui_image_digest")
    need(isinstance(proofs,(list,tuple)) and len(proofs)<=1024,"boot_ui_slot_count")
    identities,scopes={},set()
    for proof in proofs:
        abi=proof["authoritative_component"]
        scope=(abi.get("namespace"),abi.get("class"))
        token,size=abi.get("typedef_token"),abi.get("instance_payload_bytes")
        need(abi.get("abi")=="cuphead-arm32-source-component-v1" and
             abi.get("assembly")==proof.get("assembly")==UNITY_UI+".dll" and
             abi.get("assembly_sha256")==proof.get("assembly_sha256")==digest and
             abi.get("inherits_verified_engine_monobehaviour") is True and
             all(type(v) is str for v in scope) and scope[1] and scope not in scopes and
             type(token) is int and 0x02000000<token<0x02100000 and token not in identities and
             size_ok(size) and size<=65532 and size%4==0 and
             proof.get("object_sizes",{}).get(f"0x{token:08x}")==size and
             proof.get("ref_types",{}).get(f"0x{token:08x}")==(".".join(scope)).lstrip("."),
             "boot_ui_scoped_layout")
        tag=UI_NATIVE_BASE|(token&0x000fffff)
        need(UI_NATIVE_BASE<tag<UI_NATIVE_LIMIT,"boot_ui_tag_bank")
        identities[token]=(scope,tag,size)
        scopes.add(scope)
    return identities


def bind_linked_ui(prefab,report,evidence):
    """Fill only the slots with complete image-scoped allocation evidence.

    A field-size proof does not authorize running Awake or treating zero-fill
    as authored serialized state. This table is storage, not lifecycle.
    """
    if not evidence["component_slots"]:
        return
    digest=evidence["linked_image_sha256"]
    need(type(digest) is str and re.fullmatch(r"[0-9a-f]{64}",digest),"boot_ui_image_digest")
    source=[(i,c) for i,o in enumerate(prefab["owners"]) for c in o["components"]]
    prepared={}
    proofs=evidence["layouts"]
    need(len(source)==len(report["components"]) and
         len(evidence["component_slots"])==evidence["verified_rows"]<=evidence["source_rows"],
         "boot_ui_slot_count")
    identities=verify_ui_storage_layouts(proofs,digest)
    previous=-1
    for slot,layout_index in evidence["component_slots"]:
        need(type(slot) is int and previous<slot<len(source) and type(layout_index) is int and
             0<=layout_index<len(proofs) and report["components"][slot] is None,
             "boot_ui_source_slot")
        owner,component=source[slot]
        scope,tag,size=identities[proofs[layout_index]["authoritative_component"]["typedef_token"]]
        script=tuple(component.get("script") or ())
        need(component["kind"]=="MonoBehaviour" and len(script)==3 and
             script[0] in (UNITY_UI,UNITY_UI+".dll") and script[1:]==scope,
             "boot_ui_source_identity")
        prepared[slot]=(owner,tag,size)
        previous=slot
    for slot,row in prepared.items():
        report["components"][slot]=row
    report["counts"]["foreign_ui_bound"]+=len(prepared)
    report["counts"]["foreign_script"]-=len(prepared)
    evidence["runtime_storage_tags"]=[
        {"image_sha256":digest,"typedef_token":token,"native_tag":tag}
        for token,(_,tag,_) in sorted(identities.items())]



def prove(prefab,md,digest,canonical):
    from .cuphead_prefab_engine_abi import probe_native_prefab_engine_sizes
    raw=RawStorage(md,digest)
    sizes=probe_native_prefab_engine_sizes()
    components=[c for owner in prefab["owners"] for c in owner["components"]]
    canvas=[i for i,c in enumerate(components) if c["kind"]=="Canvas"]
    rows=prefab.get("canvas_view")
    if (not isinstance(rows,list) or not all(isinstance(row,list) and len(row)==14 for row in rows)
            or [row[0] for row in rows]!=canvas):
        sizes.pop("Canvas")
    report=collect(prefab,digest,sizes,
                   lambda identity:raw.build(identity,canonical)["authoritative_component"])
    report["linked_ui"]=linked_ui_layouts(prefab,raw,canonical)
    bind_linked_ui(prefab,report,report["linked_ui"])
    return report


def emit(report):
    rows=report["components"]
    need(1<=len(rows)<=1024 and all(r is not None for r in rows),"boot_prefab_abi_component_plan_incomplete")
    body=",\n".join("{"+",".join(f"0x{x:08x}u" for x in row)+"}" for row in rows)
    return f'''
#include "cuphead_boot_prefab_abi.h"
const CupPrefabComponentSpec cup_boot_prefab_component_abi[]={{
{body}
}};
const uint32_t cup_boot_prefab_component_abi_count={len(rows)}u;
const uint32_t cup_boot_prefab_gameobject_size={report["owner_size"]}u;
'''


def emit_source_structure(prefab,report,*,scalar_rows,reference_rows):
    """Wire complete ABI and authored source rows to the native transaction.

    Emits no lifecycle or scene-admission callback. An incomplete ABI or
    unsourced stock UI component is a hard refusal, not zero-filled data.
    """
    rows=report["components"]
    owners=prefab["owners"]
    flat=[c for o in owners for c in o["components"]]
    spatial=prefab.get("spatial")
    canvas=prefab.get("canvas")
    views=prefab.get("canvas_view")
    need(bool(rows) and all(r is not None for r in rows) and len(rows)==len(flat)
         and report["owner_count"]==len(owners),"boot_prefab_source_abi_incomplete")
    need(isinstance(spatial,dict) and len(spatial.get("rows",()))==len(owners)
         and isinstance(canvas,dict) and isinstance(views,list) and
         len(prefab.get("activation_links") or ())==3,"boot_prefab_source_rows_missing")
    need(type(scalar_rows) is int and scalar_rows>=0 and type(reference_rows) is int and reference_rows>=0,
         "boot_prefab_source_field_count")
    def exact(kind,indices):
        need(indices==[i for i,c in enumerate(flat) if c["kind"]==kind],"boot_prefab_source_ui_order")
    exact("CanvasRenderer",canvas["renderers"])
    exact("CanvasGroup",[r[0] for r in canvas["groups"]])
    exact("Canvas",[r[0] for r in views])
    scalars=("""    plan.scalar_slots=cup_boot_prefab_ui_scalar_slots;
    plan.scalar_slot_count=cup_boot_prefab_ui_scalar_slot_count;
    plan.scalar_writes=cup_boot_prefab_ui_scalar_writes;
    plan.scalar_write_count=cup_boot_prefab_ui_scalar_write_count;
""" if scalar_rows else """    plan.scalar_slots=0;
    plan.scalar_slot_count=0;
    plan.scalar_writes=0;
    plan.scalar_write_count=0;
""")
    references=("""    plan.extra_slots=cup_boot_prefab_ui_ref_slots;
    plan.extra_slot_count=cup_boot_prefab_ui_ref_slot_count;
    plan.extra_fixups=cup_boot_prefab_ui_ref_writes;
    plan.extra_fixup_count=cup_boot_prefab_ui_ref_write_count;
""" if reference_rows else """    plan.extra_slots=0;
    plan.extra_slot_count=0;
    plan.extra_fixups=0;
    plan.extra_fixup_count=0;
""")
    extra_checks=(" ||\n        cup_boot_prefab_ui_scalar_write_count!="+str(scalar_rows)+"u") if scalar_rows else ""
    if reference_rows:
        extra_checks+=" ||\n        cup_boot_prefab_ui_ref_write_count!="+str(reference_rows)+"u"
    return f'''
/* Original source-wired structural clone. No Awake or scene publication. */
#include "cuphead_boot_prefab_abi.h"
#include "cuphead_boot_prefab_structure.h"
int cup_boot_prefab_materialize_source_structure(uint32_t generation,
    unsigned char **owners,uint32_t owner_count,unsigned char **components,uint32_t component_count)
{{
    if (owner_count!={len(owners)}u || component_count!={len(rows)}u ||
        cup_boot_prefab_spatial_count!=owner_count || cup_boot_prefab_component_abi_count!=component_count ||
        cup_boot_prefab_canvas_view_count!={len(views)}u ||
        cup_boot_prefab_canvas_group_count!={len(canvas['groups'])}u ||
        cup_boot_prefab_canvas_renderer_count!={len(canvas['renderers'])}u{extra_checks})
        return 0;
    const CupBootCanvasCatalog catalog={{
        cup_boot_prefab_canvas_groups,cup_boot_prefab_canvas_group_count,
        cup_boot_prefab_canvas_renderer_slots,cup_boot_prefab_canvas_renderer_count
    }};
    CupBootPrefabStructurePlan plan;
    plan.spatial=cup_boot_prefab_spatial;
    plan.name_units=cup_boot_prefab_names;
    plan.spatial_count=owner_count;
    plan.name_count=cup_boot_prefab_name_count;
    plan.owner_payload_bytes=cup_boot_prefab_gameobject_size;
    plan.activation=&cup_boot_prefab_activation;
    plan.components=cup_boot_prefab_component_abi;
    plan.component_count=component_count;
    plan.canvas=cup_boot_prefab_canvas_views;
    plan.canvas_count=cup_boot_prefab_canvas_view_count;
    plan.ui_catalog=&catalog;
{scalars}{references}    return cup_u_boot_prefab_materialize_structure(generation,&plan,owners,components);
}}
'''


def emit_source_clone_admission():
    """Wire the production admission step to the same private structural ABI."""
    return r'''
#include "cuphead_boot_prefab_abi.h"
#include "cuphead_boot_prefab_admission.h"

int cup_boot_prefab_admit_source_clone(uint32_t generation,uint32_t checkpoint,
    unsigned char *const *owners,uint32_t owner_count,unsigned char *const *components,
    uint32_t component_count,const uint8_t *excluded,uint32_t exclusion_count,unsigned char **out)
{
    if (component_count!=cup_boot_prefab_component_abi_count)
        return 0;
    return cup_u_boot_prefab_admit_clone(generation,checkpoint,&cup_boot_prefab_activation,
        cup_boot_prefab_gameobject_size,cup_boot_prefab_component_abi,owners,owner_count,
        components,component_count,excluded,exclusion_count,out);
}
'''


def emit_source_clone_awake():
    """No synthetic Awake completion: propagate only the original full return."""
    return r'''
#include "cuphead_boot_prefab_admission.h"
#include "cuphead_object_arena.h"

typedef struct {
    CupBootCloneAwakeServices services;
    unsigned char *receiver;
    uint32_t generation;
    uint8_t attempted,complete,fault;
} CupheadAwakeDispatch;
static CupheadAwakeDispatch *active_awake;

static int invoke_cuphead(void *ticket,unsigned char *receiver)
{
    CupheadAwakeDispatch *a=active_awake;
    if (!a || ticket!=a) return 0;
    if (!a->receiver || a->fault || a->attempted || receiver!=a->receiver ||
        a->generation!=cup_rt_generation()) {
        a->fault=1;
        return 0;
    }
    a->attempted=1;
    const CupBootCloneAwakeServices *s=&a->services;
    a->complete=cup_aot_boot_prefab_awake(receiver,s->noise_prototype,s->instantiate_noise,
           s->noise_context,s->get_settings,s->settings_context)==CUP_PREFAB_AWAKE_COMPLETE;
    return a->complete && !a->fault && a->generation==cup_rt_generation();
}

int cup_boot_prefab_awake_source_clone(uint32_t generation,uint32_t checkpoint,
    unsigned char *const *owners,uint32_t owner_count,unsigned char *const *components,
    uint32_t component_count,const uint8_t *excluded,uint32_t exclusion_count,
    const CupBootCloneAwakeServices *services,unsigned char **out)
{
    if (active_awake || !out || !services || !services->noise_prototype ||
        !services->instantiate_noise || !services->get_settings || !services->dispatch_lifecycle ||
        !generation || generation!=cup_rt_generation())
        return 0;
    CupheadAwakeDispatch a={.services=*services,.generation=generation};
    active_awake=&a;
    const int ok=cup_boot_prefab_admit_source_clone(generation,checkpoint,owners,owner_count,components,
                        component_count,excluded,exclusion_count,&a.receiver) && a.receiver &&
        generation==cup_rt_generation() &&
        a.services.dispatch_lifecycle(a.services.lifecycle_context,generation,a.receiver,owners,owner_count,
                        components,component_count,invoke_cuphead,&a)==1 &&
        a.attempted && a.complete && !a.fault && generation==cup_rt_generation();
    active_awake=0;
    if (!ok) return 0;
    *out=a.receiver;
    return 1;
}

'''


def emit_source_resource_provider(key):
    # Key already verified against the original managed method and resource table.
    need(type(key) is str and 0<len(key)<=240 and all(0x20<=ord(c)<0x7f for c in key),
         "boot_prefab_resource_literal_unverified")
    units=",".join(str(ord(c))+"u" for c in key)
    return f'''
#include "cuphead_boot_prefab_abi.h"
#include "cuphead_boot_prefab_resource_provider.h"

int cup_boot_prefab_bind_source_resource(uint32_t generation,const CupBootPrefabResourceServices *services)
{{
    static const uint16_t key[]={{{units}}};
    static const CupBootPrefabResourcePlan plan={{
        &cup_boot_prefab_activation,key,{len(key)}u,
        cup_boot_prefab_materialize_source_structure,cup_boot_prefab_awake_source_clone,
        cup_boot_prefab_restore_source_behaviours
    }};
    return cup_u_bind_boot_prefab_source_resource(generation,&plan,services);
}}
'''


def execute_source_structure_arm11(source,compiler,*,owners,components,scalar_rows,reference_rows,behaviour_rows=0):
    """Execute the private source structure and verify outputs, never Awake."""
    from .cuphead_player_template_native import run_private_arm11
    need(type(owners) is int and 1<=owners<=128 and type(components) is int and
         1<=components<=1024 and type(scalar_rows) is int and 0<=scalar_rows<=1024 and
         type(reference_rows) is int and 0<=reference_rows<=1024 and
         type(behaviour_rows) is int and 0<=behaviour_rows<=256,
         "boot_prefab_arm11_fixture_capacity")
    prefix=(f"#define OWNERS {owners}u\n#define COMPONENTS {components}u\n"
            f"#define SCALARS {scalar_rows}u\n#define REFS {reference_rows}u\n"
            f"#define BEHAVIOURS {behaviour_rows}u\n")
    witness=r'''
#include "cuphead_boot_prefab_abi.h"
#include "cuphead_boot_prefab_fixups.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
static _Alignas(8) unsigned char arena[512u*1024u];
static unsigned char *owners[OWNERS],*components[COMPONENTS];

#if SCALARS || REFS
static unsigned char *member(uint32_t i)
{
    return i<OWNERS ? owners[i] : i-OWNERS<COMPONENTS ? components[i-OWNERS] : 0;
}
static uint32_t word(const unsigned char *p)
{
    return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
}
#endif
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        !cup_boot_prefab_materialize_source_structure(cup_rt_generation(),owners,OWNERS,components,COMPONENTS))
        return 1;
    if (cup_boot_prefab_activation.owner_count!=OWNERS || cup_boot_prefab_activation.component_count!=COMPONENTS)
        return 2;
    for (uint32_t i=0;i<OWNERS;++i) {
        const unsigned char *name=0;
        if (!owners[i] || !cup_u_read_named_gameobject(owners[i],&name) || !name) return 3;
    }
    for (uint32_t i=0;i<COMPONENTS;++i) {
        const CupPrefabComponentSpec *s=&cup_boot_prefab_component_abi[i];
        unsigned char *owner=0;
        if (s->owner_index>=OWNERS || !components[i] || cup_rt_typeof(components[i])!=s->exact_native_tag ||
            !cup_u_read_component_gameobject(components[i],&owner) || owner!=owners[s->owner_index]) return 4;
    }
#if BEHAVIOURS
    if (!cup_boot_prefab_restore_source_behaviours(cup_rt_generation(),components,COMPONENTS))
        return 9;
    for (uint32_t i=0;i<BEHAVIOURS;++i) {
        const uint32_t *r=cup_boot_prefab_authored_behaviours[i];
        uint32_t enabled=2u;
        if (r[0]>=COMPONENTS ||
            !cup_u_read_authored_behaviour_enabled(components[r[0]],&enabled) || enabled!=r[2])
            return 10;
    }
#endif
#if SCALARS
    for (uint32_t i=0;i<SCALARS;++i) {
        const CupPrefabScalarWrite *w=&cup_boot_prefab_ui_scalar_writes[i];
        if (w->slot_index>=cup_boot_prefab_ui_scalar_slot_count) return 5;
        const CupPrefabScalarSlot *s=&cup_boot_prefab_ui_scalar_slots[w->slot_index];
        const unsigned char *src=member(w->source_index);
        if (!src || (s->kind==CUP_PREFAB_BOOL ? src[s->offset] : word(src+s->offset))!=w->bits) return 6;
    }
#endif
#if REFS
    for (uint32_t i=0;i<REFS;++i) {
        const CupPrefabReferenceFixup *w=&cup_boot_prefab_ui_ref_writes[i];
        if (w->slot_index>=cup_boot_prefab_ui_ref_slot_count) return 7;
        const CupPrefabReferenceSlot *s=&cup_boot_prefab_ui_ref_slots[w->slot_index];
        const unsigned char *src=member(w->source_index);
        const unsigned char *dest=w->target_index==UINT32_MAX ? 0 : member(w->target_index);
        if (!src || (w->target_index!=UINT32_MAX && !dest) ||
            word(src+s->offset)!=(uint32_t)(uintptr_t)dest) return 8;
    }
#endif
    return 0;
}
'''
    run_private_arm11(prefix+source+witness,compiler,extra_sources=(
        "cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c",
        "cuphead_boot_prefab_structure.c","cuphead_managed_string.c","cuphead_unity_scene_view_state.c"))
