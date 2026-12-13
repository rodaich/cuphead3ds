#ifndef CUPHEAD_START_FONTS_H
#define CUPHEAD_START_FONTS_H
#include "cuphead_start_title.h"
#define CUP_START_FONT_HANDLES UINT32_C(0x02d0001b)

typedef struct {
    void *context;
    /* Must run original FontLoader.Initialize. Its returned Coroutine[]
       contains the original load calls in the authentic enum order. */
    int (*initialize)(void *,unsigned char **);
    CupFirstStartContinuation later; /* The actual original PC8 and beyond. */
} CupStartFonts;

/* Authenticated, scene-owned game static. The guarded read returns original
   CLR null before the startup write in this generation. */
int cup_start_title_initial_data(unsigned char **);
int cup_start_fonts_move_parent(void *,unsigned char *,uint32_t *,unsigned char **);
#endif
