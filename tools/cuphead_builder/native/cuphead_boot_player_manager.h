#ifndef CUPHEAD_BOOT_PLAYER_MANAGER_H
#define CUPHEAD_BOOT_PLAYER_MANAGER_H
#include <stdint.h>
#define CUP_PLAYER_MANAGER_INPUT_MAP_TAG UINT32_C(0x02b00023)
typedef struct {
    void *context;
    uint32_t helper_tag; /* exact player-helper wrapper authenticated by producer */
    int (*players)(void *,unsigned char **);
    int (*get_player)(void *,unsigned char *,uint32_t,unsigned char **);
} CupPlayerManagerAwake;

int cup_aot_player_manager_awake(void *services);
int cup_aot_player_manager_awake_input(uint32_t id,unsigned char **result);
int cup_aot_player_manager_awake_multiplayer(uint32_t *value);
int cup_aot_player_manager_awake_committed(uint32_t generation);
#endif
