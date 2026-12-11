#ifndef CUPHEAD_DLC_STATICS_H
#define CUPHEAD_DLC_STATICS_H
#include <stdint.h>

/* Original readonly System.String fields, all published by original .cctor. */
int cup_u_dlc_ensure(void (*cctor)(void));
int cup_u_dlc_store(uint32_t field,unsigned char *string);
int cup_u_dlc_finish(void);
int cup_u_dlc_read(uint32_t field,unsigned char **string);
#endif
