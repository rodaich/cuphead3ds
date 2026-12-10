#ifndef CUPHEAD_LEVELS_VALUES_H
#define CUPHEAD_LEVELS_VALUES_H

#include <stdint.h>

#ifndef CUP_LEVELS_ARRAY_TAG
#define CUP_LEVELS_ARRAY_TAG UINT32_C(0x02e0000c)
#endif
#define CUP_LEVELS_ARRAY_COUNT 70u
/* Supplied only by the separately generated private unit. No default data. */
extern const uint32_t cup_levels_verified_source[CUP_LEVELS_ARRAY_COUNT];
/* Fresh exact Levels[] clone in the currently bound managed arena. */
unsigned char *cup_levels_clone_bound(void);

#endif
