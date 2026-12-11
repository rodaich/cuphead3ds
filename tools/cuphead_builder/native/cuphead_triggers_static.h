#ifndef CUPHEAD_TRIGGERS_STATIC_H
#define CUPHEAD_TRIGGERS_STATIC_H
#include <stdint.h>

/* Run the original AOT initializer. A caller may defer it to a field access
 * only when the exact CLR TypeDef has beforefieldinit. */
int cup_u_triggers_ensure(void (*cctor)(void));
int cup_u_triggers_store(uint32_t site, uint32_t word);
int cup_u_triggers_finish(void);
int cup_u_triggers_read(uint32_t field, uint32_t *word);
#endif
