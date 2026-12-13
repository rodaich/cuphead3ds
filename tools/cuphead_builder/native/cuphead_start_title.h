#ifndef CUPHEAD_START_TITLE_H
#define CUPHEAD_START_TITLE_H
#include "cuphead_first_start.h"

#define CUP_START_TITLE_DATA UINT32_C(0x020009b3)
#define CUP_START_TITLE_OVERRIDE UINT32_C(0x020009ce)
#define CUP_START_TITLE_ITERATOR UINT32_C(0x02001567)
#define CUP_START_TITLE_HANDLE UINT32_C(0x02f0001b)

typedef struct {
    void *context;
    /* Must execute original SettingsData.get_Data using the live session. */
    int (*settings)(void *,unsigned char **);
} CupStartTitleSource;

/* Both entries are emitted only after raw original CLR validation. The
 * factory follows the allocation/capture order in startup's PC4 body,
 * before its genuine Unity StartCoroutine call. */
int cup_start_title_factory(unsigned char **,unsigned char **,unsigned char **);
int cup_start_title_move_original(void *,unsigned char *,uint32_t *,unsigned char **);
typedef struct {
    void *context;
    CupStartTitleSource source;
    /* Actual IEnumerator StartCoroutine: run the first child MoveNext
     * synchronously and return the handle for that exact live child. */
    int (*start_child)(void *,unsigned char *,unsigned char *,
                       CupFirstStartMove,void *,unsigned char **);
    CupFirstStartContinuation later; /* Original state 6 and beyond. */
} CupStartTitleParent;

int cup_start_title_move_parent(void *,unsigned char *,uint32_t *,unsigned char **);
/* Single live coroutine for the authenticated opening title check. Bind
 * before starting the parent, use its callbacks for Parent.start_child and
 * cup_first_start_poll_handoff, and keep it alive through the handoff. */
typedef struct {
    CupFirstStart *parent;
    unsigned char *receiver,*iterator,*handle;
    CupFirstStartMove move;
    void *context;
    uint32_t generation,frame;
    uint8_t busy,done,failed;
} CupStartTitleCoroutine;

int cup_start_title_coroutine_bind(CupStartTitleCoroutine *,CupFirstStart *,CupFirstStartMove);
int cup_start_title_coroutine_start(void *,unsigned char *,unsigned char *,
                                    CupFirstStartMove,void *,unsigned char **);
int cup_start_title_coroutine_poll(void *,uint32_t,const unsigned char *,uint32_t *);
#endif
