#ifndef CUPHEAD_SCENE_COMPONENT_QUERY_H
#define CUPHEAD_SCENE_COMPONENT_QUERY_H

#include <stdint.h>

typedef struct {
    unsigned char *component;
    const unsigned char *transform;
    uint32_t loaded_scene_instance, excluded_by_dontsave;
} CupSceneComponentRow;

/* The engine must supply the complete, current enumeration of matching
 * candidates in the order recorded for its original Unity compatibility
 * target. Arena allocation order and serialized IDs are not encounter order.
 * This materializes a checked reference array, not a global world search;
 * callers lacking an authoritative enumeration must not pass an empty one. */
int cup_u_materialize_active_components(const CupSceneComponentRow *rows, uint32_t row_count,
                                        uint32_t arena_generation, uint32_t reference_array_tag,
                                        int (*accept_type)(uint32_t), unsigned char **result);

/* Bound by the live scene service for this arena. Enumerator success (1)
 * guarantees a complete ordered snapshot valid until this synchronous query
 * returns. The type predicate is pure. Use a null enumerator to unbind. */
typedef int (*CupSceneEnumerator)(int (*accept_type)(uint32_t), const CupSceneComponentRow **rows,
                                  uint32_t *row_count, void *context);
int cup_u_bind_scene_enumerator(CupSceneEnumerator enumerate, void *context);
int cup_u_find_active_components(int (*accept_type)(uint32_t), uint32_t reference_array_tag,
                                  unsigned char **result);

#endif
