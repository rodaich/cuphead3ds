#include "cuphead_clock_action_list.h"
#include "cuphead_object_arena.h"

enum { COUNT=0, ARRAY=4, AUTO=8, BYTES=12, INITIAL=200, MAX_CAPACITY=12800 };

static uint32_t word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static void put(unsigned char *p,uint32_t v)
{
    for (uint32_t i=0;i<4;++i) p[i]=(unsigned char)(v>>(8u*i));
}
static int valid_action(const unsigned char *p)
{
    return !p || cup_rt_typeof(p)==CUP_CLOCK_ACTION;
}
static int state(unsigned char *list,unsigned char **array,uint32_t *n,uint32_t *capacity)
{
    if (!cup_rt_matches_payload(list,CUP_CLOCK_ACTION_LIST,BYTES) || list[AUTO]!=1) return 0;
    *array=(unsigned char *)(uintptr_t)word(list+ARRAY);
    *n=word(list+COUNT);
    return cup_rt_read_mapped_array_count(*array,CUP_CLOCK_ACTION_ARRAY,4,0,capacity) &&
        *capacity>=INITIAL && *capacity<=MAX_CAPACITY && *n<=*capacity;
}
static unsigned char *slot(unsigned char *array,uint32_t i)
{
    return cup_rt_checked_mapped_element(array,CUP_CLOCK_ACTION_ARRAY,i,4,0);
}
static int read(unsigned char *array,uint32_t i,unsigned char **action)
{
    const unsigned char *p=slot(array,i);
    if (!p) return 0;
    *action=(unsigned char *)(uintptr_t)word(p);
    return valid_action(*action);
}

unsigned char *cup_clock_action_list_new(void)
{
    unsigned char *list=cup_rt_new(CUP_CLOCK_ACTION_LIST,BYTES);
    unsigned char *array=list ? cup_rt_new_mapped_array(CUP_CLOCK_ACTION_ARRAY,INITIAL,4,0) : 0;
    if (!array || !cup_rt_store_ref(list+ARRAY,array,CUP_CLOCK_ACTION_ARRAY)) return 0;
    list[AUTO]=1;
    put(list+COUNT,0);
    return list;
}

int cup_clock_action_list_add(unsigned char *list,unsigned char *action)
{
    unsigned char *array=0;
    uint32_t n=0,capacity=0;
    if (!valid_action(action) || !state(list,&array,&n,&capacity)) return 0;
    if (n==capacity) {
        if (capacity>MAX_CAPACITY/2u) return 0;
        unsigned char *bigger=cup_rt_new_mapped_array(CUP_CLOCK_ACTION_ARRAY,capacity*2u,4,0);
        if (!bigger) return 0;
        for (uint32_t i=0;i<capacity;++i) {
            unsigned char *entry=0;
            if (!read(array,i,&entry) || !cup_rt_store_ref(slot(bigger,i),entry,CUP_CLOCK_ACTION)) return 0;
        }
        if (!cup_rt_store_ref(list+ARRAY,bigger,CUP_CLOCK_ACTION_ARRAY)) return 0;
        array=bigger;
    }
    if (!cup_rt_store_ref(slot(array,n),action,CUP_CLOCK_ACTION)) return 0;
    put(list+COUNT,n+1u);
    return 1;
}

int cup_clock_action_list_remove(unsigned char *list,unsigned char *value,
    CupClockActionEquality eq,void *opaque)
{
    unsigned char *array=0;
    uint32_t n=0,capacity=0;
    const uint32_t g=cup_rt_generation();
    if (!valid_action(value) || !eq || !state(list,&array,&n,&capacity)) return 0;
    for (uint32_t i=0;i<n;++i) {
        unsigned char *entry=0,*check=0;
        int same=0;
        if (!read(array,i,&entry)) return 0;
        if (entry==value) same=1;
        else if (entry && value) {
            /* Delegate.op_Equality is a read-only operation, not a callback
             * that may change the list while Remove is searching. */
            unsigned char *now=0;
            uint32_t count=0,cap=0;
            if (eq(opaque,entry,value,&same)!=1 || (same!=0 && same!=1) ||
                g!=cup_rt_generation() || !state(list,&now,&count,&cap) || now!=array || count!=n ||
                !read(array,i,&check) || check!=entry) return 0;
        }
        if (!same) continue;
        unsigned char *tail=0;
        /* Original swaps the tail into the removed slot; it does not clear
         * the old tail unless the list held only a single entry. */
        if ((n>1u && !read(array,n-1u,&tail)) ||
            !cup_rt_store_ref(slot(array,i),tail,CUP_CLOCK_ACTION)) return 0;
        put(list+COUNT,n-1u);
        return 1;
    }
    return 1;
}

int cup_clock_action_list_call(void *data,unsigned char *list)
{
    const CupClockActionDispatch *d=data;
    const uint32_t g=cup_rt_generation();
    if (!d || !d->invoke || !d->log_error) return 0;
    for (uint32_t i=0;;++i) {
        unsigned char *array=0,*action=0,*caught=0;
        uint32_t n=0,capacity=0;
        if (g!=cup_rt_generation() || !state(list,&array,&n,&capacity)) return 0;
        if (i>=n) return 1;
        if (!read(array,i,&action)) return 0;
        if (!action) continue;
        const int done=d->invoke(d->context,action,&caught);
        if (g!=cup_rt_generation()) return 0;
        if (done==1 && !caught) continue;
        if (done!=2 || !cup_rt_typeof(caught) || d->log_error(d->context,caught)!=1) return 0;
    }
}
