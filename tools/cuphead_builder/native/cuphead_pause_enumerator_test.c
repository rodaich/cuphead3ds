#include "cuphead_object_arena.h"
#include "cuphead_pause_children.h"
#include "cuphead_pause_enumerator.h"
#include "cuphead_pause_unpause_region.h"
#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
static _Alignas(8) unsigned char arena[1024];

static int accepts(uint32_t tag)
{
    return tag==0x02000a1du || tag==0x020009d2u;
}
typedef struct {
    unsigned char *first,*second,*raised;
    unsigned calls,mode;
    CupPauseRegionFault fault;
} Script;
static CupPauseRegionResult script_dispatch(void *context,unsigned char *child,unsigned char **thrown)
{
    Script *s=context;
    if (child!=(s->calls==0?s->first:s->second))
        return CUP_PAUSE_REGION_INVALID;
    ++s->calls;
    if (s->mode==1) {
        *thrown=s->raised;
        return CUP_PAUSE_REGION_THROWN;
    }
    if (s->mode==2 && !cup_u_pause_children_append(s->first,accepts))
        return CUP_PAUSE_REGION_INVALID;
    return CUP_PAUSE_REGION_OK;
}
static unsigned char *script_exception(void *context,CupPauseRegionFault fault)
{
    Script *s=context;
    s->fault=fault;
    return s->raised;
}
static int protected_region(void)
{
    CHECK(cup_rt_bind_arena(arena,sizeof arena) && cup_u_pause_children_ensure());
    uint32_t generation=cup_rt_generation();
    Script s={cup_rt_new(0x02000a1du,4),cup_rt_new(0x020009d2u,4),cup_rt_new(0x02000024u,4),0,0,0};
    CHECK(s.first && s.second && s.raised);
    CHECK(cup_u_pause_children_append(s.first,accepts) && cup_u_pause_children_append(s.second,accepts));
    CupPauseUnpauseRegionServices services={&s,script_dispatch,script_exception};
    CupPauseChildEnumerator cursor;
    unsigned char *thrown=s.raised;
    CHECK(cup_u_pause_enumerator_create(generation,&cursor));
    CHECK(cup_u_pause_unpause_region(generation,&cursor,&services,&thrown)==CUP_PAUSE_REGION_OK &&
          !cursor.list_ref && cursor.next==UINT32_MAX && s.calls==2 && !thrown);
    s.calls=0;
    s.mode=1;
    CHECK(cup_u_pause_enumerator_create(generation,&cursor));
    CHECK(cup_u_pause_unpause_region(generation,&cursor,&services,&thrown)==CUP_PAUSE_REGION_THROWN &&
          !cursor.list_ref && cursor.next==1 && s.calls==1 && thrown==s.raised && !s.fault);
    s.calls=0;
    s.mode=2;
    CHECK(cup_u_pause_enumerator_create(generation,&cursor));
    CHECK(cup_u_pause_unpause_region(generation,&cursor,&services,&thrown)==CUP_PAUSE_REGION_THROWN &&
          !cursor.list_ref && cursor.next==1 && s.calls==1 && thrown==s.raised &&
          s.fault==CUP_PAUSE_REGION_INVALIDATED);
    CHECK(cup_rt_bind_arena(arena,sizeof arena) && cup_u_pause_children_ensure());
    generation=cup_rt_generation();
    s.raised=cup_rt_new(0x02000024u,4);
    s.calls=0;
    s.fault=0;
    CHECK(s.raised && cup_u_pause_children_append(0,accepts) && cup_u_pause_enumerator_create(generation,&cursor));
    CHECK(cup_u_pause_unpause_region(generation,&cursor,&services,&thrown)==CUP_PAUSE_REGION_THROWN &&
          !cursor.list_ref && cursor.next==1 && !s.calls && thrown==s.raised &&
          s.fault==CUP_PAUSE_REGION_NULL_RECEIVER);
    CHECK(cup_u_pause_unpause_region(generation,&cursor,&services,&thrown)==CUP_PAUSE_REGION_THROWN &&
          !cursor.list_ref && thrown==s.raised && s.fault==CUP_PAUSE_REGION_DISPOSED);
    return 0;
}
int main(void)
{
    CupPauseChildEnumerator cursor={7,7,7,7};
    uint32_t has=9;
    CHECK(!cup_u_pause_enumerator_create(0,&cursor) && cursor.list_ref==7);
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    uint32_t g=cup_rt_generation();
    CHECK(!cup_u_pause_enumerator_create(g,&cursor) && cursor.list_ref==7);
    CHECK(cup_u_pause_children_ensure());
    CHECK(cup_u_pause_enumerator_create(g,&cursor) && cursor.list_ref!=0 &&
          cursor.next==0 && cursor.version==0 && cursor.current_ref==0);
    CHECK(cup_u_pause_enumerator_move_next(g,&cursor,&has)==CUP_PAUSE_ENUM_OK && !has &&
          cursor.next==UINT32_MAX && !cursor.current_ref);
    unsigned char *first=cup_rt_new(0x02000a1du,4), *second=cup_rt_new(0x020009d2u,4);
    CHECK(first && second && cup_u_pause_children_append(first,accepts) &&
          cup_u_pause_children_append(0,accepts) && cup_u_pause_children_append(second,accepts));
    has=9;
    CHECK(cup_u_pause_enumerator_move_next(g,&cursor,&has)==CUP_PAUSE_ENUM_VERSION_CHANGED &&
          has==9 && cursor.next==UINT32_MAX && cursor.version==0);
    CHECK(cup_u_pause_enumerator_create(g,&cursor) && cursor.version==3);
    CupPauseChildEnumerator copy=cursor;
    unsigned char *got=first;
    CHECK(cup_u_pause_enumerator_current(g,&cursor,&got) && !got);
    unsigned char *sequence[]={first,0,second};
    for (unsigned i=0;i<3;++i) {
        CHECK(cup_u_pause_enumerator_move_next(g,&cursor,&has)==CUP_PAUSE_ENUM_OK && has==1 &&
              cup_u_pause_enumerator_current(g,&cursor,&got) && got==sequence[i]);
    }
    CHECK(copy.next==0 && copy.current_ref==0 &&
          cup_u_pause_enumerator_move_next(g,&copy,&has)==CUP_PAUSE_ENUM_OK && has==1 &&
          cup_u_pause_enumerator_current(g,&copy,&got) && got==first);
    CHECK(cup_u_pause_enumerator_move_next(g,&cursor,&has)==CUP_PAUSE_ENUM_OK && !has &&
          cursor.next==UINT32_MAX && cup_u_pause_enumerator_current(g,&cursor,&got) && got==second);
    CHECK(cup_u_pause_enumerator_move_next(g,&cursor,&has)==CUP_PAUSE_ENUM_OK && !has &&
          cup_u_pause_enumerator_current(g,&cursor,&got) && got==second);
    CHECK(cup_u_pause_children_append(first,accepts) &&
          cup_u_pause_children_append(second,accepts)); /* Growth 4→8. */
    has=7;
    CHECK(cup_u_pause_enumerator_move_next(g,&copy,&has)==CUP_PAUSE_ENUM_VERSION_CHANGED && has==7 &&
          copy.next==1 && copy.version==3 && cup_u_pause_enumerator_current(g,&copy,&got) && got==first);
    CHECK(cup_u_pause_enumerator_dispose(g,&copy) && !copy.list_ref &&
          copy.next==1 && copy.version==3 && copy.current_ref==(uint32_t)(uintptr_t)first &&
          cup_u_pause_enumerator_move_next(g,&copy,&has)==CUP_PAUSE_ENUM_DISPOSED && has==7 &&
          cup_u_pause_enumerator_current(g,&copy,&got) && got==first);
    CHECK(cup_u_pause_enumerator_dispose(g,&copy) && !copy.list_ref);
    CHECK(cup_rt_bind_arena(arena,sizeof arena) && cup_u_pause_children_ensure());
    got=(unsigned char *)1;
    CHECK(cup_u_pause_enumerator_move_next(g,&cursor,&has)==CUP_PAUSE_ENUM_INVALID && has==7 &&
          !cup_u_pause_enumerator_current(g,&cursor,&got) && got==(unsigned char *)1);
    return protected_region();
}
