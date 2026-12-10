#ifndef CUPHEAD_PLAYER_REVIVE_DELEGATE_H
#define CUPHEAD_PLAYER_REVIVE_DELEGATE_H
#include "cuphead_delegate.h"

#define CUP_REVIVE_PRE_SLOT UINT32_C(0x06003b37)
#define CUP_REVIVE_MAIN_SLOT UINT32_C(0x06003b3a)

/* Shared AOT ABI: exact three Unity binary32 words, by value. */
typedef struct CupReviveVector3 { uint32_t w[3]; } CupReviveVector3;
typedef void (*CupPlayerReviveThunk)(unsigned char *receiver,CupReviveVector3 position);
typedef struct {
    uint32_t slot,receiver_tag,method;
    CupPlayerReviveThunk thunk;
} CupPlayerReviveTarget;
typedef struct {
    unsigned char *receiver;
    uint32_t generation,slot,method;
} CupPlayerReviveBinding;

/* Six proved (slot,receiver,method,thunk) rows; both slots cover all three
 * exact authored receiver classes. An inherited MethodDef may be shared only
 * within its own virtual slot. No fallback, and once per arena generation. */
int cup_player_revive_bind_targets(const CupPlayerReviveTarget *rows,uint32_t count);
int cup_player_revive_resolve(uint32_t slot,unsigned char *receiver,CupPlayerReviveBinding *out);
unsigned char *cup_player_revive_delegate_new(unsigned char *receiver,const CupPlayerReviveBinding *binding);
int cup_player_revive_delegate_validate(unsigned char *snapshot);
int cup_player_revive_delegate_invoke(unsigned char *snapshot,CupReviveVector3 position);

#endif
