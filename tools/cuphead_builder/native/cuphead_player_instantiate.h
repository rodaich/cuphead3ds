#ifndef CUPHEAD_PLAYER_INSTANTIATE_H
#define CUPHEAD_PLAYER_INSTANTIATE_H

#include <stdint.h>

enum {
    CUP_PLAYER_GROUND_TYPE = 0x02000a1d,
    CUP_PLAYER_PLANE_TYPE = 0x02000a99,
    CUP_PLAYER_ARCADE_TYPE = 0x020009dd
};

enum {
    CUP_PLAYER_CLONE_STRUCTURE = 1u,
    CUP_PLAYER_CLONE_FIXUPS = 2u,
    CUP_PLAYER_CLONE_SCENE_ADMISSION = 4u,
    /* Original Awake/OnEnable have run synchronously where required by
       authored effective activity. Inactive objects must not get fake calls. */
    CUP_PLAYER_CLONE_LIFECYCLE = 8u,
    CUP_PLAYER_CLONE_COMPLETE = 15u
};

typedef struct {
    unsigned char *object;
    uint32_t generation;
    uint32_t completed;
} CupPlayerCloneResult;

/* Trusted lifecycle provider only. Success means this invocation created
 * a fresh clone for prototype, not an existing scene object. A failed
 * preflight must not partially admit a clone. If original code ran before
 * failure, its side effects cannot be rolled back by this adapter: fail
 * closed and stop startup rather than retry or substitute another player.
 */
typedef int (*CupPlayerCloneLifecycle)(void *context, unsigned char *prototype,
    uint32_t type, uint32_t generation, CupPlayerCloneResult *result);

/* Single-threaded; bind once in the current arena generation. The trusted
 * original-resource loader enrolls each exact canonical asset separately.
 * The resource object is not a Unity scene component or a registry tombstone.
 */
int cup_u_bind_player_instantiate(uint32_t generation, CupPlayerCloneLifecycle clone, void *context);
int cup_u_enroll_player_prototype(uint32_t generation, unsigned char *prototype, uint32_t type);

/* No default template, clone, or deferred lifecycle. Out remains unchanged
 * on refusal. This boundary does not implement serialization or callbacks.
 */
int cup_u_instantiate_player(unsigned char *prototype, uint32_t type, unsigned char **out);

#endif
