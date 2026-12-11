"""Bind strict authored UI scalars to verified fields in the startup clone."""
from .cuphead_prefab_scalar_source import KINDS,VerifiedScalarRows
from .cuphead_stage_managed_storage import UNITY_UI
from .cuphead_startup_prefab_source import need


def capture(owners,scalars,rgba=None):
    """Only the resolver's exact-byte script-derived rows, never stock fields."""
    result=[]
    components=(c for o in owners for c in o["components"])
    for slot,c in enumerate(components):
        script=c.get("script")
        if (c["kind"]!="MonoBehaviour" or c["status"]!="script_generated" or not script
                or script[0] not in (UNITY_UI,UNITY_UI+".dll")):
            continue
        words=scalars.get((*c["scope"],"MonoBehaviour"))
        need(isinstance(words,dict),"boot_ui_missing_strict_scalars")
        captured={"slot":slot,"scope":c["scope"],"script":script,"words":words}
        if rgba is not None:
            values=rgba.get((*c["scope"],"MonoBehaviour"))
            need(isinstance(values,dict),"boot_ui_missing_strict_rgba")
            if values:
                captured["rgba"]=values
        result.append(captured)
    return result


def bind(prefab,abi):
    """Return writes suitable for the existing atomic ARM32 prefab materializer.

    Supported here are exact primitive top-level words. Unknown, nested,
    ambiguous/shadowed, or differently typed fields remain unmaterialized.
    No class is considered initialized by a successful subset of its fields.
    """
    ui=abi["linked_ui"]
    layouts=dict(ui["component_slots"])
    prefixes=ui["layouts"]
    components=[(i,c) for i,o in enumerate(prefab["owners"]) for c in o["components"]]
    need(len(components)==len(abi["components"]) and abi["owner_count"]==len(prefab["owners"]),
         "boot_ui_scalar_component_count")
    tags={row["typedef_token"]:row["native_tag"] for row in ui.get("runtime_storage_tags",())}
    fields={}
    slots,writes,seen=[],[],{}
    captured,unbound=0,0
    previous=-1
    for source in prefab.get("strict_ui_scalars") or ():
        index=source["slot"]
        need(type(index) is int and previous<index<len(components),"boot_ui_scalar_bad_slot")
        previous=index
        owner,c=components[index]
        words=source["words"]
        need(c["kind"]=="MonoBehaviour" and c["status"]=="script_generated" and
             tuple(c["scope"])==tuple(source["scope"]) and
             tuple(c["script"])==tuple(source["script"]) and c["script"][0] in (UNITY_UI,UNITY_UI+".dll") and
             isinstance(words,dict),"boot_ui_scalar_wrong_source")
        captured+=1
        candidates={}
        if index in layouts:
            key=layouts[index]
            layout=prefixes[key]
            proof=layout["authoritative_component"]
            tag,size=tags[proof["typedef_token"]],proof["instance_payload_bytes"]
            need(abi["components"][index]==(owner,tag,size) and
                 tuple(c["script"][1:])==(proof["namespace"],proof["class"]) and
                 proof["assembly_sha256"]==ui["linked_image_sha256"],"boot_ui_scalar_wrong_layout")
            if key not in fields:
                for field_token,f in layout["fields"].items():
                    parts=f["symbol"].split("::",1)
                    source_type=f["owner_token"]
                    need(len(parts)==2 and parts[1] and layout["ref_types"].get(source_type)==parts[0]
                         and source_type in layout["object_sizes"],"boot_ui_scalar_field_owner")
                    name=parts[1]
                    kind=KINDS.get(f["signature_hex"])
                    if (field_token in layout.get("verified_i32_enum_fields",()) and
                        f["signature_hex"].startswith("0611")):
                        kind=KINDS["0608"]
                    if field_token in layout.get("verified_rgba_fields",()):
                        need(f["signature_hex"].startswith("0611") and kind is None and
                             0<=f["offset"]<=layout["object_sizes"][source_type]-16,
                             "boot_ui_scalar_rgba_layout")
                        kind=4  # Decomposed to four ordinary float writes below.
                    offset=f["offset"]
                    # Shadowed names are ambiguous even if only one declaration
                    # has a supported representation.
                    candidates[name]=None if name in candidates or kind is None else (
                        tag,size,offset,kind)
                fields[key]=candidates
            candidates=fields[key]
        def append(candidate,bits):
            if candidate not in seen:
                seen[candidate]=len(slots)
                slots.append(candidate)
            writes.append((abi["owner_count"]+index,seen[candidate],bits))
            need(len(writes)<=1024 and len(slots)<=1024,"boot_ui_scalar_capacity")

        rgba=source.get("rgba",{})
        need(isinstance(rgba,dict) and not (words.keys() & rgba.keys()),"boot_ui_scalar_rgba_source")
        for name,word in sorted(words.items()):
            need(type(name) is str and name and isinstance(word,(list,tuple)) and len(word)==2,
                 "boot_ui_scalar_word_shape")
            kind,bits=word
            need(type(kind) is int and kind in (1,2,3) and type(bits) is int and 0<=bits<=0xffffffff
                 and (kind!=1 or bits<=1) and (kind!=3 or (bits&0x7f800000)!=0x7f800000),
                 "boot_ui_scalar_word_value")
            candidate=candidates.get(name)
            if candidate is None or kind!=candidate[3]:
                unbound+=1
                continue
            _,size,offset,_=candidate
            width=1 if kind==1 else 4
            need(type(offset) is int and 0<=offset<=size-width and (width==1 or not offset&3),
                 "boot_ui_scalar_offset")
            append(candidate,bits)
        for name,bits in sorted(rgba.items()):
            need(type(name) is str and name and isinstance(bits,(tuple,list)) and len(bits)==4 and
                 all(type(x) is int and 0<=x<=0xffffffff and (x&0x7f800000)!=0x7f800000 for x in bits),
                 "boot_ui_scalar_rgba_word")
            candidate=candidates.get(name)
            if candidate is None or candidate[3]!=4:
                unbound+=4
                continue
            tag,size,offset,_=candidate
            need(type(offset) is int and 0<=offset<=size-16 and not offset&3,"boot_ui_scalar_rgba_offset")
            for i,x in enumerate(bits):
                append((tag,size,offset+4*i,3),x)
    return VerifiedScalarRows(tuple(slots),tuple(writes),captured,unbound)


