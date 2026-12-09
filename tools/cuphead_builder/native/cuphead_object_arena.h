#ifndef CUPHEAD_OBJECT_ARENA_H
#define CUPHEAD_OBJECT_ARENA_H

#include <stdint.h>

/* Single-threaded managed payload arena. Rebinding invalidates all objects.
 * The caller provides aligned, exclusively owned storage. No GC yet. */
int cup_rt_bind_arena(void *storage, uint32_t bytes);
unsigned char *cup_rt_new(uint32_t type_token, uint32_t payload_bytes);

#endif
