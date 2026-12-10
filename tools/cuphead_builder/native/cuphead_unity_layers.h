#ifndef CUPHEAD_UNITY_LAYERS_H
#define CUPHEAD_UNITY_LAYERS_H
#include <stdint.h>

/* The loader supplies 32 exact TagManager layer names from the original
 * installation. Null positions are empty; valid names use native UTF-16 interning. */
int cup_u_publish_layer_names(const unsigned char *const names[32]);
/* Success includes documented not-found (-1, returned as CLR int32 bits).
 * Failure means the original table/name has not been verified. */
int cup_u_name_to_layer(const unsigned char *name, uint32_t *layer);
/* Populated only from the verified original project tags; no built-in
 * tags are inferred. Publication and queries are arena-generation scoped. */
int cup_u_publish_project_tags(const unsigned char *const names[], uint32_t count);
int cup_u_set_gameobject_tag(const unsigned char *owner, const unsigned char *name);
int cup_u_read_gameobject_tag(const unsigned char *owner, const unsigned char **name);
#endif
