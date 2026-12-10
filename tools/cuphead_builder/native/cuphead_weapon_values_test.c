#include "cuphead_weapon_values.h"
#include "cuphead_object_arena.h"

#define CHECK(p) do { if (!(p)) return __LINE__; } while (0)

static _Alignas(8) unsigned char arena[512],later[512],tiny[32];
/* Arbitrary fixture bits, not the original weapon constants. */
static uint32_t words[CUP_WEAPON_VALUES_COUNT]={
    0,1,1,3,4,5,6,7,8,9,10,11,11,13,14,15,16,17,18,19,
    0x7fffffffu,0x80000001u,0xfffffffeu,0xffffffffu
};

int main(void)
{
    CupWeaponValuesABI abi={0,CUP_WEAPON_TYPE_TOKEN,8,CUP_WEAPON_VALUES_COUNT,words};
    CHECK(!cup_u_bind_weapon_values(&abi) && !cup_u_clone_weapon_values());
    CHECK(cup_rt_bind_arena(tiny,sizeof tiny));
    abi.generation=cup_rt_generation();
    CHECK(cup_u_bind_weapon_values(&abi) && !cup_u_clone_weapon_values() && !cup_rt_allocation_checkpoint());
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    CHECK(!cup_u_bind_weapon_values(&abi) && !cup_u_clone_weapon_values());
    abi.generation=cup_rt_generation();
    abi.enum_type=0x02000358u;
    CHECK(!cup_u_bind_weapon_values(&abi));
    abi.enum_type=CUP_WEAPON_TYPE_TOKEN;
    abi.element_cli_type=9;
    CHECK(!cup_u_bind_weapon_values(&abi));
    abi.element_cli_type=8;
    --abi.count;
    CHECK(!cup_u_bind_weapon_values(&abi));
    ++abi.count;
    words[1]=0xfffffffdu;
    CHECK(!cup_u_bind_weapon_values(&abi) && !cup_u_clone_weapon_values());
    words[1]=1;
    CHECK(cup_u_bind_weapon_values(&abi) && !cup_u_bind_weapon_values(&abi));
    words[0]=0x1234; /* Published receipt is not a borrowed view. */
    unsigned char *a=cup_u_clone_weapon_values(),*b=cup_u_clone_weapon_values();
    CHECK(a && b && a!=b);
    uint32_t value;
    CHECK(cup_u_weapon_values_length(a,&value) && value==CUP_WEAPON_VALUES_COUNT);
    CHECK(cup_u_weapon_values_length(b,&value) && value==CUP_WEAPON_VALUES_COUNT);
    for (uint32_t i=0;i<CUP_WEAPON_VALUES_COUNT;++i) {
        CHECK(cup_u_weapon_values_element(a,i,&value) && value==(i ? words[i] : 0));
        CHECK(cup_u_weapon_values_element(b,i,&value) && value==(i ? words[i] : 0));
    }
    unsigned char *element=cup_rt_array_element(a,CUP_WEAPON_VALUES_ARRAY_TAG,1);
    CHECK(element);
    element[0]=0x82;
    CHECK(cup_u_weapon_values_element(a,1,&value) && value==0x82);
    CHECK(cup_u_weapon_values_element(b,1,&value) && value==1);
    CHECK(!cup_u_weapon_values_element(b,UINT32_MAX,&value) && value==1);
    unsigned char *wrong=cup_rt_new_array(0x02e0000du,24,4);
    unsigned char *short_array=cup_rt_new_array(CUP_WEAPON_VALUES_ARRAY_TAG,2,4);
    CHECK(wrong && short_array && !cup_u_weapon_values_length(wrong,&value));
    CHECK(!cup_u_weapon_values_length(short_array,&value) && value==1);
    b[4]=8;
    CHECK(!cup_u_weapon_values_element(b,0,&value) && value==1);
    CHECK(cup_rt_bind_arena(later,sizeof later));
    CHECK(!cup_u_weapon_values_length(a,&value) && !cup_u_clone_weapon_values());
    return 0;
}
