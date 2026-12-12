#include "cuphead_progress_ref_list.h"
#include "cuphead_object_arena.h"

static _Alignas(8) unsigned char one[32768], two[32768];

#define CHECK(condition) do { if (!(condition)) return __LINE__; } while (0)

static void put(unsigned char *p,uint32_t bits)
{
    for (unsigned i=0; i<4; ++i)
        p[i]=(unsigned char)(bits >> (i*8));
}

int main(void)
{
    CHECK(cup_rt_bind_arena(one,40));
    CHECK(!cup_progress_ref_list_create(CUP_PROGRESS_LEVEL_DATA));
    CHECK(cup_rt_allocation_checkpoint()==0);
    CHECK(cup_rt_bind_arena(one,64));
    unsigned char *small=cup_progress_ref_list_create(CUP_PROGRESS_LEVEL_DATA);
    unsigned char *element=cup_rt_new(0x02000419u,8);
    CHECK(small && element);
    uint32_t spent=cup_rt_allocation_checkpoint();
    CHECK(!cup_progress_ref_list_add(CUP_PROGRESS_LEVEL_DATA,small,element));
    CHECK(cup_rt_allocation_checkpoint()==spent);
    CupProgressRefListState a,b;
    CHECK(cup_progress_ref_list_state(CUP_PROGRESS_LEVEL_DATA,small,&a));
    CHECK(a.size==0 && a.capacity==0 && a.version==0);

    CHECK(cup_rt_bind_arena(two,sizeof(two)));
    CHECK(!cup_progress_ref_list_state(CUP_PROGRESS_LEVEL_DATA,small,&a));
    static const uint32_t tags[]={0x02000413u,0x02000414u,0x02000415u,0x02000419u};
    unsigned char *previous_empty=0;
    for (unsigned i=0;i<4;++i) {
        enum CupProgressRefKind kind=(enum CupProgressRefKind)i;
        unsigned char *x=cup_progress_ref_list_create(kind);
        unsigned char *y=cup_progress_ref_list_create(kind);
        unsigned char *k=cup_rt_new(tags[i],24);
        unsigned char *k2=cup_rt_new(tags[i],24);
        unsigned char *wrong=cup_rt_new(tags[(i+1)%4],24);
        CHECK(x && y && x!=y && k && k2 && wrong);
        CHECK(cup_progress_ref_list_state(kind,x,&a) && cup_progress_ref_list_state(kind,y,&b));
        CHECK(a.items==b.items && a.items!=previous_empty && !a.capacity);
        previous_empty=a.items;
        CHECK(!cup_progress_ref_list_add(kind,x,wrong));
        CHECK(!cup_progress_ref_list_add((enum CupProgressRefKind)((i+1)%4),x,k));
        /* An aligned interior pointer with plausible type/size is not live. */
        put(k+0,tags[i]);
        put(k+4,4);
        CHECK(!cup_progress_ref_list_add(kind,x,k+8));

        for (unsigned j=0,phase=0;j<70;++j,phase=(phase==2 ? 0 : phase+1))
            CHECK(cup_progress_ref_list_add(kind,x,phase==0 ? k : phase==1 ? k2 : 0));
        CHECK(cup_progress_ref_list_state(kind,x,&a));
        CHECK(a.size==70 && a.version==70 && a.capacity==128);
        CHECK(cup_progress_ref_list_state(kind,y,&b));
        CHECK(!b.size && b.items==previous_empty && a.items!=b.items);
        for (unsigned j=0,phase=0;j<70;++j,phase=(phase==2 ? 0 : phase+1)) {
            unsigned char *got=wrong;
            CHECK(cup_progress_ref_list_get(kind,x,j,&got));
            CHECK(got==(phase==0 ? k : phase==1 ? k2 : 0));
        }
        unsigned char *untouched=wrong;
        CHECK(!cup_progress_ref_list_get(kind,x,70,&untouched) && untouched==wrong);

        /* Borrowing another list's backing is rejected before write. */
        put(y,(uint32_t)(uintptr_t)a.items);
        put(y+4,70); put(y+8,70);
        CHECK(!cup_progress_ref_list_add(kind,y,k));
        CHECK(!cup_progress_ref_list_get(kind,y,0,&untouched) && untouched==wrong);
        /* Corrupt an old exact backing at full capacity: failed growth
         * must roll back allocation and preserve the old list. */
        for (unsigned j=70;j<128;++j) CHECK(cup_progress_ref_list_add(kind,x,k));
        unsigned char *slot=cup_rt_array_reference_slot(a.items,CUP_PROGRESS_ARRAY_FIRST_TAG+i,0);
        CHECK(slot);
        put(slot,(uint32_t)(uintptr_t)wrong);
        spent=cup_rt_allocation_checkpoint();
        CHECK(!cup_progress_ref_list_add(kind,x,k));
        CHECK(cup_rt_allocation_checkpoint()==spent);
        CHECK(cup_progress_ref_list_state(kind,x,&b) && b.items==a.items &&
              b.size==128 && b.version==128 && b.capacity==128);
    }
    CHECK(!cup_progress_ref_list_create((enum CupProgressRefKind)99));
    return 0;
}
