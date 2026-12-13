#ifndef CUPHEAD_FIRST_START_H
#define CUPHEAD_FIRST_START_H
#include <stdint.h>

#define CUP_FIRST_START_RECEIVER UINT32_C(0x020003ee)
#define CUP_FIRST_START_ITERATOR UINT32_C(0x02000e8e)

typedef enum {
    CUP_FIRST_START_REJECT=-2, CUP_FIRST_START_FAIL=-1,
    CUP_FIRST_START_WAIT=0, CUP_FIRST_START_DONE=1,
    CUP_FIRST_START_HANDOFF=2
} CupFirstStartStep;

/* Invoke the actual compiled MoveNext; read Current only if it returns true.
 * MoveNext success and its managed Boolean result are separate. */
typedef int (*CupFirstStartMove)(void *, unsigned char *, uint32_t *, unsigned char **);

/* Optional full-method continuation for states beyond the compiled entry.
 * It must be the real MoveNext and publish no partial result on failure. */
typedef struct {
    CupFirstStartMove move;
    void *context;
} CupFirstStartContinuation;
int cup_first_start_move_entry(void *,unsigned char *,uint32_t *,unsigned char **);

typedef struct {
    unsigned char *owner, *receiver, *iterator, *yielded;
    CupFirstStartMove move;
    void *context;
    uint32_t generation, frame;
    uint8_t state, busy;
} CupFirstStart;

/* Emitted only from the authenticated original Start and iterator bodies.
 * The caller owns scheduler and continuation storage through all resumes. */
CupFirstStartStep cup_aot_06000d9c(CupFirstStart *,uint32_t frame,
    unsigned char *receiver,CupFirstStartContinuation *);
int cup_first_start_ready(const CupFirstStart *,uint32_t frame,unsigned char *receiver);

/* Use one zero-initialized instance per scene-0 activation and pass only the
 * freshly created original iterator, after verified Awake and before frame
 * Update. The StartCoroutine call executes MoveNext synchronously. Null
 * yields resume on a later frame; non-null yields require the real Unity
 * scheduler and are handed off without calling MoveNext again. */
CupFirstStartStep cup_first_start(CupFirstStart *, uint32_t frame, unsigned char *receiver,
    unsigned char *iterator, CupFirstStartMove, void *context);
CupFirstStartStep cup_first_start_tick(CupFirstStart *, uint32_t frame);
/* The live engine polls the exact object yielded by original MoveNext.
 * A successful poll reports ready=0 or ready=1 for this frame. It can drive
 * the real child, but must not call into this parent scheduler again. */
typedef int (*CupFirstStartAwaitPoll)(void *,uint32_t,const unsigned char *,uint32_t *);
CupFirstStartStep cup_first_start_poll_handoff(CupFirstStart *,uint32_t,
                                             CupFirstStartAwaitPoll,void *);

int cup_first_start_yielded(const CupFirstStart *, unsigned char **out);
#endif
