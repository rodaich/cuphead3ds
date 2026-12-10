#include "cuphead_weapon_dictionary.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
static _Alignas(8) unsigned char arena[1024], replacement[1024];
static int weapon(uint32_t tag) { return tag==0x02000a60u; }

int main(void)
{
    CHECK(!cup_u_new_weapon_dictionary() && cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *first=cup_u_new_weapon_dictionary(),*second=cup_u_new_weapon_dictionary();
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4),*w=cup_rt_new(0x02000a60u,4),
            *mismatch=cup_rt_new(0x02000a61u,4),*not_registered=cup_rt_new(0x02000a60u,4);
    CHECK(first && second && first!=second && owner && w && mismatch && not_registered);
    CHECK(cup_u_register(owner,owner) && cup_u_register(w,owner) && cup_u_register(mismatch,owner));
    unsigned char *out=arena;
    CHECK(!cup_u_weapon_dictionary_get(first,0xffffffffu,weapon,&out) && out==arena);
    CHECK(!cup_u_weapon_dictionary_set(first,0xffffffffu,weapon,mismatch));
    CHECK(!cup_u_weapon_dictionary_set(first,0xffffffffu,weapon,not_registered));
    CHECK(cup_u_weapon_dictionary_set(first,0xffffffffu,weapon,w));
    CHECK(!cup_u_weapon_dictionary_get(second,0xffffffffu,weapon,&out) && out==arena);
    CHECK(cup_u_finalize_destroy(w));
    CHECK(cup_u_weapon_dictionary_get(first,0xffffffffu,weapon,&out) && out==w);
    CHECK(cup_u_weapon_dictionary_set(first,0xffffffffu,weapon,0));
    CHECK(cup_u_weapon_dictionary_get(first,0xffffffffu,weapon,&out) && !out);
    for (uint32_t i=0;i<23;++i)
        CHECK(cup_u_weapon_dictionary_set(first,i,weapon,w));
    CHECK(!cup_u_weapon_dictionary_set(first,23u,weapon,w));
    CHECK(cup_u_weapon_dictionary_set(first,22u,weapon,0));
    CHECK(cup_rt_bind_arena(replacement,sizeof replacement));
    CHECK(!cup_u_weapon_dictionary_get(first,0xffffffffu,weapon,&out) && !out);
    return 0;
}
