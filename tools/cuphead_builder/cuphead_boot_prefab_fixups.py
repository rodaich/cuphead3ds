"""Compile the three exact original Cuphead.Init managed clone fixups."""
from .cuphead_arm11_aot import class_token_at
from .cuphead_startup_prefab_source import ACTIVATION_FIELDS,OWNER,need


def bind_activation_fixups(prefab,layout):
    owners=prefab["owners"]
    need(1<=len(owners)<=1024 and layout["assembly_sha256"]==prefab["original_assembly_sha256"],
         "boot_prefab_fixup_image_unverified")
    flat=[c for owner in owners for c in owner["components"]]
    need(1<=len(flat)<=4096,"boot_prefab_fixup_count")
    target_component=tuple(prefab["resource_component"])
    source=[i for i,c in enumerate(owners[0]["components"]) if tuple(c["scope"])==target_component]
    need(len(source)==1,"boot_prefab_fixup_root_component")
    src=len(owners)+source[0]
    links=prefab.get("activation_links")
    need(type(links) is list and len(links)==len(ACTIVATION_FIELDS) and
         {r["field"] for r in links}=={f[1] for f in ACTIVATION_FIELDS},
         "boot_prefab_fixup_unverified_source_links")
    by_name={r["field"]:r for r in links}
    owner_token=f"0x{OWNER:08x}"
    size=layout["object_sizes"][owner_token]
    need(type(size) is int and 4<=size<=65532 and size%4==0,"boot_prefab_fixup_invalid_payload")
    slots,fixups,components=[],[],[]
    for rid,name,tag,_ in ACTIVATION_FIELDS:
        link=by_name[name]
        row=layout["fields"][f"0x{0x04000000|rid:08x}"]
        sig=bytes.fromhex(row["signature_hex"])
        need(sig[:2]==b"\x06\x12","boot_prefab_fixup_not_reference")
        token,end=class_token_at(sig,2)
        offset=row["offset"]
        need(token==f"0x{tag:08x}" and end==len(sig) and
             (row.get("owner_token"),row.get("symbol"),row.get("object_size"))==
             (owner_token,"Cuphead::"+name,size) and
             type(offset) is int and 0<=offset<=size-4 and not offset%4 and
             all(s[2]!=offset for s in slots),"boot_prefab_fixup_invalid_field_slot")
        oi,ci=link["owner"],link["component"]
        need(type(oi) is int and 0<=oi<len(owners) and type(ci) is int and
             0<=ci<len(owners[oi]["components"]) and link["type_tag"]==tag and
             owners[oi]["components"][ci]["kind"]=="MonoBehaviour",
             "boot_prefab_fixup_invalid_target")
        target=sum(len(o["components"]) for o in owners[:oi])+ci
        need(target not in components and len(owners)+target!=src,"boot_prefab_fixup_shared_target")
        components.append(target)
        fixups.append((src,len(slots),len(owners)+target))
        slots.append((OWNER,size,offset,tag))
    return len(owners),len(flat),src-len(owners),slots,fixups


def emit_fixups(bound):
    owners,components,source,slots,fixups=bound
    def table(rows):
        return "{"+",".join("{"+",".join(f"0x{x:08x}u" for x in row)+"}" for row in rows)+"}"
    return f'''
#include "cuphead_boot_prefab_fixups.h"
static const CupPrefabReferenceSlot activation_slots[]={table(slots)};
static const CupPrefabReferenceFixup activation_writes[]={table(fixups)};
const CupBootPrefabActivation cup_boot_prefab_activation={{
    {owners}u,{components}u,{source}u,{len(slots)}u,activation_slots,activation_writes
}};
'''
