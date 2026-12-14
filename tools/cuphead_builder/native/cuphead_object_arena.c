#include "cuphead_object_arena.h"

#define ALIGNMENT 8u
#define HEADER_BYTES 8u
static unsigned char *arena;
static uint32_t capacity;
static uint32_t used;
static uint32_t generation;
static const CupRtPrototype *prototypes;
static uint32_t prototype_count, prototype_generation;
static CupRtPrototypeFactory prototype_factory;
static void *prototype_context;

static void put_u32(unsigned char *p, uint32_t v)
{
    for (unsigned i = 0; i < 4; ++i)
        p[i] = (unsigned char)(v >> (8u * i));
}

int cup_rt_bind_arena(void *storage, uint32_t bytes)
{
    uintptr_t start = (uintptr_t)storage;
    if (!start || (start & (ALIGNMENT - 1u)) || bytes < HEADER_BYTES + ALIGNMENT
        || UINTPTR_MAX - start < bytes)
        return 0;
    arena = storage;
    capacity = bytes;
    used = 0;
    ++generation;
    prototypes = 0;
    prototype_count = 0;
    prototype_factory = 0;
    prototype_context = 0;
    return 1;
}

unsigned char *cup_rt_new(uint32_t type_token, uint32_t payload_bytes)
{
    if (!arena || type_token <= 0x02000000u || type_token > 0x02ffffffu
        || payload_bytes == 0 || payload_bytes > UINT32_MAX - HEADER_BYTES - (ALIGNMENT - 1u))
        return 0;
    uint32_t total = (HEADER_BYTES + payload_bytes + (ALIGNMENT - 1u)) & ~(ALIGNMENT - 1u);
    if (total > capacity - used)
        return 0;
    unsigned char *object = arena + used;
    used += total;
    put_u32(object, type_token);
    put_u32(object + 4, payload_bytes);
    /* Volatile byte stores avoid a libc memset dependency under -ffreestanding. */
    volatile unsigned char *payload = object + HEADER_BYTES;
    for (uint32_t i = 0; i < total - HEADER_BYTES; ++i)
        payload[i] = 0;
    return object + HEADER_BYTES;
}

static uint32_t get_u32(const unsigned char *p)
{
    uint32_t value = 0;
    for (unsigned i = 0; i < 4; ++i)
        value |= (uint32_t)p[i] << (8u * i);
    return value;
}

uint32_t cup_rt_generation(void)
{
    return generation;
}

uint32_t cup_rt_typeof(const unsigned char *object)
{
    if (!arena || !object)
        return 0;
    uintptr_t start = (uintptr_t)arena;
    uintptr_t ptr = (uintptr_t)object;
    if ((ptr & (ALIGNMENT - 1u)) || ptr < start || ptr - start < HEADER_BYTES
        || ptr - start >= used)
        return 0;
    const unsigned char *header = arena + (ptr - start - HEADER_BYTES);
    uint32_t token = get_u32(header);
    uint32_t size = get_u32(header + 4);
    if (token <= 0x02000000u || token > 0x02ffffffu || !size || size > used - (ptr - start))
        return 0;
    return token;
}

int cup_rt_store_ref(unsigned char *slot, unsigned char *object, uint32_t type_token)
{
    if (!slot || ((uintptr_t)slot & 3u) || !arena
        || type_token <= 0x02000000u || type_token > 0x02ffffffu)
        return 0;
    if (object && ((uintptr_t)object > UINT32_MAX || cup_rt_typeof(object) != type_token))
        return 0;
    put_u32(slot, (uint32_t)(uintptr_t)object);
    return 1;
}

#define ARRAY_HEADER_BYTES 8u
#define MAPPED_ARRAY_HEADER_BYTES 16u
#define ARRAY_TAG_MASK 0xfff00000u
#define VALUE_ARRAY_TAG 0x02e00000u
#define MAPPED_ARRAY_TAG 0x02d00000u

