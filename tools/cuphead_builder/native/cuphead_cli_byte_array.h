#ifndef CUPHEAD_CLI_BYTE_ARRAY_H
#define CUPHEAD_CLI_BYTE_ARRAY_H
#include <stdint.h>

/* Packed CLI byte arrays reserve native tags 0x02c00000..0x02cfffff.
 * Payload is a little-endian u32 count followed by exactly count byte slots. */
#define CUP_RT_CLI_BYTE_ARRAY_TAG_BASE 0x02c00000u
unsigned char *cup_rt_new_cli_byte_array(uint32_t tag, uint32_t count);
/* Returns the raw zero-extended storage byte. Signedness or Boolean semantics
 * belong to the audited CIL caller. On failure, *word is unchanged. */
int cup_rt_load_cli_byte_element(const unsigned char *array, uint32_t tag,
                                 uint32_t index, uint32_t *word);
/* Stores only the low byte. No array storage is modified on failure. */
int cup_rt_store_cli_byte_element(unsigned char *array, uint32_t tag,
                                  uint32_t index, uint32_t word);
#endif
