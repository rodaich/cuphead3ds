#ifndef CUPHEAD_PAUSE_CHILDREN_H
#define CUPHEAD_PAUSE_CHILDREN_H
#include <stdint.h>

#define CUP_PAUSE_LIST_TAG UINT32_C(0x02b00010)
#define CUP_PAUSE_ARRAY_TAG UINT32_C(0x02d00010)

typedef struct {
    unsigned char *list, *items;
    uint32_t count, capacity, version;
} CupPauseChildrenState;

/* Lowers the actual original .cctor: install the closed Mono List and
 * publish the initialized PauseManager slot only after success. */
int cup_u_pause_children_ensure(void);
/* Original exact AddChild: duplicates and null are real list entries.
 * accept validates the exact CLR receiver ancestry of non-null objects. */
int cup_u_pause_children_append(unsigned char *value,int (*accept)(uint32_t tag));
int cup_u_pause_children_state(CupPauseChildrenState *out);
int cup_u_pause_children_get(uint32_t index,unsigned char **out);
#endif
