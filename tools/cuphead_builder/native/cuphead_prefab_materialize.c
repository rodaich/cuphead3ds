#include "cuphead_prefab_materialize.h"
#include "cuphead_arena_fresh_internal.h"
#include "cuphead_prefab_reference_internal.h"
#include "cuphead_unity_create.h"

typedef struct {
    const CupPrefabOwnerSpec *owners;
    const CupPrefabComponentSpec *components;
    CupPrefabOwnerBoot *owner_rows;
    CupPrefabComponentBoot *component_rows;
    uint32_t owner_count, component_count, root_count;
    uint32_t generation, slot_count, fixup_count;
    const CupPrefabReferenceSlot *slots;
    const CupPrefabReferenceFixup *fixups;
    const CupPrefabScalarSlot *scalars;
    const CupPrefabScalarWrite *writes;
    uint32_t scalar_count, write_count;
    const unsigned char *const *owner_names;
    const CupBootCanvasViewRow *canvas;
    uint32_t canvas_count;
    const CupRectAuthoredWords *const *rects;
    const CupBootCanvasCatalog *catalog;
} PrefabPublication;

static int bind_fresh_slots(PrefabPublication *p, unsigned char *const *fresh, uint32_t count)
{
    CupPrefabReferenceMember members[count];
    for (uint32_t i = 0; i < p->owner_count; ++i) {
        members[i] = (CupPrefabReferenceMember){0};
        members[i].object = fresh[i];
        members[i].tag = CUP_NATIVE_GAMEOBJECT;
        members[i].payload_bytes = p->owners[i].payload_bytes;
    }
    for (uint32_t i = 0; i < p->component_count; ++i) {
        CupPrefabReferenceMember *m = &members[i + p->owner_count];
        *m = (CupPrefabReferenceMember){0};
        m->object = fresh[i + p->owner_count];
        m->tag = p->components[i].exact_native_tag;
        m->payload_bytes = p->components[i].payload_bytes;
    }
    return cup_u_apply_verified_prefab_slots(p->generation,members,count,
                                             p->slots,p->slot_count,p->fixups,p->fixup_count);
}

static uint32_t scalar_width(uint32_t kind)
{
    return kind == CUP_PREFAB_BOOL ? 1u :
        (kind == CUP_PREFAB_I32 || kind == CUP_PREFAB_F32 ? 4u : 0u);
}

static int overlaps(uint32_t a, uint32_t aw, uint32_t b, uint32_t bw)
{
    return a <= b ? b-a < aw : a-b < bw;
}

static int restore_scalars(const PrefabPublication *p, unsigned char *const *fresh, uint32_t count)
{
    enum { FIELD_LIMIT = 1024 };
    if (p->scalar_count > FIELD_LIMIT || p->write_count > FIELD_LIMIT ||
        p->slot_count > FIELD_LIMIT || (p->write_count > 0 && (!p->scalars || !p->writes)) ||
        (p->scalar_count > 0 && !p->scalars) || (p->slot_count > 0 && !p->slots))
        return 0;
    for (uint32_t i=0;i<p->write_count;++i) {
        const CupPrefabScalarWrite *w=&p->writes[i];
        if (w->source_index < p->owner_count || w->source_index >= count ||
            w->slot_index >= p->scalar_count)
            return 0;
        const CupPrefabScalarSlot *s=&p->scalars[w->slot_index];
        const CupPrefabComponentSpec *c=&p->components[w->source_index-p->owner_count];
        uint32_t width=scalar_width(s->kind);
        if (s->source_tag <= 0x02000000u || s->source_tag >= 0x02b00000u ||
            s->source_tag!=c->exact_native_tag || s->source_payload_bytes!=c->payload_bytes ||
            !width || s->offset > c->payload_bytes || width > c->payload_bytes-s->offset ||
            (width==4u && (s->offset&3u)) || (width==1u && w->bits>1u))
            return 0;
        for (uint32_t j=0;j<p->slot_count;++j)
            if (p->slots[j].source_tag==c->exact_native_tag &&
                overlaps(s->offset,width,p->slots[j].offset,4u))
                return 0;
        for (uint32_t j=0;j<i;++j)
            if (p->writes[j].source_index==w->source_index) {
                const CupPrefabScalarSlot *prior=&p->scalars[p->writes[j].slot_index];
                if (overlaps(s->offset,width,prior->offset,scalar_width(prior->kind)))
                    return 0;
            }
        for (uint32_t b=0;b<width;++b)
            fresh[w->source_index][s->offset+b]=(unsigned char)(w->bits>>(8*b));
    }
    return 1;
}

static void canvas_word(unsigned char *dst,uint32_t bits)
{
    for (unsigned b=0;b<4u;++b) dst[b]=(unsigned char)(bits>>(8u*b));
}

