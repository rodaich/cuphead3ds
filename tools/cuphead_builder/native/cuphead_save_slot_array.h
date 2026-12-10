#ifndef CUPHEAD_SAVE_SLOT_ARRAY_H
#define CUPHEAD_SAVE_SLOT_ARRAY_H
#include <stdint.h>

#define CUP_PLAYERDATA_ARRAY_TAG UINT32_C(0x02d00003)

/* The runtime that executes PlayerData.Init, Unload and GetDataForSlot
 * must share this exact CLR static. Bind that owner, not a shadow/null
 * default. Reader/writer return 1 only after managed type initialization. */
typedef int (*CupSaveSlotArrayRead)(void *, unsigned char **);
typedef int (*CupSaveSlotArrayWrite)(void *, unsigned char *);
int cup_u_bind_save_slot_array(uint32_t, CupSaveSlotArrayRead, CupSaveSlotArrayWrite, void *);
int cup_u_read_save_slot_array(unsigned char **);
int cup_u_publish_save_slot_array(unsigned char *);
int cup_u_save_slot_array_length(unsigned char *, uint32_t *);
unsigned char *cup_u_new_save_slot_array(uint32_t length);
int cup_u_load_save_slot(unsigned char *, uint32_t, unsigned char **);
int cup_u_store_save_slot(unsigned char *, uint32_t, unsigned char *);
/* Exact authenticated PlayerData puzzle slot, not alternate save storage. */
#define CUP_PLAYERDATA_PUZZLE_ARRAY_TAG UINT32_C(0x02e00007)
unsigned char *cup_u_new_playerdata_puzzle(uint32_t);
int cup_u_write_playerdata_puzzle(unsigned char *, unsigned char *);
int cup_u_store_playerdata_puzzle_word(unsigned char *, uint32_t, uint32_t);
int cup_u_read_playerdata_puzzle(unsigned char *, unsigned char **);
int cup_u_playerdata_puzzle_length(const unsigned char *, uint32_t *);
#endif
