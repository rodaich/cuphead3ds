#ifndef CUPHEAD_BOOT_AUDIO_PREDICATE_LIST_H
#define CUPHEAD_BOOT_AUDIO_PREDICATE_LIST_H
#include <stdint.h>

/* Closed Predicate<string> storage interface. A separate, typed dispatcher
 * must authenticate and invoke the values placed here; no delegate calls. */
#define CUP_BOOT_AUDIO_PREDICATE_TAG UINT32_C(0x02f002b1)
unsigned char *cup_boot_audio_predicate_new(uint32_t generation);
int cup_boot_audio_predicate_state(uint32_t,const unsigned char *,uint32_t *count,uint32_t *capacity);
int cup_boot_audio_predicate_add(uint32_t,unsigned char *,unsigned char *predicate);
int cup_boot_audio_predicate_get(uint32_t,const unsigned char *,uint32_t index,unsigned char **predicate);
#endif
