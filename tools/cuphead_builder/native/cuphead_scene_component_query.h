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

/* Bound by the live scene service for this arena. Complete (1)
 * guarantees a complete ordered snapshot valid until this synchronous query
 * returns. An explicit original null result (2) must have null rows and zero
 * count. It is distinct from both a failed query and a verified empty array.
 * The type predicate is pure. Use a null enumerator to unbind. */
enum { CUP_SCENE_QUERY_COMPLETE = 1, CUP_SCENE_QUERY_NULL = 2 };
typedef int (*CupSceneEnumerator)(int (*accept_type)(uint32_t), const CupSceneComponentRow **rows,
                                  uint32_t *row_count, void *context);
int cup_u_bind_scene_enumerator(CupSceneEnumerator enumerate, void *context);
int cup_u_find_active_components(int (*accept_type)(uint32_t), uint32_t reference_array_tag,
                                  unsigned char **result);

/* Unity Object.FindObjectOfType(Type) obtains the ordered, nonnull native
 * Object[] and returns index zero or null when that array is empty. A null
 * array from the engine is not a successful managed return (ldlen). */
int cup_u_find_first_active_component(int (*accept_type)(uint32_t),
                                      uint32_t reference_array_tag,unsigned char **result);

#endif
