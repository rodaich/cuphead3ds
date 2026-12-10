#ifndef CUPHEAD_DIALOGUER_INITIALIZE_H
#define CUPHEAD_DIALOGUER_INITIALIZE_H

#include <stdint.h>

#define CUP_DIALOGUER_EVENTS_TAG UINT32_C(0x02000b58)
#define CUP_DIALOGUER_DATA_TAG UINT32_C(0x02000b6d)
#define CUP_DIALOGUER_SUBSCRIPTIONS 8u

enum CupDialoguerHandlerShape {
    CUP_DIALOGUER_VOID,
    CUP_DIALOGUER_TEXT_PHASE,
    CUP_DIALOGUER_TWO_STRINGS
};

typedef struct {
    uint32_t index, handler, constructor, add, delegate_type, static_field;
    enum CupDialoguerHandlerShape shape;
} CupDialoguerSubscription;

/* These callbacks implement the original signed/scoped leaf operations. The
 * caller must validate original method linkage and authored resource provenance.
 * Hooks have exclusive, non-reentrant use of the single-threaded CLR arena.
 * Callbacks must not mutate these statics directly or rebind the arena. */
typedef struct {
    void *context;
    int (*load_authored_data)(void *context, unsigned char **data);
    int (*bind_handler)(void *context, const CupDialoguerSubscription *site,
                        unsigned char *events, unsigned char **delegate);
    /* Called only when there is an existing non-null multicast list.
     * Return a new immutable snapshot equivalent to left+right. */
    int (*combine)(void *context, const CupDialoguerSubscription *site,
                   unsigned char *left, unsigned char *right, unsigned char **result);
} CupDialoguerInitServices;

typedef struct {
    unsigned char *events, *data;
    uint32_t ready;
} CupDialoguerState;

/* 1 means original readiness completed, including already-ready early return.
 * 0 means the next dependent operation failed or is unsupported. It does not
 * roll back earlier observable static writes: a retry allocates a fresh events
 * target and combines new delegates into the earlier successful subscriptions.
 * Unsupported callback reentry fails closed instead of beginning nested init.
 * This does not dispatch callbacks, handle CLR exceptions, or serialize XML. */
int cup_dialoguer_initialize(const CupDialoguerInitServices *services);
/* The game bootstrap supplies a real authored resource and typed delegate provider.
 * Copy the verified callbacks once per current arena generation; there is no
 * callback fallback and stale bindings cannot initialize a new generation. */
int cup_dialoguer_bind_initialize_services(const CupDialoguerInitServices *services);
int cup_dialoguer_initialize_bound(void);
int cup_dialoguer_read_state(CupDialoguerState *state);
int cup_dialoguer_read_subscription(uint32_t index, unsigned char **snapshot);

#endif
