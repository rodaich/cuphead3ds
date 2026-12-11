#include "cuphead_dlc_statics.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"

enum { DLC_COUNT=14 };
enum { EMPTY, RUNNING, READY, FAILED };
#define FIRST_FIELD UINT32_C(0x04004288)
static uint32_t generation, written;
static uint8_t phase;
static unsigned char *strings[DLC_COUNT];

int cup_u_dlc_ensure(void (*cctor)(void))
{
    uint32_t live=cup_rt_generation();
    if (!live || !cctor) return 0;
    if (generation!=live) {
        generation=live;
        written=0;
        phase=EMPTY;
    }
    if (phase==READY) return 1;
    if (phase!=EMPTY) return 0;
    phase=RUNNING;
    cctor();
    if (cup_rt_generation()!=live) return 0;
    if (phase==READY) return 1;
    phase=FAILED;
    return 0;
}

int cup_u_dlc_store(uint32_t field,unsigned char *string)
{
    uint32_t count;
    if (!generation || generation!=cup_rt_generation() || phase!=RUNNING ||
        written>=DLC_COUNT || field!=FIRST_FIELD+written ||
        !cup_rt_string_length(string,&count)) return 0;
    strings[written++]=string;
    return 1;
}

int cup_u_dlc_finish(void)
{
    if (!generation || generation!=cup_rt_generation() || phase!=RUNNING || written!=DLC_COUNT) return 0;
    phase=READY;
    return 1;
}

int cup_u_dlc_read(uint32_t field,unsigned char **string)
{
    const uint32_t n=field-FIRST_FIELD;
    if (!generation || generation!=cup_rt_generation() || phase!=READY || !string || n>=DLC_COUNT)
        return 0;
    *string=strings[n];
    return 1;
}
