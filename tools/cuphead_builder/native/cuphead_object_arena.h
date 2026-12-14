#ifndef CUPHEAD_OBJECT_ARENA_H
#define CUPHEAD_OBJECT_ARENA_H

#include <stdint.h>

/* Single-threaded managed payload arena. Rebinding invalidates all objects.
 * The caller provides aligned, exclusively owned storage. No GC yet. */
int cup_rt_bind_arena(void *storage, uint32_t bytes);
uint32_t cup_rt_generation(void);
unsigned char *cup_rt_new(uint32_t type_token, uint32_t payload_bytes);
/* Reads the type tag of a live pointer issued by this arena; 0 is invalid. */
uint32_t cup_rt_typeof(const unsigned char *object);
/* Stores a typed native arena reference (or null); caller supplies a valid field slot. */
int cup_rt_store_ref(unsigned char *slot, unsigned char *object, uint32_t type_token);

/* Zero-initialized word-aligned value arrays; tags in 0x02e00000..0x02efffff. */
unsigned char *cup_rt_new_array(uint32_t type_token, uint32_t count, uint32_t element_bytes);
/* One audited 32-bit reference slot per value. No GC or write barrier yet. */
unsigned char *cup_rt_new_mapped_array(uint32_t type_token, uint32_t count, uint32_t element_bytes,
                                      uint32_t reference_offset);
unsigned char *cup_rt_array_reference_slot(unsigned char *array, uint32_t type_token, uint32_t index);
/* The array pointer must be live in the same arena generation. */
unsigned char *cup_rt_array_element(unsigned char *array, uint32_t type_token, uint32_t index);

/* Bounded, immutable graph templates. Reference slots must be sorted by (owner, offset), declared and
 * initially zero. Only exact local type tags are supported. No lifecycle
 * callbacks, external references, asset decoding or scene activation here. */
#define CUP_RT_GRAPH_NODES 256u
#define CUP_RT_GRAPH_REFS 4096u
typedef struct {
    uint32_t type, size;
    const unsigned char *bytes;
} CupRtGraphNode;
typedef struct {
    uint32_t owner, offset, target;
} CupRtGraphRef;
typedef struct {
    const CupRtGraphNode *nodes;
    uint32_t node_count;
    const CupRtGraphRef *refs;
    uint32_t ref_count, result_node;
} CupRtGraph;
typedef struct {
    uint32_t type;
    const unsigned char *key;
    const CupRtGraph *graph;
} CupRtPrototype;
/* Bind immutable, caller-owned entries for this arena generation. */
int cup_rt_bind_prototypes(const CupRtPrototype *entries, uint32_t count);
/* Optional checked provider takes ownership of instantiation for a table.
 * The graph-only default remains valid for explicit data-only prototypes. */
typedef unsigned char *(*CupRtPrototypeFactory)(void *ctx, const CupRtPrototype *entry);
int cup_rt_bind_prototypes_with_factory(const CupRtPrototype *entries, uint32_t count,
                                       CupRtPrototypeFactory factory, void *ctx);
unsigned char *cup_rt_instantiate(uint32_t type, unsigned char *prototype);
/* Clone one graph atomically. No partial allocations on invalid input or OOM. */
unsigned char *cup_rt_clone_graph(const CupRtGraph *graph);
/* On success, expose all nodes after fixups; on failure out_nodes is untouched. */
unsigned char *cup_rt_clone_graph_into(const CupRtGraph *graph,
                                       unsigned char **out_nodes, uint32_t out_count);
#endif
