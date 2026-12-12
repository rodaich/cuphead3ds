#include "cuphead_progress_ref_list.h"
#include "cuphead_object_arena.h"
#include "cuphead_arena_fresh_internal.h"

enum { ITEMS=0, SIZE=4, VERSION=8, ARRAY_HEADER=16, ARRAY_OWNER=12 };
typedef struct {
    uint32_t element_tag, list_tag, array_tag, generation;
    unsigned char *empty;
} ClosedType;

#define CLOSED(element, ordinal) {element, CUP_PROGRESS_LIST_FIRST_TAG + ordinal,                                   CUP_PROGRESS_ARRAY_FIRST_TAG + ordinal, 0, 0}
static ClosedType types[] = {
    CLOSED(0x02000413u, 0), CLOSED(0x02000414u, 1),
    CLOSED(0x02000415u, 2), CLOSED(0x02000419u, 3),
    {0x020003cbu,CUP_BOOT_NOISE_SOURCE_LIST_TAG,CUP_BOOT_NOISE_SOURCE_ARRAY_TAG,0,0},
    {0x020003cau,CUP_BOOT_NOISE_SOUND_GROUP_LIST_TAG,CUP_BOOT_NOISE_SOUND_GROUP_ARRAY_TAG,0,0}
};
#undef CLOSED

static ClosedType *closed_type(enum CupProgressRefKind kind)
{
    return (unsigned)kind < sizeof(types) / sizeof(types[0]) ? types + kind : 0;
}

