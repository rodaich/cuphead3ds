"""Bind source-order startup component records to independently proved ABIs."""
from collections import Counter

from .cuphead_prefab_binding import ENGINE_TAGS,size_ok
from .cuphead_stage_managed_storage import RawStorage,StageStorageError,UNITY_UI
from .cuphead_startup_prefab_source import GAME,need


SAFE_STORAGE_GAPS={
    "unverified_component_inheritance","unverified_component_layout","managed_storage_capacity",
    "unsupported_field_storage","unsupported_generic_storage","unsupported_reference_external_image",
    "unsupported_reference_base_shape","unsupported_reference_clr_class","opaque_value_storage",
    "unverified_script_typedef","linked_reference_image_unavailable","linked_reference_identity_mismatch",
}


def collect(prefab,digest,engine_sizes,managed):
    need(prefab.get("original_assembly_sha256")==digest and 1<=len(prefab["owners"])<=128 and
         set(engine_sizes)<=set(ENGINE_TAGS) and size_ok(engine_sizes.get("GameObject")),
         "boot_prefab_abi_wrong_source")
    resolved,counts,engine_missing,managed_missing=[],Counter(),Counter(),Counter()
    memo={}
    identities={}
    reasons={}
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
                        if value is not None:
                            need(tuple(value.get(k) for k in ("abi","assembly","assembly_sha256",
                                      "inherits_verified_engine_monobehaviour","namespace","class"))==
                                 ("cuphead-arm32-source-component-v1",GAME,digest,True,namespace,type_name),
                                 "boot_prefab_abi_script_identity_mismatch")
                            tag,size=(value.get(k) for k in ("typedef_token","instance_payload_bytes"))
                            need(type(tag) is int and 0x02000000<tag<0x02f00000 and size_ok(size) and
                                 (tag not in identities or identities[tag]==key),
                                 "boot_prefab_abi_bad_managed_layout")
                            identities[tag]=key
                            value=(tag,size)
                        memo[key]=value
                    abi=memo[key]
                    counts["managed" if abi else "managed_unverified"]+=1
                    if not abi:
                        managed_missing[reasons.get(key,"other")]+=1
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
            "components":resolved,"counts":counts,"engine_missing":engine_missing,"managed_missing":managed_missing}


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
            "layouts":[],"component_slots":[],"execution":False}
    if not ui_rows:
        return result
    try:
        linked=raw.linked_ui()
    except StageStorageError:
        return result
    for scope in sorted(ui_rows):
        try:
            layout=linked.build(scope,canonical)
        except StageStorageError:
            continue
        layout_index=len(result["layouts"])
        result["layouts"].append(layout)
        result["component_slots"].extend([slot,layout_index] for slot in ui_rows[scope])
        result["verified_rows"]+=len(ui_rows[scope])
    result["component_slots"].sort()
    return result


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