static unsigned char *new_array(uint32_t type_token, uint32_t count,
                                uint32_t element_bytes, uint32_t header_bytes)
{
    if (count > INT32_MAX || !element_bytes || (element_bytes & 3u) ||
        (uint64_t)count * element_bytes > UINT32_MAX - header_bytes)
        return 0;
    unsigned char *array = cup_rt_new(type_token, header_bytes + count * element_bytes);
    if (array) {
        put_u32(array, count);
        put_u32(array + 4, element_bytes);
    }
    return array;
}

unsigned char *cup_rt_new_array(uint32_t type_token, uint32_t count, uint32_t element_bytes)
{
    if ((type_token & ARRAY_TAG_MASK) != VALUE_ARRAY_TAG)
        return 0;
    return new_array(type_token, count, element_bytes, ARRAY_HEADER_BYTES);
}

unsigned char *cup_rt_new_mapped_array(uint32_t type_token, uint32_t count, uint32_t element_bytes,
                                      uint32_t reference_offset)
{
    if ((type_token & ARRAY_TAG_MASK) != MAPPED_ARRAY_TAG || element_bytes < 4 ||
        (reference_offset & 3u) || reference_offset > element_bytes - 4)
        return 0;
    unsigned char *array = new_array(type_token, count, element_bytes, MAPPED_ARRAY_HEADER_BYTES);
    if (array)
        put_u32(array + 8, reference_offset);
    return array;
}

static unsigned char *array_element(unsigned char *array, uint32_t type_token,
                                    uint32_t index, uint32_t header_bytes)
{
    if (cup_rt_typeof(array) != type_token)
        return 0;
    uint32_t size = get_u32(array - 4);
    if (size < header_bytes)
        return 0;
    uint32_t count = get_u32(array), width = get_u32(array + 4);
    if (index >= count || !width || (width & 3u) ||
        (uint64_t)count * width != size - header_bytes)
        return 0;
    return array + header_bytes + index * width;
}

unsigned char *cup_rt_array_element(unsigned char *array, uint32_t type_token, uint32_t index)
{
    switch (type_token & ARRAY_TAG_MASK) {
    case VALUE_ARRAY_TAG: return array_element(array, type_token, index, ARRAY_HEADER_BYTES);
    case MAPPED_ARRAY_TAG: return array_element(array, type_token, index, MAPPED_ARRAY_HEADER_BYTES);
    default: return 0;
    }
}

unsigned char *cup_rt_array_reference_slot(unsigned char *array, uint32_t type_token, uint32_t index)
{
    if ((type_token & ARRAY_TAG_MASK) != MAPPED_ARRAY_TAG)
        return 0;
    unsigned char *element = array_element(array, type_token, index, MAPPED_ARRAY_HEADER_BYTES);
    if (!element)
        return 0;
    uint32_t offset = get_u32(array + 8), width = get_u32(array + 4);
    return width >= 4 && !(offset & 3u) && offset <= width - 4 ? element + offset : 0;
}

/* The descriptor is immutable for the duration of validation and cloning.
 * Preflight sizes and fixups before allocating; only explicit internal edges
 * are rewritten. The input templates never become live mutable instances. */
static int graph_valid(const CupRtGraph *g, uint32_t *needed)
{
    if (!g || !g->nodes || !g->node_count || g->node_count > CUP_RT_GRAPH_NODES
        || g->result_node >= g->node_count || g->ref_count > CUP_RT_GRAPH_REFS
        || (g->ref_count && !g->refs))
        return 0;
    uint32_t total = 0;
    for (uint32_t i = 0; i < g->node_count; ++i) {
        const CupRtGraphNode *n = &g->nodes[i];
        if (n->type <= 0x02000000u || n->type > 0x02cfffffu || !n->size
            || n->size > UINT32_MAX - HEADER_BYTES - (ALIGNMENT - 1u))
            return 0;
        uint32_t span = (HEADER_BYTES + n->size + (ALIGNMENT - 1u)) & ~(ALIGNMENT - 1u);
        if (span > UINT32_MAX - total)
            return 0;
        total += span;
    }
    for (uint32_t i = 0; i < g->ref_count; ++i) {
        const CupRtGraphRef *r = &g->refs[i];
        if (r->owner >= g->node_count || r->target >= g->node_count)
            return 0;
        const CupRtGraphNode *n = &g->nodes[r->owner];
        if ((r->offset & 3u) || n->size < 4u || r->offset > n->size - 4u
            || (n->bytes && get_u32(n->bytes + r->offset)))
            return 0;
        if (i && (g->refs[i-1].owner > r->owner ||
            (g->refs[i-1].owner == r->owner && g->refs[i-1].offset >= r->offset)))
            return 0;
    }
    *needed = total;
    return 1;
}

