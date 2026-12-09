#ifndef CUPHEAD_UNITY_OBJECTS_H
#define CUPHEAD_UNITY_OBJECTS_H

#include <stdint.h>

/* Scene bootstrap supplies registered arena wrappers. To register a GameObject,
 * pass it as both arguments; register its components with that same owner. */
int cup_u_register(unsigned char *object, unsigned char *game_object);
int cup_u_finalize_destroy(unsigned char *object);
unsigned cup_u_equal(unsigned char *left, unsigned char *right);
unsigned char *cup_u_get_component(unsigned char *self, int (*accept)(uint32_t type));

unsigned char *cup_u_get_transform(unsigned char *self, uint32_t transform_type);

#endif
