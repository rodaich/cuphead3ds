#ifndef CUPHEAD_START_TITLE_H
#define CUPHEAD_START_TITLE_H
#include "cuphead_first_start.h"

#define CUP_START_TITLE_DATA UINT32_C(0x020009b3)
#define CUP_START_TITLE_OVERRIDE UINT32_C(0x020009ce)
#define CUP_START_TITLE_ITERATOR UINT32_C(0x02001567)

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
#endif
