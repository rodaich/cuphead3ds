#include "cuphead_pause_state.h"
#include "cuphead_object_arena.h"

enum { WRITE_RESET=0x21098c, WRITE_PAUSE=0x2109c9, WRITE_UNPAUSE=0x210a54 };
static uint32_t initialized_generation,state;

int cup_u_pause_state_publish_initialized(uint32_t generation)
{
    if (!generation || generation!=cup_rt_generation() || generation==initialized_generation)
        return 0;
    /* CLR initializes the actual enum storage before the authored .cctor.
     * Its original bytes write only children and never override this word. */
    state=0;
    initialized_generation=generation;
    return 1;
}

int cup_u_pause_state_read(uint32_t *out)
{
    if (!out || !initialized_generation || initialized_generation!=cup_rt_generation())
        return 0;
    *out=state;
    return 1;
}

int cup_u_pause_state_write(uint32_t site,uint32_t word)
{
    if (!initialized_generation || initialized_generation!=cup_rt_generation())
        return 0;
    if (!((site==WRITE_RESET || site==WRITE_UNPAUSE) && word==0u) &&
        !(site==WRITE_PAUSE && word==1u))
        return 0;
    state=word;
    return 1;
}
