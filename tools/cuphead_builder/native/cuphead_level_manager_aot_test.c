#include "cuphead_object_arena.h"
#include "cuphead_progress_ref_list.h"
#include "cuphead_levels_values.h"
#include <float.h>

extern unsigned char *cup_new_private_original_level_manager(void);
static _Alignas(8) unsigned char arena[24576];
static uint32_t word(const unsigned char *p) {
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}
static int payload(const unsigned char *p,uint32_t tag,uint32_t expected) {
    uint32_t size;
    return cup_rt_read_payload_size(p,tag,&size) && size==expected;
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *p=cup_new_private_original_level_manager(), *q=cup_new_private_original_level_manager();
    if (!payload(p,0x02000418u,8) || !payload(q,0x02000418u,8) || p==q || word(p) || word(q))
        return 2;
    unsigned char *lp=(unsigned char *)(uintptr_t)word(p+4), *lq=(unsigned char *)(uintptr_t)word(q+4);
    CupProgressRefListState a,b;
    if (!cup_progress_ref_list_state(CUP_PROGRESS_LEVEL_DATA,lp,&a) ||
        !cup_progress_ref_list_state(CUP_PROGRESS_LEVEL_DATA,lq,&b) || lp==lq || a.items==b.items ||
        a.size!=CUP_LEVELS_ARRAY_COUNT || b.size!=CUP_LEVELS_ARRAY_COUNT ||
        a.version!=a.size || b.version!=b.size || a.capacity!=128 || b.capacity!=128)
        return 3;
    union { float value; uint32_t bits; } maximum={.value=FLT_MAX};
    unsigned char *previous=0;
    for (uint32_t i=0; i<CUP_LEVELS_ARRAY_COUNT; ++i) {
        unsigned char *x, *y;
        if (!cup_progress_ref_list_get(CUP_PROGRESS_LEVEL_DATA,lp,i,&x) ||
            !cup_progress_ref_list_get(CUP_PROGRESS_LEVEL_DATA,lq,i,&y) ||
            !payload(x,0x02000419u,28) || !payload(y,0x02000419u,28) ||
            x==y || x==previous || word(x)!=cup_levels_verified_source[i] || word(y)!=word(x) ||
            word(x+16)!=maximum.bits || word(y+16)!=maximum.bits)
            return 4;
        previous=x;
    }
    return 0;
}