static unsigned char *clone_graph(const CupRtGraph *g, unsigned char **out, uint32_t out_count)
{
    uint32_t needed;
    if (!arena || !graph_valid(g, &needed) || needed > capacity - used
        || (out && out_count < g->node_count))
        return 0;
    /* The runtime's reference slots encode 32-bit native addresses. */
    uintptr_t base = (uintptr_t)(arena + used);
    if (base > UINT32_MAX || needed - 1u > UINT32_MAX - base)
        return 0;
    uint32_t checkpoint = used;
    unsigned char *objects[CUP_RT_GRAPH_NODES];
    for (uint32_t i = 0; i < g->node_count; ++i) {
        const CupRtGraphNode *n = &g->nodes[i];
        objects[i] = cup_rt_new(n->type, n->size);
        if (!objects[i])
            goto reject;
        if (n->bytes)
            for (uint32_t j = 0; j < n->size; ++j)
                objects[i][j] = n->bytes[j];
    }
    for (uint32_t i = 0; i < g->ref_count; ++i) {
        const CupRtGraphRef *r = &g->refs[i];
        if (!cup_rt_store_ref(objects[r->owner] + r->offset, objects[r->target],
                              g->nodes[r->target].type))
            goto reject;
    }
    if (out)
        for (uint32_t i = 0; i < g->node_count; ++i)
            out[i] = objects[i];
    return objects[g->result_node];
reject:
    /* No pointers have escaped; allocations after the checkpoint are private. */
    used = checkpoint;
    return 0;
}

unsigned char *cup_rt_clone_graph(const CupRtGraph *g)
{
    return clone_graph(g, 0, 0);
}

unsigned char *cup_rt_clone_graph_into(const CupRtGraph *g,
                                       unsigned char **out_nodes, uint32_t out_count)
{
    if (!out_nodes)
        return 0;
    return clone_graph(g, out_nodes, out_count);
}

int cup_rt_bind_prototypes_with_factory(const CupRtPrototype *entries, uint32_t count,
                                       CupRtPrototypeFactory factory, void *ctx)
{
    if (!arena || count > CUP_RT_GRAPH_NODES || (count && !entries))
        return 0;
    for (uint32_t i = 0; i < count; ++i) {
        const CupRtPrototype *p = &entries[i];
        uint32_t needed;
        if (!p->key || !graph_valid(p->graph, &needed)
            || p->type != p->graph->nodes[p->graph->result_node].type)
            return 0;
        for (uint32_t j = 0; j < i; ++j)
            if (entries[j].key == p->key)
                return 0;
    }
    prototypes = entries;
    prototype_count = count;
    prototype_generation = generation;
    prototype_factory = factory;
    prototype_context = ctx;
    return 1;
}

int cup_rt_bind_prototypes(const CupRtPrototype *entries, uint32_t count)
{
    return cup_rt_bind_prototypes_with_factory(entries, count, 0, 0);
}

unsigned char *cup_rt_instantiate(uint32_t type, unsigned char *prototype)
{
    if (!prototype || prototype_generation != generation)
        return 0;
    for (uint32_t i = 0; i < prototype_count; ++i)
        if (prototypes[i].key == prototype && prototypes[i].type == type) {
            uint32_t initial_generation = generation;
            unsigned char *result = prototype_factory ?
                prototype_factory(prototype_context, &prototypes[i]) :
                cup_rt_clone_graph(prototypes[i].graph);
            return initial_generation == generation && cup_rt_typeof(result) == type ? result : 0;
        }
    return 0;
}
