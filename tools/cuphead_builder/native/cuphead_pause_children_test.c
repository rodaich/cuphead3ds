#include "cuphead_object_arena.h"
#include "cuphead_pause_children.h"
#include "cuphead_pause_state.h"
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
static _Alignas(8) unsigned char storage[1024], tiny[32], fresh[512];
extern void cup_aot_06003aed(void);
extern void cup_aot_06003ae7(unsigned char *);
extern void cup_aot_06003ae6(void);

static int accepts(uint32_t tag)
{
    return tag==0x02000a1du || tag==0x020009d2u;
}
int main(void)
{
    uint32_t pause=7;
    CupPauseChildrenState list;
    CHECK(!cup_u_pause_children_state(&list) && !cup_u_pause_state_read(&pause) && pause==7);
    CHECK(cup_rt_bind_arena(tiny,sizeof tiny));
    const uint32_t base=cup_rt_allocation_checkpoint();
    CHECK(!cup_u_pause_children_ensure() && cup_rt_allocation_checkpoint()==base &&
          !cup_u_pause_children_state(&list) && !cup_u_pause_state_read(&pause) && pause==7);
    CHECK(cup_rt_bind_arena(storage,sizeof storage));
    unsigned char *child=cup_rt_new(0x02000a1du,4);
    unsigned char *other=cup_rt_new(0x020009d2u,4);
    unsigned char *wrong=cup_rt_new(0x02000a00u,4);
    CHECK(child && other && wrong && !cup_u_pause_state_read(&pause));
    const unsigned char *before=0;
    cup_aot_06003aed();
    CHECK(cup_u_pause_children_state(&list) && list.list && list.items && !list.count && !list.capacity &&
          !list.version && cup_u_pause_state_read(&pause) && pause==0);
    unsigned char *const exact=list.list, *const empty=list.items;
    CHECK(cup_u_pause_state_write(0x2109c9,1));
    cup_aot_06003aed();
    CHECK(cup_u_pause_state_read(&pause) && pause==1 &&
          cup_u_pause_children_state(&list) && list.list==exact && list.items==empty);
    CHECK(!cup_u_pause_children_append(wrong,accepts));
    cup_aot_06003ae7(child);
    CHECK(cup_u_pause_children_state(&list) && list.list==exact && list.items!=empty &&
          list.count==1 && list.capacity==4 && list.version==1);
    before=list.items;
    cup_aot_06003ae7(0);
    cup_aot_06003ae7(child);
    cup_aot_06003ae7(other);
    cup_aot_06003ae7(child);
    CHECK(cup_u_pause_children_state(&list) && list.list==exact && list.items!=before &&
          list.count==5 && list.version==5 && list.capacity==8 && cup_u_pause_state_read(&pause) && pause==1);
    unsigned char *ordered[]={child,0,child,other,child},*read=wrong;
    for (unsigned i=0;i<5;++i)
        CHECK(cup_u_pause_children_get(i,&read) && read==ordered[i]);
    CHECK(!cup_u_pause_children_get(5,&read) && read==child);
    cup_aot_06003ae6();
    CHECK(cup_u_pause_state_read(&pause) && pause==0 &&
          cup_u_pause_children_state(&list) && list.list==exact && list.count==5);
    CHECK(cup_rt_bind_arena(fresh,sizeof fresh) && !cup_u_pause_children_state(&list));
    // First static storage access by the original AddChild runs its .cctor.
    cup_aot_06003ae7(0);
    CHECK(cup_u_pause_children_state(&list) && list.list!=exact && list.count==1 &&
          cup_u_pause_children_get(0,&read) && !read);
    return 0;
}
