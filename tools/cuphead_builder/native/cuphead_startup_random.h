#ifndef CUPHEAD_STARTUP_RANDOM_H
#define CUPHEAD_STARTUP_RANDOM_H

#include <stdint.h>

typedef int (*CupUnityRandomInt)(void *state, uint32_t min, uint32_t max, uint32_t *out);
typedef int (*CupUnityRandomValue)(void *state,uint32_t *binary32);

/* One authoritative Unity engine stream (or private capture playback).
 * A provider must consume one original draw on success, never reseed for
 * this call. Bind on the game thread before original startup. */
int cup_u_bind_startup_random(CupUnityRandomInt draw, void *state);
/* Both entry points consume the same live Unity state, not separate
 * generators and not a replay silently replaced by a new seed. */
int cup_u_bind_startup_random_stream(CupUnityRandomInt draw,CupUnityRandomValue unit,void *state);
int cup_u_fx_loop_random_range(uint32_t *);
int cup_u_startup_random_value(uint32_t *binary32);

int cup_u_startup_random_range(uint32_t min, uint32_t max, uint32_t *out);

int cup_u_playerdata_puzzle_random_range(uint32_t min, uint32_t max, uint32_t *out);

#endif
