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
    CHECK(cup_rt_bind_arena(one,sizeof(one)));
    uint32_t generation=cup_rt_generation();
    const enum CupProgressRefKind kind=CUP_BOOT_NOISE_SOURCE_LIST;
    unsigned char *source=cup_rt_new(0x020003cbu,12),*group=cup_rt_new(0x020003cau,28),*got=0;
    CHECK(source && group);
    unsigned char *values[]={source,0,source};
    CupBootObservedListState state={3,5,UINT32_MAX,0};
    spent=cup_rt_allocation_checkpoint();
    CHECK(!cup_boot_noise_import_list(CUP_PROGRESS_LEVEL_COINS,generation,&state,values));
    CHECK(!cup_boot_noise_import_list(CUP_BOOT_NOISE_SOUND_GROUP_LIST,generation,&state,values));
    CHECK(cup_rt_allocation_checkpoint()==spent);
    unsigned char *loaded=cup_boot_noise_import_list(kind,generation,&state,values);
    CHECK(loaded && cup_progress_ref_list_state(kind,loaded,&a));
    CHECK(a.size==3 && a.capacity==5 && a.version==UINT32_MAX);
    CHECK(cup_progress_ref_list_get(kind,loaded,2,&got) && got==source);
    CHECK(cup_progress_ref_list_get(kind,loaded,1,&got) && !got);
    CHECK(!cup_progress_ref_list_add(kind,loaded,group));
    CHECK(cup_progress_ref_list_add(kind,loaded,source));
    CHECK(cup_progress_ref_list_state(kind,loaded,&b));
    CHECK(b.size==4 && b.capacity==5 && b.version==0 && a.items==b.items);
    state.size=state.capacity=0;
    state.version=15;
    unsigned char *unique=cup_boot_noise_import_list(kind,generation,&state,0);
    state.use_mono_empty=1;
    unsigned char *shared=cup_boot_noise_import_list(kind,generation,&state,0);
    unsigned char *ctor=cup_progress_ref_list_create(kind);
    CHECK(unique && shared && ctor && cup_progress_ref_list_state(kind,unique,&a));
    CHECK(cup_progress_ref_list_state(kind,ctor,&b) && a.items!=b.items && !b.version);
    CHECK(cup_progress_ref_list_state(kind,shared,&a) && a.items==b.items && a.version==15);
    CHECK(cup_progress_ref_list_add(kind,unique,source));
    CHECK(cup_progress_ref_list_state(kind,unique,&b) && b.capacity==4 && b.version==16);
    CHECK(cup_rt_bind_arena(two,24));
    CHECK(!cup_boot_noise_import_list(kind,generation,&state,0));
    CHECK(!cup_boot_noise_import_list(kind,cup_rt_generation(),&state,0));
    CHECK(cup_rt_allocation_checkpoint()==0);
    CHECK(!cup_progress_ref_list_create((enum CupProgressRefKind)99));
    return 0;
}
