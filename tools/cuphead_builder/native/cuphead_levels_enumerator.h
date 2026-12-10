#ifndef CUPHEAD_LEVELS_ENUMERATOR_H
#define CUPHEAD_LEVELS_ENUMERATOR_H

#include <stdint.h>

#ifndef CUP_LEVELS_ARRAY_TAG
#define CUP_LEVELS_ARRAY_TAG UINT32_C(0x02e0000c)
#endif
#define CUP_LEVELS_ENUMERATOR_TAG UINT32_C(0x02b0000c)

enum CupLevelsCursorStep {
    CUP_LEVELS_CURSOR_INVALID = -1,
    CUP_LEVELS_CURSOR_DONE = 0,
    CUP_LEVELS_CURSOR_ADVANCED = 1
};

/* Accepts only an already authenticated native Levels[] in the current arena.
 * This does not call or emulate System.Enum.GetValues. The caller must prove
 * source array provenance, not infer it merely from an array header. */
unsigned char *cup_levels_enumerator_create(unsigned char *levels);
enum CupLevelsCursorStep cup_levels_enumerator_move_next(unsigned char *cursor);
/* Copies the exact underlying enum bits, not a System.Object box. Claims no
 * Mono GetValueImpl object identity, exception dispatch, or Dispose support.
 * The output stays unchanged before the first MoveNext, after exhaustion,
 * or for an invalid cursor. Arena rebinding invalidates saved handles. */
int cup_levels_enumerator_current_bits(const unsigned char *cursor, uint32_t *bits);

#endif
