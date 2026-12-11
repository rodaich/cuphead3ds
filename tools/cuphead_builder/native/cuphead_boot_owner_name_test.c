#include "cuphead_boot_statics.h"
#include "cuphead_death_effect_name.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_name_internal.h"
#include "cuphead_unity_objects.h"

#define CHECK(q) do { if (!(q)) return __LINE__; } while (0)
static _Alignas(8) unsigned char arena[2048];

int main(void)
{
    static const uint16_t authored[]={'A','(','C','l','o','n','e',')',0xd800,'(','C','l','o','n','e',')'};
    static const uint16_t suffix[]={'(','C','l','o','n','e',')'};
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *original=cup_rt_intern_string(authored,16);
    unsigned char *needle=cup_rt_intern_string(suffix,7),*empty=cup_rt_intern_string(0,0);
    unsigned char *owner=cup_u_create_named_gameobject(original),*other=cup_u_create_named_gameobject(original);
    unsigned char *actor=cup_rt_new(0x020003edu,4);
    unsigned char *seen=0,*replacement=0;
    CHECK(owner && other && actor && cup_u_register(actor,owner));
    CHECK(!cup_u_read_boot_owner_name(owner,&seen) && !seen);
    CHECK(cup_u_boot_store_current(actor));
    CHECK(cup_u_read_boot_owner_name(owner,&seen) && seen==original);
    CHECK(!cup_u_read_boot_owner_name(other,&seen) && seen==original);
    CHECK(!cup_u_replace_death_effect_clone_suffix(seen,empty,empty,&replacement));
    CHECK(cup_u_replace_death_effect_clone_suffix(seen,needle,empty,&replacement));
    CHECK(!cup_u_set_boot_owner_name(other,replacement) &&
          cup_u_set_boot_owner_name(owner,replacement) &&
          cup_u_read_boot_owner_name(owner,&seen) && seen==replacement);
    uint32_t size=0; uint16_t lo=0,hi=0;
    const unsigned char *other_name=0;
    CHECK(cup_rt_string_length(seen,&size) && size==2 &&
          cup_rt_string_char_at(seen,0,&lo) && lo=='A' &&
          cup_rt_string_char_at(seen,1,&hi) && hi==0xd800 &&
          cup_u_read_named_gameobject(other,&other_name) && other_name==original);
    CHECK(cup_rt_bind_arena(arena,sizeof arena) && !cup_u_set_boot_owner_name(owner,replacement));
    return 0;
}