static int signed_fits(uint32_t word,uint32_t half)
{
    return word<half || word>=0u-half;
}

static int restore_canvas(const PrefabPublication *p,unsigned char *const *fresh)
{
    uint32_t row_index=0u;
    if (p->canvas_count>p->component_count ||
        (p->canvas_count && !p->canvas) || (p->slot_count && !p->slots) || p->slot_count>1024u)
        return 0;
    for (uint32_t j=0;j<p->slot_count;++j)
        if (p->slots[j].source_tag==CUP_NATIVE_CANVAS) return 0;
    for (uint32_t i=0;i<p->component_count;++i) {
        if (p->components[i].exact_native_tag!=CUP_NATIVE_CANVAS) continue;
        if (row_index>=p->canvas_count || p->components[i].payload_bytes!=CUP_CANVAS_PAYLOAD_BYTES)
            return 0;
        const CupBootCanvasViewRow *row=&p->canvas[row_index++];
        if (row->component_index!=i || row->enabled>1u || row->pixel_perfect>1u ||
            row->receives_events>1u || row->override_sorting>1u || row->override_pixel_perfect>1u ||
            !signed_fits(row->sorting_order,32768u) || !signed_fits(row->target_display,128u) ||
            (row->plane_distance_bits&0x7fffffffu)>=0x7f800000u ||
            (row->sorting_bucket_normalized_size_bits&0x7fffffffu)>=0x7f800000u)
            return 0;
        uint32_t camera=0;
        if (row->camera_index!=UINT32_MAX) {
            const uint32_t target=row->camera_index;
            if (target>=p->component_count || p->components[target].exact_native_tag!=CUP_NATIVE_CAMERA ||
                p->components[target].payload_bytes!=CUP_CAMERA_PAYLOAD_BYTES)
                return 0;
            uintptr_t ptr=(uintptr_t)fresh[p->owner_count+target];
            camera=(uint32_t)ptr;
            if ((uintptr_t)camera!=ptr || !camera) return 0;
        }
        const uint32_t words[]={row->enabled,row->pixel_perfect,row->receives_events,
            row->override_sorting,row->override_pixel_perfect,row->render_mode,
            row->additional_shader_channels,row->sorting_layer_id,row->sorting_order,
            row->target_display,row->plane_distance_bits,row->sorting_bucket_normalized_size_bits};
        _Static_assert(sizeof(words)==CUP_CANVAS_WORD_COUNT*4u,"Canvas word count");
        unsigned char *dst=fresh[p->owner_count+i];
        canvas_word(dst,CUP_CANVAS_AUTHORED_MARKER);
        canvas_word(dst+4u,camera);
        for (unsigned j=0;j<CUP_CANVAS_WORD_COUNT;++j) canvas_word(dst+8u+4u*j,words[j]);
    }
    return row_index==p->canvas_count;
}

static int restore_boot_ui_catalog(const PrefabPublication *p,unsigned char *const *fresh)
{
    const CupBootCanvasCatalog *catalog=p->catalog;
    if (!catalog) return 1; /* Generic scene materializer has no boot UI contract. */
    if (catalog->group_count>p->component_count || catalog->renderer_count>p->component_count ||
        (catalog->group_count && !catalog->groups) || (catalog->renderer_count && !catalog->renderer_slots) ||
        (p->slot_count && !p->slots) || p->slot_count>1024u) return 0;
    uint32_t group=0,renderer=0;
    for (uint32_t i=0;i<p->slot_count;++i)
        if (p->slots[i].source_tag==CUP_NATIVE_CANVAS_GROUP || p->slots[i].source_tag==CUP_NATIVE_CANVAS_RENDERER)
            return 0;
    for (uint32_t i=0;i<p->component_count;++i) {
        const CupPrefabComponentSpec *c=&p->components[i];
        if (c->exact_native_tag==CUP_NATIVE_CANVAS_GROUP) {
            uint32_t words[2];
            if (group>=catalog->group_count || catalog->groups[group].component_index!=i ||
                c->payload_bytes!=CUP_CANVAS_GROUP_PAYLOAD_BYTES ||
                !cup_u_encode_canvas_group(&catalog->groups[group].state,words)) return 0;
            unsigned char *value=fresh[p->owner_count+i];
            canvas_word(value,words[0]);
            canvas_word(value+4u,words[1]);
            ++group;
        } else if (c->exact_native_tag==CUP_NATIVE_CANVAS_RENDERER) {
            if (renderer>=catalog->renderer_count || catalog->renderer_slots[renderer]!=i ||
                c->payload_bytes!=CUP_CANVAS_RENDERER_PAYLOAD_BYTES) return 0;
            ++renderer; /* Unity 2017 owner relationship is committed by the registry. */
        }
    }
    return group==catalog->group_count && renderer==catalog->renderer_count;
}

