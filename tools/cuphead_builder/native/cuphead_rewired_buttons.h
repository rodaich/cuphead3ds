#ifndef CUPHEAD_REWIRED_BUTTONS_H
#define CUPHEAD_REWIRED_BUTTONS_H

#include <stdint.h>

/* Exact native tag reserved by AOT for the authenticated Rewired_Core
 * Rewired.Player TypeRef, not a GameObject or an arbitrary managed wrapper. */
#define CUP_REWIRED_PLAYER_TAG UINT32_C(0x02fffffb)
#define CUP_REWIRED_BUTTON_MAX_RECEIVERS 2u
#define CUP_REWIRED_BUTTON_MAX_ACTIONS 64u

enum {
    CUP_REWIRED_BUTTON_HELD=0,
    CUP_REWIRED_BUTTON_DOWN=1,
    CUP_REWIRED_BUTTON_UP=2
};

typedef struct {
    const unsigned char *receiver;
    const uint32_t *actions; /* copied; distinct raw Int32 bits, in unsigned order */
    uint32_t count;
} CupRewiredButtonProfile;

typedef struct {
    uint32_t action, held, down, up;
} CupRewiredButtonValue;

typedef struct {
    const unsigned char *receiver;
    const CupRewiredButtonValue *values; /* must match profile IDs and order exactly */
    uint32_t count;
} CupRewiredButtonSnapshot;

typedef int (*CupRewiredButtonFrameBody)(void *context,uint32_t frame);

/* The single game-thread input owner supplies the complete, independently
 * authenticated scene profile(s). This provider checks generation, identity
 * and completeness. It neither authenticates a map from raw HID nor invents
 * semantics for an omitted action. One binding per scene generation. */
int cup_rewired_buttons_bind(uint32_t generation,const CupRewiredButtonProfile *,uint32_t count);

/* Install a complete immutable frame for the duration of body only. Copies
 * all button values before calling body. Frame IDs must strictly advance;
 * a dispatched frame is consumed even if its callback reports an error.
 * No edge derivation, debouncing, held/down/up correlation, or smoothing.
 * A validated producer may supply zero, one or both edge flags as authored. */
int cup_rewired_buttons_step(uint32_t generation,uint32_t frame,
    const CupRewiredButtonSnapshot *,uint32_t count,CupRewiredButtonFrameBody body,void *context);

/* Original AOT ABI. No reads outside the active game frame or from unknown
 * actions/receivers. Invalid reads leave *button unchanged and fault an active
 * frame so a callback cannot hide an invalid input query. */
int cup_rt_rewired_get_button(const unsigned char *receiver,uint32_t action,uint32_t query,uint32_t *button);

#endif
