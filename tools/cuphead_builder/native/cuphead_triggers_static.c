#include "cuphead_triggers_static.h"
#include "cuphead_object_arena.h"

enum { EMPTY, STARTED, BOSSES_WRITTEN, BOTH_WRITTEN, READY, FAILED };
static uint32_t generation, bosses, health;
static uint8_t state;

static void sync_generation(void)
{
    uint32_t now = cup_rt_generation();
    if (now != generation) {
        generation = now;
        state = EMPTY;
    }
}

int cup_u_triggers_ensure(void (*cctor)(void))
{
    sync_generation();
    if (!generation || !cctor) return 0;
    if (state == READY) return 1;
    if (state != EMPTY) return 0;
    uint32_t started = generation;
    state = STARTED;
    cctor();
    if (cup_rt_generation() != started) return 0;
    if (state == READY) return 1;
    state = FAILED;
    return 0;
}

int cup_u_triggers_store(uint32_t site, uint32_t word)
{
    if (!generation || generation != cup_rt_generation()) return 0;
    if (state == STARTED && site == 0x210434u && word == 10u) {
        bosses = word;
        state = BOSSES_WRITTEN;
        return 1;
    }
    if (state == BOSSES_WRITTEN && site == 0x21043bu && word == 9u) {
        health = word;
        state = BOTH_WRITTEN;
        return 1;
    }
    return 0;
}

int cup_u_triggers_finish(void)
{
    if (!generation || generation != cup_rt_generation() || state != BOTH_WRITTEN) return 0;
    state = READY;
    return 1;
}

int cup_u_triggers_read(uint32_t field, uint32_t *word)
{
    if (!word || !generation || generation != cup_rt_generation() || state != READY) return 0;
    switch (field) {
    case 0x04004296u: *word = bosses; return 1;
    case 0x04004297u: *word = health; return 1;
    default: return 0;
    }
}