static int publish_structure(unsigned char *const *fresh, uint32_t count, void *context)
{
    PrefabPublication *p = context;
    if (count != p->owner_count + p->component_count)
        return 0;
    for (uint32_t i = 0; i < p->owner_count; ++i) {
        const CupPrefabOwnerSpec *src = &p->owners[i];
        CupPrefabOwnerBoot *dst = &p->owner_rows[i];
        dst->owner = fresh[i];
        dst->transform = 0;
        dst->parent_owner_index = src->parent_owner_index;
        dst->active_self = src->active_self;
        dst->transform_kind = src->transform_kind;
        dst->layer = src->layer;
        dst->authored_local_pose = &src->local_pose;
    }
    for (uint32_t i = 0; i < p->component_count; ++i) {
        const CupPrefabComponentSpec *src = &p->components[i];
        CupPrefabComponentBoot *dst = &p->component_rows[i];
        dst->owner_index = src->owner_index;
        dst->component = fresh[i + p->owner_count];
        if (src->exact_native_tag == CUP_NATIVE_TRANSFORM)
            p->owner_rows[src->owner_index].transform = dst->component;
    }
    /* No object has reached the registry. Every slot can affect only a fresh
       payload; a later structural refusal rewinds and clears the private batch. */
    if ((p->slot_count || p->fixup_count) && !bind_fresh_slots(p,fresh,count))
        return 0;
    if ((p->scalar_count || p->write_count) && !restore_scalars(p,fresh,count))
        return 0;
    if (!restore_canvas(p,fresh) || !restore_boot_ui_catalog(p,fresh)) return 0;
    return cup_u_register_scene_forest_with_rects(p->owner_rows,p->owner_count,
        p->component_rows,p->component_count,p->root_count,p->owner_names,p->rects);
}

int cup_u_materialize_original_boot_structure(uint32_t expected_generation,
    const CupPrefabOwnerSpec *owners, uint32_t owner_count,
    const CupPrefabComponentSpec *components, uint32_t component_count, uint32_t expected_roots,
    const CupPrefabReferenceSlot *slots, uint32_t slot_count,
    const CupPrefabReferenceFixup *fixups, uint32_t fixup_count,
    const CupPrefabScalarSlot *scalars, uint32_t scalar_count,
    const CupPrefabScalarWrite *writes, uint32_t write_count,
    const unsigned char *const *owner_names,const CupBootCanvasViewRow *canvas,uint32_t canvas_count,
    const CupRectAuthoredWords *const *rects,const CupBootCanvasCatalog *catalog,
    unsigned char **owner_handles,unsigned char **component_handles)
{
    if (!owners || !components || !owner_handles || !component_handles ||
        !expected_roots || expected_roots > owner_count || owner_count > CUP_ARENA_FRESH_LIMIT/2 ||
        component_count < owner_count || component_count > CUP_ARENA_FRESH_LIMIT-owner_count)
        return 0;
    const uint32_t total = owner_count + component_count;
    CupPrefabOwnerBoot owner_rows[owner_count];
    CupPrefabComponentBoot component_rows[component_count];
    CupArenaFreshSpec specs[total];
    uint32_t seen[CUP_ARENA_FRESH_LIMIT/64] = {0};
    for (uint32_t i = 0; i < owner_count; ++i)
        specs[i] = (CupArenaFreshSpec){ CUP_NATIVE_GAMEOBJECT, owners[i].payload_bytes };
    for (uint32_t i = 0; i < component_count; ++i) {
        const CupPrefabComponentSpec *src = &components[i];
        const uint32_t owner = src->owner_index;
        if (owner >= owner_count || (i && components[i-1].owner_index > owner) ||
            src->exact_native_tag == CUP_NATIVE_GAMEOBJECT)
            return 0;
        if (src->exact_native_tag == CUP_NATIVE_TRANSFORM) {
            uint32_t mask = UINT32_C(1) << (owner % 32);
            if (seen[owner / 32] & mask)
                return 0;
            seen[owner / 32] |= mask;
        }
        specs[i + owner_count] = (CupArenaFreshSpec){ src->exact_native_tag, src->payload_bytes };
    }
    for (uint32_t i = 0; i < owner_count; ++i)
        if (!(seen[i/32] & (UINT32_C(1) << (i % 32))))
            return 0;
    PrefabPublication p = {owners, components, owner_rows, component_rows, owner_count, component_count, expected_roots,
                           expected_generation,slot_count,fixup_count,slots,fixups,
                           scalars,writes,scalar_count,write_count,owner_names,canvas,canvas_count,rects,catalog};
    if (!cup_rt_publish_fresh_batch(expected_generation, specs, total, publish_structure, &p))
        return 0;
    for (uint32_t i = 0; i < owner_count; ++i)
        owner_handles[i] = owner_rows[i].owner;
    for (uint32_t i = 0; i < component_count; ++i)
        component_handles[i] = component_rows[i].component;
    return 1;
}

