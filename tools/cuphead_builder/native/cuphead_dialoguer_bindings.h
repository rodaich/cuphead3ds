#ifndef CUPHEAD_DIALOGUER_BINDINGS_H
#define CUPHEAD_DIALOGUER_BINDINGS_H
#include "cuphead_dialoguer_initialize.h"

/* Bind exact native delegate lists as proved by the original startup link.
 * The sole caller-owned service loads the real authored DialoguerData.
 * No provider means no initialization; no CLR handler is executed here. */
int cup_dialoguer_bind_authored_resource(void *context,
    int (*load_authored_data)(void *context,unsigned char **data));
#endif
