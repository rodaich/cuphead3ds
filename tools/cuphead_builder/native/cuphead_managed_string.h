#ifndef CUPHEAD_MANAGED_STRING_H
#define CUPHEAD_MANAGED_STRING_H

#include <stdint.h>

/* Native tag, not an original managed TypeDef. CLR strings have exact
 * UTF-16 code units and interned literal identity within an arena generation. */
#define CUP_MANAGED_STRING_TAG UINT32_C(0x02fffffa)
unsigned char *cup_rt_intern_string(const uint16_t *units, uint32_t count);
/* Remaining distinct serialized string identities in the active arena. */
uint32_t cup_rt_serialized_string_slots(void);
/* Fresh identity for a caller-verified non-aliased serialized string. */
unsigned char *cup_rt_new_serialized_string(const uint16_t *units,uint32_t count);
/* Read only verified immutable strings within the current arena generation. */
int cup_rt_string_length(const unsigned char *string, uint32_t *count);
/* Status and predicate are separate; invalid references leave the output unchanged. */
int cup_rt_string_is_null_or_empty(const unsigned char *string, uint32_t *result);
int cup_rt_string_char_at(const unsigned char *string, uint32_t index, uint16_t *unit);

int cup_rt_copy_string_units(const unsigned char *string,uint16_t *units,uint32_t count);

#endif
