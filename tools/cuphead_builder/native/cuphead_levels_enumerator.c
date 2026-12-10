#include "cuphead_levels_enumerator.h"
#include "cuphead_object_arena.h"
#include "cuphead_arena_fresh_internal.h"

enum { ITEMS = 0, POSITION = 4, LENGTH = 8, CURSOR_BYTES = 12, ARRAY_HEADER = 8 };

static uint32_t word(const unsigned char *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}

static void put(unsigned char *p, uint32_t bits)
{
    for (unsigned i=0; i<4; ++i)
        p[i]=(unsigned char)(bits >> (i*8));
}

static int length_of(const unsigned char *array, uint32_t *length)
{
    uint32_t size;
    if (!cup_rt_read_payload_size(array,CUP_LEVELS_ARRAY_TAG,&size) ||
        size<ARRAY_HEADER || word(array+4)!=4)
        return 0;
    uint32_t n=word(array);
    if (n>INT32_MAX || n>(UINT32_MAX-ARRAY_HEADER)/4u || size!=ARRAY_HEADER+n*4u)
        return 0;
    *length=n;
    return 1;
}

static unsigned char *read_cursor(const unsigned char *cursor, uint32_t *position, uint32_t *length)
{
    uint32_t size, n;
    if (!cup_rt_read_payload_size(cursor,CUP_LEVELS_ENUMERATOR_TAG,&size) || size!=CURSOR_BYTES)
        return 0;
    unsigned char *array=(unsigned char *)(uintptr_t)word(cursor+ITEMS);
    uint32_t pos=word(cursor+POSITION);
    if (!length_of(array,&n) || n!=word(cursor+LENGTH) || (pos!=UINT32_MAX && pos>n))
        return 0;
    *position=pos;
    *length=n;
    return array;
}

typedef struct {
    unsigned char *array, *cursor;
    uint32_t length;
} Create;

static int publish(unsigned char *const *fresh, uint32_t count, void *ctx)
{
    Create *c=ctx;
    if (count!=1 || !cup_rt_store_ref(fresh[0]+ITEMS,c->array,CUP_LEVELS_ARRAY_TAG))
        return 0;
    put(fresh[0]+POSITION,UINT32_MAX);
    put(fresh[0]+LENGTH,c->length);
    c->cursor=fresh[0];
    return 1;
}

unsigned char *cup_levels_enumerator_create(unsigned char *levels)
{
    uint32_t length;
    if ((uintptr_t)levels>UINT32_MAX || !length_of(levels,&length))
        return 0;
    CupArenaFreshSpec spec={CUP_LEVELS_ENUMERATOR_TAG,CURSOR_BYTES};
    Create c={levels,0,length};
    return cup_rt_publish_fresh_batch(cup_rt_generation(),&spec,1,publish,&c) ? c.cursor : 0;
}

enum CupLevelsCursorStep cup_levels_enumerator_move_next(unsigned char *cursor)
{
    uint32_t pos, n;
    if (!read_cursor(cursor,&pos,&n))
        return CUP_LEVELS_CURSOR_INVALID;
    if (pos==n)
        return CUP_LEVELS_CURSOR_DONE;
    ++pos; /* -1 wraps to 0; never advance past n (the Mono DONE state). */
    put(cursor+POSITION,pos);
    return pos<n ? CUP_LEVELS_CURSOR_ADVANCED : CUP_LEVELS_CURSOR_DONE;
}

int cup_levels_enumerator_current_bits(const unsigned char *cursor, uint32_t *bits)
{
    uint32_t pos, n;
    if (!bits)
        return 0;
    unsigned char *array=read_cursor(cursor,&pos,&n);
    if (!array || pos>=n)
        return 0;
    const unsigned char *element=cup_rt_array_element(array,CUP_LEVELS_ARRAY_TAG,pos);
    if (!element)
        return 0;
    *bits=word(element);
    return 1;
}
