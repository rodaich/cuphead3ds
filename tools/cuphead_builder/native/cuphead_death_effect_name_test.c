#include "cuphead_death_effect_name.h"
#include "cuphead_death_effect_instantiate.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
static _Alignas(8) unsigned char arena[1024];
int main(void)
{
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    static const uint16_t clone[]={'(','C','l','o','n','e',')'};
    static const uint16_t authored[]={'(','C','l','o','n','e',')','A',0xd83d,0xde00,
                    '(','C','l','o','n','e',')','(','c','l','o','n','e',')','(','C','l','o','n','e',')'};
    static const uint16_t expected[]={'A',0xd83d,0xde00,'(','c','l','o','n','e',')'};
    unsigned char *name=cup_rt_intern_string(authored,sizeof authored/2),
        *pattern=cup_rt_intern_string(clone,sizeof clone/2),*empty=cup_rt_intern_string(0,0);
    CHECK(name && pattern && empty);
    unsigned char *owner=cup_u_create_named_gameobject(name);
    unsigned char *effect=cup_rt_new(CUP_DEATH_EFFECT_COMPONENT,12);
    CHECK(owner && effect && cup_u_register(effect,owner));
    unsigned char *got=0;
    CHECK(cup_u_read_death_effect_name(effect,&got) && got==name);
    CHECK(!cup_u_replace_death_effect_clone_suffix(got,empty,empty,&got) && got==name);
    CHECK(cup_u_replace_death_effect_clone_suffix(got,pattern,empty,&got) && got!=name);
    uint16_t units[sizeof expected/2];
    CHECK(cup_rt_copy_string_units(got,units,sizeof units/2));
    for (uint32_t i=0;i<sizeof units/2;i++) CHECK(units[i]==expected[i]);
    CHECK(cup_u_set_death_effect_name(effect,got));
    unsigned char *same=0;
    const unsigned char *actual=0;
    CHECK(cup_u_read_named_gameobject(owner,&actual) && actual==got);
    CHECK(cup_u_replace_death_effect_clone_suffix(got,pattern,empty,&same) && same==got);
    CHECK(cup_u_replace_death_effect_clone_suffix(pattern,pattern,empty,&same) && same==empty);
    CHECK(cup_u_finalize_destroy(effect));
    CHECK(!cup_u_set_death_effect_name(effect,empty));
    CHECK(!cup_u_read_death_effect_name(effect,&same) && same==empty);
    return 0;
}
