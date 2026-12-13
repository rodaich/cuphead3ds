#ifndef CUPHEAD_BOOT_PLM_H
#define CUPHEAD_BOOT_PLM_H
#include <stdint.h>
#define CUP_DUMMY_PLM_TAG UINT32_C(0x02000adc)
/* Exact original startup path, main-thread only; no libctru events wired. */
int cup_aot_plm_init(void *context,unsigned char *manager);
#endif
