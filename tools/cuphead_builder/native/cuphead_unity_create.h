#ifndef CUPHEAD_UNITY_CREATE_H
#define CUPHEAD_UNITY_CREATE_H

#include <stdint.h>
#define CUP_NATIVE_GAMEOBJECT UINT32_C(0x02fffff9)
#define CUP_NATIVE_TRANSFORM UINT32_C(0x02fffffe)

/* Scoped compatibility for a named GameObject with its mandatory Transform.
 * No extra components, physics state, or scene activation are implied. */
unsigned char *cup_u_create_named_gameobject(const unsigned char *name);
/* Register preallocated exact owners into the same arena as one operation. */
int cup_u_register_named_gameobject(unsigned char *owner, unsigned char *transform,
                                    const unsigned char *name);
int cup_u_read_named_gameobject(const unsigned char *owner, const unsigned char **name);
#endif
