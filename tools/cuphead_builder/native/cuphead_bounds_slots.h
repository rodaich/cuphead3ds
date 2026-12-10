#ifndef CUPHEAD_BOUNDS_SLOTS_H
#define CUPHEAD_BOUNDS_SLOTS_H
#include <stdint.h>

/* Restricted native storage for the original Bounds.Side domain (0 to 3).
 * This is not a general CLR Dictionary implementation. Null is a present
 * value, and a Unity-destroyed object remains a stored reference. */
#define CUP_BOUNDS_SLOTS_TAG UINT32_C(0x02fffff8)
unsigned char *cup_rt_new_bounds_slots(void);
int cup_rt_bounds_slots_add(unsigned char *slots, uint32_t side, unsigned char *box);
int cup_rt_bounds_slots_contains(const unsigned char *slots, uint32_t side, uint32_t *out);
int cup_rt_bounds_slots_get(const unsigned char *slots, uint32_t side, unsigned char **out);
#endif
