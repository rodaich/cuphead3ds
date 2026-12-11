"""Bind strict authored UI scalars to verified fields in the startup clone."""
from .cuphead_prefab_scalar_source import KINDS,VerifiedScalarRows
from .cuphead_stage_managed_storage import UNITY_UI
from .cuphead_startup_prefab_source import need


def capture(owners,scalars):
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
        result.append({"slot":slot,"scope":c["scope"],"script":script,"words":words})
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
                    offset=f["offset"]
                    # Shadowed names are ambiguous even if only one declaration
                    # has a supported representation.
                    candidates[name]=None if name in candidates or kind is None else (
                        tag,size,offset,kind)
                fields[key]=candidates
            candidates=fields[key]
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
            if candidate not in seen:
                seen[candidate]=len(slots)
                slots.append(candidate)
            writes.append((abi["owner_count"]+index,seen[candidate],bits))
            need(len(writes)<=1024 and len(slots)<=1024,"boot_ui_scalar_capacity")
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
