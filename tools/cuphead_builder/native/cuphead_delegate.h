#ifndef CUPHEAD_DELEGATE_H
#define CUPHEAD_DELEGATE_H

#include <stdint.h>

#define CUP_ON_PLAYER_DEATH_HANDLER_TAG UINT32_C(0x02000ada)
#define CUP_ON_REVIVE_HANDLER_TAG UINT32_C(0x020009d3)

/* Closed non-static delegates with one managed-reference argument and void
 * result. C callback thunks must use this exact ABI, and a canonical thunk
 * address per bound managed method. All handles and non-null targets must
 * be live in the current single-threaded object arena. Only these functions
 * may allocate objects with the bound delegate TypeDef tag.
 * No GC, exception translation, async dispatch, or event-field atomicity. */
typedef void (*CupDelegateCall)(unsigned char *target, unsigned char *argument);

unsigned char *cup_delegate_bind(uint32_t tag, unsigned char *target, CupDelegateCall call);
/* Return 1 on success (possibly storing null), 0 for invalid arguments or
 * exhaustion (leaving *out unchanged). Non-null inputs must have exact tag. */
int cup_delegate_combine(uint32_t tag, unsigned char *left, unsigned char *right, unsigned char **out);
int cup_delegate_remove(uint32_t tag, unsigned char *source, unsigned char *value, unsigned char **out);
/* Invokes the immutable snapshot in order. Null is not callable. */
int cup_delegate_invoke(uint32_t tag, unsigned char *snapshot, unsigned char *argument);

/* Reserved type-specific void(I4) leaves carry method identities, not code
 * addresses. Use cuphead_player_death_delegate.h for the checked provider. */
typedef int (*CupDelegateI4Dispatch)(unsigned char *target,uint32_t method,uint32_t argument,int invoke);
unsigned char *cup_delegate_bind_death_i4(unsigned char *target,uint32_t method);
int cup_delegate_check_death_i4(unsigned char *snapshot,CupDelegateI4Dispatch dispatch);
int cup_delegate_invoke_death_i4(unsigned char *snapshot,uint32_t argument,CupDelegateI4Dispatch dispatch);

/* Reserved method-backed Vector3 leaves never use the scalar or reference
 * callback ABI. The scoped Vec3 adapter owns typed thunk dispatch. */
typedef int (*CupDelegateMethodVisit)(unsigned char *target,uint32_t method,void *context,int invoke);
unsigned char *cup_delegate_bind_revive_vec3(unsigned char *target,uint32_t method);
int cup_delegate_visit_revive_vec3(unsigned char *snapshot,CupDelegateMethodVisit visit,void *context,int invoke);

/* Scoped, closed System.Action for the two original PlayerStatsManager
 * callbacks. Do not cast to another Action ABI (such as the ground event).
 * The visitor authorizes a method identity before any invocation and uses
 * the actual no-argument Action calling convention, not a dummy argument. */
#define CUP_LEVEL_STATS_ACTION_TAG UINT32_C(0x02f002a1)
#define CUP_LEVEL_STATS_RECEIVER UINT32_C(0x02000ad3)
#define CUP_LEVEL_STATS_WIN UINT32_C(0x060042cd)
#define CUP_LEVEL_STATS_LOSE UINT32_C(0x060042ce)
typedef int (*CupLevelStatsActionVisit)(unsigned char *target,uint32_t method,void *context,int invoke);
unsigned char *cup_delegate_bind_level_stats_action(unsigned char *target,uint32_t method);
int cup_delegate_visit_level_stats_action(unsigned char *snapshot,CupLevelStatsActionVisit visit,
                                         void *context,int invoke);

/* Exact original Dialoguer handler TypeDefs from raw linked CLR metadata.
 * Immutable method identities are inspected here, never called via the
 * default single-reference ABI; TextPhase is an original value argument. */
#define CUP_DIALOGUER_DELEGATE_FIRST UINT32_C(0x02000b63)
unsigned char *cup_delegate_bind_dialoguer(uint32_t tag,unsigned char *target,uint32_t method);
int cup_delegate_inspect_dialoguer(uint32_t tag,unsigned char *snapshot,CupDelegateMethodVisit inspect,void *context);

/* Four closed void() delegates constructed by original PlmManager.Init. */
#define CUP_PLM_DELEGATE_FIRST UINT32_C(0x02000add)
#define CUP_PLM_MANAGER_TAG UINT32_C(0x02000ae2)
unsigned char *cup_delegate_bind_plm(uint32_t tag,unsigned char *target,uint32_t method);
int cup_delegate_inspect_plm(uint32_t tag,unsigned char *snapshot,CupDelegateMethodVisit inspect,void *context);

#endif
