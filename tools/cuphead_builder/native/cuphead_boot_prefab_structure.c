#include "cuphead_boot_prefab_structure.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"

#define CUP_BOOT_PREFAB_OWNER_LIMIT 128u
#define CUP_BOOT_PREFAB_COMPONENT_LIMIT 1024u
#define CUP_BOOT_PREFAB_EXTRA_LIMIT 1024u
#define CUP_BOOT_PREFAB_CUPHEAD UINT32_C(0x020003ed)

static int activation_valid(const CupBootPrefabStructurePlan *p)
{
    const CupBootPrefabActivation *a=p->activation;
    if (!a || a->owner_count!=p->spatial_count || a->component_count!=p->component_count ||
        a->receiver_component_index>=p->component_count || a->activation_count!=3 ||
        !a->slots || !a->writes)
        return 0;
    const CupPrefabComponentSpec *src=&p->components[a->receiver_component_index];
    if (src->owner_index || src->exact_native_tag!=CUP_BOOT_PREFAB_CUPHEAD) return 0;
    for (uint32_t i=0;i<3u;++i) {
        const CupPrefabReferenceFixup *w=&a->writes[i];
        const CupPrefabReferenceSlot *s=&a->slots[i];
        if (w->slot_index!=i || w->source_index!=p->spatial_count+a->receiver_component_index ||
            w->target_index<p->spatial_count || w->target_index>=p->spatial_count+p->component_count ||
            s->source_tag!=src->exact_native_tag || s->source_payload_bytes!=src->payload_bytes ||
            s->target_tag!=p->components[w->target_index-p->spatial_count].exact_native_tag)
            return 0;
    }
    return 1;
}

int cup_u_boot_prefab_materialize_structure(uint32_t generation,const CupBootPrefabStructurePlan *p,
    unsigned char **out_owners,unsigned char **out_components)
{
    if (!generation || generation!=cup_rt_generation() || !p || !p->spatial || !p->name_units ||
        !p->components || !out_owners || !out_components ||
        !p->spatial_count || p->spatial_count>CUP_BOOT_PREFAB_OWNER_LIMIT ||
        p->component_count<p->spatial_count || p->component_count>CUP_BOOT_PREFAB_COMPONENT_LIMIT ||
        p->extra_slot_count>CUP_BOOT_PREFAB_EXTRA_LIMIT || p->extra_fixup_count>CUP_BOOT_PREFAB_EXTRA_LIMIT ||
        (p->extra_slot_count && !p->extra_slots) || (p->extra_fixup_count && !p->extra_fixups) ||
        !activation_valid(p))
        return 0;
    CupPrefabOwnerSpec spatial[p->spatial_count];
    const unsigned char *names[p->spatial_count];
    const CupRectAuthoredWords *rects[p->spatial_count];
    const CupBootCanvasCatalog empty={0,0,0,0};
    const CupBootCanvasCatalog *catalog=p->ui_catalog ? p->ui_catalog : &empty;
    uint32_t start=0;
    for (uint32_t i=0;i<p->spatial_count;++i) {
        const CupBootPrefabSpatial *r=&p->spatial[i];
        uint32_t end=start;
        while (end<p->component_count && p->components[end].owner_index==i) ++end;
        if ((i==0 ? r->parent!=UINT32_MAX : r->parent>=i) || r->active>1u ||
            r->layer>31u || r->tag>65535u || r->is_rect>1u ||
            r->transform_slot>=end-start ||
            p->components[start+r->transform_slot].exact_native_tag!=CUP_NATIVE_TRANSFORM ||
            r->name_offset>p->name_count || r->name_length>p->name_count-r->name_offset ||
            r->name_length>2048)
            return 0;
        spatial[i]=(CupPrefabOwnerSpec){p->owner_payload_bytes,r->parent,r->active,
            r->is_rect ? CUP_U_TRANSFORM_RECT : CUP_U_TRANSFORM_PLAIN,r->layer,r->local_pose};
        rects[i]=r->is_rect ? &r->rect : 0;
        start=end;
    }
    if (start!=p->component_count) return 0;
    CupPrefabReferenceSlot slots[3u+p->extra_slot_count];
    CupPrefabReferenceFixup fixups[3u+p->extra_fixup_count];
    for (uint32_t i=0;i<3u;++i) {
        slots[i]=p->activation->slots[i];
        fixups[i]=p->activation->writes[i];
    }
    for (uint32_t i=0;i<p->extra_slot_count;++i) slots[i+3u]=p->extra_slots[i];
    for (uint32_t i=0;i<p->extra_fixup_count;++i) {
        fixups[i+3u]=p->extra_fixups[i];
        if (fixups[i+3u].slot_index>=p->extra_slot_count) return 0;
        fixups[i+3u].slot_index+=3u;
    }
    for (uint32_t i=0;i<p->spatial_count;++i) {
        const CupBootPrefabSpatial *r=&p->spatial[i];
        names[i]=cup_rt_intern_string(p->name_units+r->name_offset,r->name_length);
        if (!names[i]) return 0;
    }
    return cup_u_materialize_original_boot_structure(generation,spatial,p->spatial_count,
        p->components,p->component_count,1u,slots,3u+p->extra_slot_count,fixups,3u+p->extra_fixup_count,
        p->scalar_slots,p->scalar_slot_count,p->scalar_writes,p->scalar_write_count,
        names,p->canvas,p->canvas_count,rects,catalog,out_owners,out_components);
}
