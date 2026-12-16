#ifndef CUPHEAD_OBJECT_ARENA_H
#define CUPHEAD_OBJECT_ARENA_H

#include <stdint.h>

/* Single-threaded managed payload arena. Rebinding invalidates all objects.
 * The caller provides aligned, exclusively owned storage. No GC yet. */
int cup_rt_bind_arena(void *storage, uint32_t bytes);
/* Unbind only the exact current storage generation, before freeing it.
 * Zero is returned by cup_rt_generation while unbound; issued nonzero
 * generations are never reused. */
int cup_rt_unbind_arena(void *storage, uint32_t expected_generation);
uint32_t cup_rt_generation(void);
unsigned char *cup_rt_new(uint32_t type_token, uint32_t payload_bytes);
/* A read-only same-generation watermark; it confers no allocation authority. */
uint32_t cup_rt_allocation_checkpoint(void);
int cup_rt_payload_allocated_after(const unsigned char *object, uint32_t type_token,
                                   uint32_t generation, uint32_t checkpoint);
/* Reads the type tag of a live pointer issued by this arena; 0 is invalid. */
uint32_t cup_rt_typeof(const unsigned char *object);
int cup_rt_matches_payload(const unsigned char *object, uint32_t type_token, uint32_t bytes);
/* Checks an actual live payload boundary and tag; leaves *bytes untouched on failure. */
int cup_rt_read_payload_size(const unsigned char *object, uint32_t type_token, uint32_t *bytes);
/* Stores a typed native arena reference (or null); caller supplies a valid field slot. */
int cup_rt_store_ref(unsigned char *slot, unsigned char *object, uint32_t type_token);

/* Zero-initialized word-aligned value arrays; tags in 0x02e00000..0x02efffff. */
unsigned char *cup_rt_new_array(uint32_t type_token, uint32_t count, uint32_t element_bytes);
/* One audited 32-bit reference slot per value. No GC or write barrier yet. */
unsigned char *cup_rt_new_mapped_array(uint32_t type_token, uint32_t count, uint32_t element_bytes,
                                      uint32_t reference_offset);
unsigned char *cup_rt_array_reference_slot(unsigned char *array, uint32_t type_token, uint32_t index);
/* Scoped copy consumers also require the exact audited stride/reference layout. */
unsigned char *cup_rt_checked_mapped_element(unsigned char *array, uint32_t type_token,
    uint32_t index, uint32_t stride, uint32_t reference_offset);
/* Checked ldlen support for exact audited layouts, including empty arrays.
 * On format or type mismatch, *count is unchanged. */
int cup_rt_read_mapped_array_count(const unsigned char *array, uint32_t type_token,
    uint32_t stride, uint32_t reference_offset, uint32_t *count);
/* The array pointer must be live in the same arena generation. */
unsigned char *cup_rt_array_element(unsigned char *array, uint32_t type_token, uint32_t index);

#endif
