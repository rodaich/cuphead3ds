#ifndef CUPHEAD_TRANSFORM_LIST_GROWTH_H
#define CUPHEAD_TRANSFORM_LIST_GROWTH_H

#include <stdint.h>

#define CUP_NATIVE_GROWING_TRANSFORM_LIST UINT32_C(0x02b00001)
#define CUP_NATIVE_GROWING_TRANSFORM_STORAGE UINT32_C(0x02b00002)

typedef struct {
    uint32_t size, capacity, version;
} CupTransformGrowthState;

/* Native-only closed List<Transform> storage. This is not the existing fixed
 * ref-list ABI, a CLR exception path, or a complete List<T> implementation.
 * Old backing blocks are retained by the arena until it is rebound. Wrappers
 * and backing bytes are private to this API, not mutable managed fields. */
unsigned char *cup_transform_growth_create(void);
/* Accept CLR null or a canonical registered Transform, including tombstones.
 * Append advances version once; refusal/OOM leaves existing list unchanged. */
int cup_transform_growth_add(unsigned char *list, unsigned char *value);
/* Use the original comparer in stored-first order. A refused read leaves the
 * supplied output unchanged. Scope is the single current arena generation. */
int cup_transform_growth_contains(const unsigned char *list, unsigned char *query, uint32_t *found);
int cup_transform_growth_get(const unsigned char *list, uint32_t index, unsigned char **value);
int cup_transform_growth_read_state(const unsigned char *list, CupTransformGrowthState *state);

#endif
