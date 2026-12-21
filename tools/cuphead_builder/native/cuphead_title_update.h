#ifndef CUPHEAD_TITLE_UPDATE_H
#define CUPHEAD_TITLE_UPDATE_H

#include <stdint.h>

#define CUP_START_SCREEN_TAG UINT32_C(0x020009b2)

/* The dispatcher runs on a live StartScreen, not a title preview.
 * These are the exact managed call sites, not generic input callbacks.
 * get_state must read original get_state (0x06003a36); title_screen must
 * run 0x06003a3c through normal managed audio and SceneLoader services.
 * Callback failure is propagated; no successful no-op for a missing call. */
typedef struct {
    void *context;
    int (*get_state)(void *,unsigned char *,int32_t *);
    int (*title_screen)(void *,unsigned char *);
} CupTitleUpdateCalls;

/* Generated only after validating the original dispatcher. The original
 * splash callback is an empty managed body in the supported image. */
int cup_aot_title_update_original(const CupTitleUpdateCalls *,unsigned char *receiver);

/* Exact managed service calls from UpdateTitleScreen (0x06003a3c).
 * The SceneLoader request must use the live original loader, not load a
 * fabricated menu or report success before accepting the original request. */
typedef struct {
    void *context;
    int (*play)(void *,unsigned char *managed_string);
    int (*load_scene)(void *,int32_t,int32_t,int32_t,int32_t,unsigned char *);
    int (*set_enabled)(void *,unsigned char *,uint32_t);
} CupTitleScreenServices;

/* Drop-in replacements for the two original dispatcher call sites. For
 * cup_aot_title_update_screen, the context is CupTitleScreenServices*. */
int cup_aot_title_update_read_state(void *,unsigned char *,int32_t *);
int cup_aot_title_update_screen(void *,unsigned char *);

/* Bind only at the original PlayerManager delegate target. The original
 * callback ignores PlayerId and sets the exact StartScreen selection latch. */
int cup_aot_title_on_player_joined(unsigned char *,int32_t);

/* Exact Behaviour.set_enabled for StartScreen. No OnEnable/OnDisable
 * method exists in this verified subtype's managed ancestor chain. */
int cup_aot_title_set_enabled(void *,unsigned char *,uint32_t);

#endif