def emit(rows):
    """C declarations for optional state in CupBootPrefabStructurePlan."""
    need(bool(rows.writes) and bool(rows.slots),"boot_ui_scalar_empty")
    def table(rows):
        return ",\n".join("{"+",".join(f"0x{x:08x}u" for x in row)+"}" for row in rows)
    return f'''
#include "cuphead_boot_prefab_abi.h"
const CupPrefabScalarSlot cup_boot_prefab_ui_scalar_slots[]={{
{table(rows.slots)}
}};
const CupPrefabScalarWrite cup_boot_prefab_ui_scalar_writes[]={{
{table(rows.writes)}
}};
const uint32_t cup_boot_prefab_ui_scalar_slot_count={len(rows.slots)}u;
const uint32_t cup_boot_prefab_ui_scalar_write_count={len(rows.writes)}u;
'''


def capture_links(component,edges):
    """Capture only direct, script-derived PPtrs; nested events are separate."""
    from .cuphead_script_schema import HEADER
    if (component.get("status")!="script_generated" or
        component["script"][0] not in (UNITY_UI,UNITY_UI+".dll")):
        return []
    selected=[]
    for edge in edges:
        field=edge.get("field","")
        if field.startswith("/") and field.count("/")==1 and field[1:] and field[1:] not in HEADER:
            selected.append(edge)
    need(len(selected)<=256 and len({e["field"] for e in selected})==len(selected),
         "boot_ui_ref_source_pointers")
    return selected


