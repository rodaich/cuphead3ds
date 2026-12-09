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

#endif
