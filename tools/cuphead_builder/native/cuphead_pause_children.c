#include "cuphead_pause_children.h"
#include "cuphead_arena_fresh_internal.h"
#include "cuphead_object_arena.h"
#include "cuphead_pause_state.h"

enum { ITEMS=0, SIZE=4, VERSION=8, LIST_BYTES=12, ARRAY_BYTES=16, ARRAY_OWNER=12 };
static uint32_t generation;
static unsigned char *list,*empty;

static uint32_t word(const unsigned char *p)
{
    return p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}

static void put(unsigned char *p,uint32_t v)
{
    for (unsigned i=0;i<4;++i)
        p[i]=(unsigned char)(v>>(i*8));
}

static unsigned char *ref(const unsigned char *p)
{
    return (unsigned char *)(uintptr_t)word(p);
}

int cup_u_pause_children_state(CupPauseChildrenState *out)
{
    uint32_t empty_count, capacity;
    if (!out || !generation || generation!=cup_rt_generation() ||
        !cup_rt_matches_payload(list,CUP_PAUSE_LIST_TAG,LIST_BYTES) ||
        !cup_rt_read_mapped_array_count(empty,CUP_PAUSE_ARRAY_TAG,4,0,&empty_count) ||
        empty_count || word(empty+ARRAY_OWNER))
        return 0;
    unsigned char *items=ref(list+ITEMS);
    uint32_t size=word(list+SIZE),version=word(list+VERSION);
    if (!cup_rt_read_mapped_array_count(items,CUP_PAUSE_ARRAY_TAG,4,0,&capacity)
        || size>capacity || version!=size ||
        (capacity ? !size || ref(items+ARRAY_OWNER)!=list : items!=empty))
        return 0;
    *out=(CupPauseChildrenState){list,items,size,capacity,version};
    return 1;
}

static int publish_boot(unsigned char *const *fresh,uint32_t count,void *context)
{
    const uint32_t g=*(const uint32_t *)context;
    if (count!=2 || (uintptr_t)fresh[0]>UINT32_MAX || (uintptr_t)fresh[1]>UINT32_MAX)
        return 0;
    /* The signed closed Mono initializer creates T[0], then .ctor assigns
     * only _items. Arena allocation supplies _size and _version zero. */
    put(fresh[0]+4,4);
    if (!cup_rt_store_ref(fresh[1]+ITEMS,fresh[0],CUP_PAUSE_ARRAY_TAG))
        return 0;
    // No reentry or caller callbacks follow; this commits both static slots.
    if (!cup_u_pause_state_publish_initialized(g))
        return 0;
    empty=fresh[0];
    list=fresh[1];
    generation=g;
    return 1;
}

int cup_u_pause_children_ensure(void)
{
    uint32_t g=cup_rt_generation();
    CupPauseChildrenState state;
    if (!g)
        return 0;
    if (g==generation)
        return cup_u_pause_children_state(&state);
    const CupArenaFreshSpec specs[]={{CUP_PAUSE_ARRAY_TAG,ARRAY_BYTES},{CUP_PAUSE_LIST_TAG,LIST_BYTES}};
    return cup_rt_publish_fresh_batch(g,specs,2,publish_boot,&g);
}

static int store(unsigned char *slot,unsigned char *value)
{
    return slot && cup_rt_store_ref(slot,value,value ? cup_rt_typeof(value) : 0x020009c8u);
}
static int admitted(unsigned char *value,int (*accept)(uint32_t))
{
    uint32_t tag=value ? cup_rt_typeof(value) : 0;
    return !value || (tag && accept(tag));
}

typedef struct {
    CupPauseChildrenState old;
    unsigned char *value;
    uint32_t capacity;
} Growth;

static int publish_grown(unsigned char *const *fresh,uint32_t count,void *context)
{
    Growth *g=context;
    if (count!=1 || (uintptr_t)fresh[0]>UINT32_MAX)
        return 0;
    unsigned char *items=fresh[0];
    put(items,g->capacity);
    put(items+4,4);
    put(items+ARRAY_OWNER,(uint32_t)(uintptr_t)list);
    for (uint32_t i=0;i<g->old.count;++i) {
        unsigned char *src=cup_rt_array_reference_slot(g->old.items,CUP_PAUSE_ARRAY_TAG,i);
        if (!src || !store(cup_rt_array_reference_slot(items,CUP_PAUSE_ARRAY_TAG,i),ref(src)))
            return 0;
    }
    if (!store(cup_rt_array_reference_slot(items,CUP_PAUSE_ARRAY_TAG,g->old.count),g->value) ||
        !cup_rt_store_ref(list+ITEMS,items,CUP_PAUSE_ARRAY_TAG))
        return 0;
    put(list+SIZE,g->old.count+1);
    put(list+VERSION,g->old.version+1);
    return 1;
}

int cup_u_pause_children_append(unsigned char *value,int (*accept)(uint32_t))
{
    CupPauseChildrenState old;
    if (!accept || !cup_u_pause_children_state(&old) || old.count>=INT32_MAX || !admitted(value,accept) || generation!=cup_rt_generation())
        return 0;
    const uint32_t required=old.count+1;
    if (required>old.capacity) {
        uint32_t capacity=old.capacity*2u;
        if (capacity<4u || capacity>INT32_MAX)
            capacity=4u;
        if (capacity<required)
            capacity=required;
        if (capacity>(UINT32_MAX-ARRAY_BYTES)/4)
            return 0;
        for (uint32_t i=0;i<old.count;++i) {
            unsigned char *slot=cup_rt_array_reference_slot(old.items,CUP_PAUSE_ARRAY_TAG,i);
            if (!slot || !admitted(ref(slot),accept))
                return 0;
        }
        const CupArenaFreshSpec spec={CUP_PAUSE_ARRAY_TAG,ARRAY_BYTES+4u*capacity};
        Growth g={old,value,capacity};
        return cup_rt_publish_fresh_batch(generation,&spec,1,publish_grown,&g);
    }
    unsigned char *dest=cup_rt_array_reference_slot(old.items,CUP_PAUSE_ARRAY_TAG,old.count);
    if (!dest || word(dest) || !store(dest,value))
        return 0;
    put(list+SIZE,required);
    put(list+VERSION,old.version+1);
    return 1;
}

int cup_u_pause_children_get(uint32_t index,unsigned char **out)
{
    CupPauseChildrenState state;
    if (!out || !cup_u_pause_children_state(&state) || index>=state.count)
        return 0;
    unsigned char *slot=cup_rt_array_reference_slot(state.items,CUP_PAUSE_ARRAY_TAG,index);
    if (!slot)
        return 0;
    unsigned char *value=ref(slot);
    if (value && !cup_rt_typeof(value))
        return 0;
    *out=value;
    return 1;
}