def bind_links(prefab,abi):
    """Exact same-clone class PPtrs. No base-class assertion or lazy loads."""
    from .cuphead_arm11_aot import class_token_at
    from .cuphead_prefab_binding import ENGINE_TAGS
    from .cuphead_startup_prefab_source import resolve
    ui=abi["linked_ui"]
    layouts=ui["layouts"]
    lookup=dict(ui["component_slots"])
    type_map={f"0x{r['typedef_token']:08x}":r for r in ui.get("runtime_storage_tags",())}
    components=[(i,c) for i,o in enumerate(prefab["owners"]) for c in o["components"]]
    owners=prefab["owners"]
    n=len(owners)
    need(len(components)==len(abi["components"]) and abi["owner_count"]==n,"boot_ui_ref_scope_count")
    members={}
    for i,o in enumerate(owners):
        scope=tuple(o["scope"])
        need(scope not in members,"boot_ui_ref_duplicate_scope")
        members[scope]=(i,"GameObject",ENGINE_TAGS["GameObject"])
    for i,(_,c) in enumerate(components):
        scope=tuple(c["scope"])
        need(scope not in members,"boot_ui_ref_duplicate_scope")
        wrapper=abi["components"][i]
        members[scope]=(n+i,c["kind"],None if wrapper is None else wrapper[1])
    slots,writes,ids=[],[],{}
    unbound=0
    for index,(owner,c) in enumerate(components):
        edges=c.get("strict_ui_pointers")
        if not edges:
            continue
        need(c["kind"]=="MonoBehaviour" and capture_links(c,edges)==edges,"boot_ui_ref_authored_source")
        if index not in lookup:
            unbound+=len(edges)
            continue
        layout=layouts[lookup[index]]
        proof=layout["authoritative_component"]
        own=type_map[f"0x{proof['typedef_token']:08x}"]
        size=proof["instance_payload_bytes"]
        need(own["image_sha256"]==proof["assembly_sha256"]==ui["linked_image_sha256"] and
             tuple(c["script"][1:])==(proof["namespace"],proof["class"]) and
             abi["components"][index]==(owner,own["native_tag"],size),"boot_ui_ref_source_abi")
        fields={}
        for token,row in layout["fields"].items():
            name=row["symbol"].split("::",1)[1]
            fields[name]=None if name in fields else (token,row)
        for edge in edges:
            hit=fields.get(edge["field"][1:])
            if hit is None:
                unbound+=1
                continue
            token,row=hit
            shape=layout["reference_slot_shapes"].get(token,{})
            raw=shape.get("raw_type_token")
            sig=bytes.fromhex(row["signature_hex"])
            if shape.get("shape")!="class" or shape.get("width")!=4 or sig[:2]!=b"\x06\x12":
                unbound+=1
                continue
            target_token,end=class_token_at(sig,2,allow_external=True)
            need(target_token==raw and end==len(sig),"boot_ui_ref_signature")
            if raw.startswith("0x02") and raw in type_map:
                target=type_map[raw]
                need(target["image_sha256"]==own["image_sha256"],"boot_ui_ref_target_image")
                target_tag,target_kinds=target["native_tag"],{"MonoBehaviour"}
            elif raw.startswith("0x01"):
                # Only raw-authenticated external TypeRefs in the exact Unity
                # engine domain can be bound to known native wrapper tags.
                name=layout["external_types"].get(raw,"")
                kind=name.removeprefix("UnityEngine.")
                if not name.startswith("UnityEngine.") or kind not in ENGINE_TAGS:
                    unbound+=1
                    continue
                target_tag,target_kinds=ENGINE_TAGS[kind],{kind}
            else:
                unbound+=1
                continue
            if edge["status"]=="null" and edge["file_id"]==edge["path_id"]==0:
                target_index=0xffffffff
            elif edge["status"] in ("resolved_local","resolved_external"):
                scope,kind=resolve(tuple(c["scope"]),edge)
                member=members.get(scope)
                if not member or kind not in target_kinds or member[1:]!=(kind,target_tag):
                    unbound+=1
                    continue
                target_index=member[0]
            else:
                unbound+=1
                continue
            offset=row["offset"]
            need(type(offset) is int and 0<=offset<=size-4 and offset%4==0,"boot_ui_ref_offset")
            descriptor=(own["native_tag"],size,offset,target_tag)
            if descriptor not in ids:
                ids[descriptor]=len(slots)
                slots.append(descriptor)
            writes.append((n+index,ids[descriptor],target_index))
            need(len(slots)<=1024 and len(writes)<=1024,"boot_ui_ref_capacity")
    return tuple(slots),tuple(writes),unbound


def emit_links(bound):
    slots,writes,_=bound
    need(bool(slots) and bool(writes),"boot_ui_ref_empty")
    def table(rows):
        return ",\n".join("{"+",".join(f"0x{x:08x}u" for x in row)+"}" for row in rows)
    return f'''
#include "cuphead_boot_prefab_abi.h"
const CupPrefabReferenceSlot cup_boot_prefab_ui_ref_slots[]={{
{table(slots)}
}};
const CupPrefabReferenceFixup cup_boot_prefab_ui_ref_writes[]={{
{table(writes)}
}};
const uint32_t cup_boot_prefab_ui_ref_slot_count={len(slots)}u;
const uint32_t cup_boot_prefab_ui_ref_write_count={len(writes)}u;
'''