int cup_u_materialize_scene_forest_with_canvas(uint32_t expected_generation,
    const CupPrefabOwnerSpec *owners,uint32_t owner_count,
    const CupPrefabComponentSpec *components,uint32_t component_count,uint32_t expected_roots,
    const CupPrefabReferenceSlot *slots,uint32_t slot_count,
    const CupPrefabReferenceFixup *fixups,uint32_t fixup_count,
    const CupPrefabScalarSlot *scalars,uint32_t scalar_count,
    const CupPrefabScalarWrite *writes,uint32_t write_count,
    const unsigned char *const *owner_names,const CupBootCanvasViewRow *canvas,uint32_t canvas_count,
    unsigned char **owner_handles,unsigned char **component_handles)
{
    return cup_u_materialize_original_boot_structure(expected_generation,owners,owner_count,
        components,component_count,expected_roots,slots,slot_count,fixups,fixup_count,
        scalars,scalar_count,writes,write_count,owner_names,canvas,canvas_count,0,0,owner_handles,component_handles);
}

int cup_u_materialize_scene_forest_with_names(uint32_t expected_generation,
    const CupPrefabOwnerSpec *owners,uint32_t owner_count,
    const CupPrefabComponentSpec *components,uint32_t component_count,uint32_t expected_roots,
    const CupPrefabReferenceSlot *slots,uint32_t slot_count,
    const CupPrefabReferenceFixup *fixups,uint32_t fixup_count,
    const CupPrefabScalarSlot *scalars,uint32_t scalar_count,
    const CupPrefabScalarWrite *writes,uint32_t write_count,
    const unsigned char *const *owner_names,
    unsigned char **owner_handles,unsigned char **component_handles)
{
    return cup_u_materialize_scene_forest_with_canvas(expected_generation,owners,owner_count,
        components,component_count,expected_roots,slots,slot_count,fixups,fixup_count,
        scalars,scalar_count,writes,write_count,owner_names,0,0,owner_handles,component_handles);
}

int cup_u_materialize_scene_forest(uint32_t expected_generation,
    const CupPrefabOwnerSpec *owners,uint32_t owner_count,
    const CupPrefabComponentSpec *components,uint32_t component_count,uint32_t expected_roots,
    const CupPrefabReferenceSlot *slots,uint32_t slot_count,
    const CupPrefabReferenceFixup *fixups,uint32_t fixup_count,
    const CupPrefabScalarSlot *scalars,uint32_t scalar_count,
    const CupPrefabScalarWrite *writes,uint32_t write_count,
    unsigned char **owner_handles,unsigned char **component_handles)
{
    return cup_u_materialize_scene_forest_with_names(expected_generation,owners,owner_count,
        components,component_count,expected_roots,slots,slot_count,fixups,fixup_count,
        scalars,scalar_count,writes,write_count,0,owner_handles,component_handles);
}

int cup_u_materialize_prefab_with_authored_state(uint32_t expected_generation,
    const CupPrefabOwnerSpec *owners, uint32_t owner_count,
    const CupPrefabComponentSpec *components, uint32_t component_count,
    const CupPrefabReferenceSlot *slots, uint32_t slot_count,
    const CupPrefabReferenceFixup *fixups, uint32_t fixup_count,
    const CupPrefabScalarSlot *scalars, uint32_t scalar_count,
    const CupPrefabScalarWrite *writes, uint32_t write_count,
    unsigned char **owner_handles, unsigned char **component_handles)
{
    return cup_u_materialize_scene_forest(expected_generation,owners,owner_count,components,component_count,1,
        slots,slot_count,fixups,fixup_count,scalars,scalar_count,writes,write_count,owner_handles,component_handles);
}

int cup_u_materialize_prefab_with_fixups(uint32_t expected_generation,
    const CupPrefabOwnerSpec *owners, uint32_t owner_count,
    const CupPrefabComponentSpec *components, uint32_t component_count,
    const CupPrefabReferenceSlot *slots, uint32_t slot_count,
    const CupPrefabReferenceFixup *fixups, uint32_t fixup_count,
    unsigned char **owner_handles, unsigned char **component_handles)
{
    return cup_u_materialize_prefab_with_authored_state(expected_generation,owners,owner_count,
        components,component_count,slots,slot_count,fixups,fixup_count,0,0,0,0,owner_handles,component_handles);
}

int cup_u_materialize_prefab_structure(uint32_t expected_generation,
    const CupPrefabOwnerSpec *owners, uint32_t owner_count,
    const CupPrefabComponentSpec *components, uint32_t component_count,
    unsigned char **owner_handles, unsigned char **component_handles)
{
    return cup_u_materialize_prefab_with_fixups(expected_generation,owners,owner_count,
        components,component_count,0,0,0,0,owner_handles,component_handles);
}