static uint32_t word(const unsigned char *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

static void put(unsigned char *p, uint32_t v)
{
    for (unsigned i=0; i<4; ++i)
        p[i]=(unsigned char)(v >> (i*8));
}

static unsigned char *ref(const unsigned char *p)
{
    return (unsigned char *)(uintptr_t)word(p);
}

static int payload(const unsigned char *p, uint32_t tag, uint32_t size)
{
    uint32_t got;
    return cup_rt_read_payload_size(p, tag, &got) && got == size;
}

static int type_accepts(const ClosedType *type, unsigned char *obj)
{
    uint32_t size;
    return !obj || ((uintptr_t)obj <= UINT32_MAX &&
                   cup_rt_read_payload_size(obj, type->element_tag, &size));
}

static int capacity_of(const ClosedType *type, const unsigned char *array, uint32_t *capacity)
{
    uint32_t size;
    return cup_rt_read_payload_size(array, type->array_tag, &size) &&
           cup_rt_read_mapped_array_count(array, type->array_tag, 4, 0, capacity);
}

static int valid_empty(const ClosedType *type)
{
    uint32_t capacity;
    return type->generation && type->generation == cup_rt_generation() &&
           capacity_of(type, type->empty, &capacity) && !capacity && !word(type->empty + ARRAY_OWNER);
}

static int state_of(const ClosedType *type, const unsigned char *list,
                    CupProgressRefListState *state)
{
    if (!type || !valid_empty(type) || !payload(list, type->list_tag, CUP_PROGRESS_LIST_BYTES))
        return 0;
    unsigned char *items = ref(list + ITEMS);
    uint32_t capacity;
    if (!capacity_of(type, items, &capacity))
        return 0;
    uint32_t size = word(list + SIZE), version = word(list + VERSION);
    if (size > capacity || version != size ||
        (capacity ? !size || ref(items + ARRAY_OWNER) != list : items != type->empty))
        return 0;
    state->items=items;
    state->size=size;
    state->capacity=capacity;
    state->version=version;
    return 1;
}

typedef struct {
    ClosedType *type;
    unsigned char *list;
    uint32_t generation;
    int new_empty;
} Create;

static int publish_create(unsigned char *const *fresh, uint32_t count, void *context)
{
    Create *c=context;
    if (count != (c->new_empty ? 2u : 1u))
        return 0;
    unsigned char *empty=c->new_empty ? fresh[0] : c->type->empty;
    unsigned char *list=fresh[count-1];
    if ((uintptr_t)list > UINT32_MAX || (uintptr_t)empty > UINT32_MAX)
        return 0;
    if (c->new_empty)
        put(empty + 4, 4); /* mapped T[0]: zero count, stride 4, offset 0 */
    if (!cup_rt_store_ref(list + ITEMS, empty, c->type->array_tag))
        return 0;
    if (c->new_empty) {
        c->type->empty=empty;
        c->type->generation=c->generation;
    }
    c->list=list;
    return 1;
}

unsigned char *cup_progress_ref_list_create(enum CupProgressRefKind kind)
{
    ClosedType *type=closed_type(kind);
    uint32_t generation=cup_rt_generation();
    if (!type || !generation || (generation == type->generation && !valid_empty(type)))
        return 0;
    int new_empty=(generation != type->generation);
    CupArenaFreshSpec specs[2]={{type->array_tag, ARRAY_HEADER}, {type->list_tag, CUP_PROGRESS_LIST_BYTES}};
    Create c={type,0,generation,new_empty};
    return cup_rt_publish_fresh_batch(generation, specs + !new_empty, 1u + (unsigned)new_empty,
                                      publish_create, &c) ? c.list : 0;
}

static uint32_t next_capacity(uint32_t old, uint32_t required)
{
    /* Signed Mono doubles old capacity unchecked, floors at 4, then at
     * required. Keep unsigned arithmetic to avoid C signed overflow. */
    uint32_t doubled=old * 2u;
    uint32_t next=doubled >= 4u && doubled <= INT32_MAX ? doubled : 4u;
    return next >= required ? next : required;
}

typedef struct {
    ClosedType *type;
    unsigned char *list, *value;
    CupProgressRefListState prior;
    uint32_t capacity;
} Grow;

static int publish_growth(unsigned char *const *fresh, uint32_t count, void *context)
{
    Grow *g=context;
    if (count!=1 || (uintptr_t)fresh[0] > UINT32_MAX)
        return 0;
    unsigned char *items=fresh[0];
    put(items,g->capacity);
    put(items+4,4);
    put(items+ARRAY_OWNER,(uint32_t)(uintptr_t)g->list);
    for (uint32_t i=0; i<g->prior.size; ++i) {
        unsigned char *dst=cup_rt_array_reference_slot(items,g->type->array_tag,i);
        unsigned char *src=cup_rt_array_reference_slot(g->prior.items,g->type->array_tag,i);
        if (!src || !type_accepts(g->type,ref(src)) ||
            !cup_rt_store_ref(dst,ref(src),g->type->element_tag))
            return 0;
    }
    unsigned char *slot=cup_rt_array_reference_slot(items,g->type->array_tag,g->prior.size);
    if (!cup_rt_store_ref(slot,g->value,g->type->element_tag) ||
        !cup_rt_store_ref(g->list+ITEMS,items,g->type->array_tag))
        return 0;
    put(g->list+SIZE,g->prior.size+1);
    put(g->list+VERSION,g->prior.version+1);
    return 1;
}

int cup_progress_ref_list_add(enum CupProgressRefKind kind, unsigned char *list, unsigned char *value)
{
    ClosedType *type=closed_type(kind);
    CupProgressRefListState state;
    if (!state_of(type,list,&state) || !type_accepts(type,value) || state.size==INT32_MAX)
        return 0;
    uint32_t required=state.size+1;
    if (required>state.capacity) {
        uint32_t capacity=next_capacity(state.capacity,required);
        if (capacity>(UINT32_MAX-ARRAY_HEADER)/4u)
            return 0;
        CupArenaFreshSpec spec={type->array_tag, ARRAY_HEADER+capacity*4u};
        Grow g={type,list,value,state,capacity};
        return cup_rt_publish_fresh_batch(cup_rt_generation(),&spec,1,publish_growth,&g);
    }
    unsigned char *slot=cup_rt_array_reference_slot(state.items,type->array_tag,state.size);
    if (!slot || word(slot) || !cup_rt_store_ref(slot,value,type->element_tag))
        return 0;
    put(list+SIZE,required);
    put(list+VERSION,state.version+1);
    return 1;
}

int cup_progress_ref_list_get(enum CupProgressRefKind kind, const unsigned char *list,
                             uint32_t index, unsigned char **value)
{
    ClosedType *type=closed_type(kind);
    CupProgressRefListState state;
    if (!value || !state_of(type,list,&state) || index>=state.size)
        return 0;
    unsigned char *slot=cup_rt_array_reference_slot(state.items,type->array_tag,index);
    if (!slot || !type_accepts(type,ref(slot)))
        return 0;
    *value=ref(slot);
    return 1;
}

int cup_progress_ref_list_state(enum CupProgressRefKind kind, const unsigned char *list,
                               CupProgressRefListState *state)
{
    return state && state_of(closed_type(kind),list,state);
}
