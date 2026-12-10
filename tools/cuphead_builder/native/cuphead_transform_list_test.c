#include "cuphead_transform_list.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

#define CHECK(x) do {if (!(x)) return __LINE__;} while (0)
static _Alignas(8) unsigned char arena[512];

int main(void)
{
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *go2=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *t=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *u=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    CHECK(go && go2 && t && u && cup_u_register(go,go) && cup_u_register(go2,go2)
          && cup_u_register(t,go) && cup_u_register(u,go2));
    CupRefList list={0};
    unsigned char *slots[2]={0};
    uint32_t found=9;
    CHECK(cup_ref_list_bind(&list,slots,2) && cup_ref_list_add(&list,t));
    CHECK(cup_transform_list_contains(&list,0,&found) && found==0);
    CHECK(cup_transform_list_contains(&list,t,&found) && found==1);
    CHECK(cup_transform_list_contains(&list,u,&found) && found==0);
    CHECK(cup_u_finalize_destroy(t) && cup_u_finalize_destroy(u));
    CHECK(cup_transform_list_contains(&list,0,&found) && found==1 && !cup_ref_list_contains(&list,0));
    CHECK(cup_transform_list_contains(&list,t,&found) && found==1);
    CHECK(cup_transform_list_contains(&list,u,&found) && found==0);
    CHECK(cup_ref_list_bind(&list,slots,2) && cup_ref_list_add(&list,0));
    CHECK(cup_transform_list_contains(&list,t,&found) && found==0 && cup_u_equal(0,t));
    CHECK(cup_transform_list_contains(&list,0,&found) && found==1);
    found=9;
    CHECK(!cup_transform_list_contains(&list,go,&found) && found==9);
    CHECK(cup_ref_list_add(&list,go));
    CHECK(!cup_transform_list_contains(&list,t,&found) && found==9);
    CHECK(!cup_transform_default_equals(go,0,&found) && found==9);
    return 0;
}
