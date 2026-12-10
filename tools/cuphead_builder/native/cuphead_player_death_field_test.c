#include "cuphead_player_death_field.h"
#include "cuphead_player_death_delegate.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_object_arena.h"

#define CHECK(p) do { if (!(p)) return __LINE__; } while (0)
#define GROUND UINT32_C(0x02000a1d)
#define STATS UINT32_C(0x02000ad3)
#define FIELD UINT32_C(0x04004919)
#define OFFSET 12u
#ifdef CUP_TEST_LINK_AOT_DEATH
extern int cup_install_original_player_death_field(void);
extern void cup_aot_060042bd(unsigned char *,unsigned char *);
extern void cup_aot_060042be(unsigned char *,unsigned char *);
#endif
static _Alignas(8) unsigned char arena[768],replacement[768];
static unsigned count;
static void ground(unsigned char *receiver,uint32_t bits)
{
    if (receiver && bits==0x80000001u)
        ++count;
}
static void plane(unsigned char *p,uint32_t bits) { (void)p; (void)bits; }
static void arcade(unsigned char *p,uint32_t bits) { (void)p; (void)bits; }

int main(void)
{
    static const CupPlayerDeathFieldABI abi={STATS,FIELD,CUP_ON_PLAYER_DEATH_HANDLER_TAG,40u,OFFSET};
    static const CupPlayerDeathFieldABI bad={STATS,FIELD,CUP_ON_PLAYER_DEATH_HANDLER_TAG,40u,39u};
    static const CupPlayerDeathTarget targets[]={
        {GROUND,0x06000001u,ground},{0x02000a99u,0x06000002u,plane},{0x020009ddu,0x06000003u,arcade}
    };
    CHECK(!cup_player_death_bind_field(&abi));
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4),*gr=cup_rt_new(GROUND,4);
    unsigned char *stats=cup_rt_new(STATS,40),*other=cup_rt_new(STATS,40);
    unsigned char *fake=cup_rt_new(STATS,40),*short_stats=cup_rt_new(STATS,20);
    CHECK(go && gr && stats && other && fake && short_stats);
    CHECK(cup_u_register(go,go) && cup_u_register(gr,go) && cup_u_register(stats,go) &&
          cup_u_register(other,go) && cup_u_register(short_stats,go));
#ifdef CUP_TEST_LINK_AOT_DEATH
    CHECK(!cup_player_death_bind_field(&bad) && cup_install_original_player_death_field() &&
          !cup_install_original_player_death_field());
#else
    CHECK(!cup_player_death_bind_field(&bad) && cup_player_death_bind_field(&abi) &&
          !cup_player_death_bind_field(&abi));
#endif
    unsigned char *snapshot=go;
    CHECK(!cup_player_death_field_read(fake,&snapshot) && snapshot==go);
    CHECK(!cup_player_death_field_read(short_stats,&snapshot) && snapshot==go);
    CHECK(cup_player_death_field_read(stats,&snapshot) && !snapshot);
    CHECK(cup_player_death_bind_targets(targets,3));
    CupPlayerDeathBinding binding;
    CHECK(cup_player_death_resolve(gr,&binding));
    unsigned char *one=cup_player_death_delegate_new(gr,&binding),*same=cup_player_death_delegate_new(gr,&binding);
    CHECK(one && same && one!=same);
#ifdef CUP_TEST_LINK_AOT_DEATH
    cup_aot_060042bd(stats,one);
    cup_aot_060042bd(stats,same);
    CHECK(cup_player_death_field_read(stats,&snapshot) && snapshot!=one && snapshot!=same &&
          cup_player_death_delegate_invoke(snapshot,0x80000001u) && count==2);
    cup_aot_060042be(stats,same);
    CHECK(cup_player_death_field_read(stats,&snapshot) && snapshot==one);
    cup_aot_060042be(stats,one);
    CHECK(cup_player_death_field_read(stats,&snapshot) && !snapshot);
    count=0;
#endif

    stats[OFFSET-1]=0xa5; stats[OFFSET+4]=0x5a;
    CHECK(cup_player_death_field_add(stats,one) && cup_player_death_field_read(stats,&snapshot) &&
          snapshot==one && !other[OFFSET]);
    CHECK(stats[OFFSET-1]==0xa5 && stats[OFFSET+4]==0x5a);
    /* Separate delegate with same target/method is not the CAS comparand. */
    CHECK(cup_player_death_field_compare_exchange(stats,0,same,&snapshot) && snapshot==one &&
          cup_player_death_field_read(stats,&snapshot) && snapshot==one);
    CHECK(cup_player_death_field_compare_exchange(stats,same,one,&snapshot) && snapshot==one &&
          cup_player_death_field_read(stats,&snapshot) && snapshot==same);
    CHECK(cup_player_death_field_add(stats,one));
    CHECK(cup_player_death_field_read(stats,&snapshot) && snapshot!=one && snapshot!=same &&
          cup_player_death_delegate_invoke(snapshot,0x80000001u) && count==2);
    CHECK(cup_player_death_field_remove(stats,same) && cup_player_death_field_read(stats,&snapshot) && snapshot==same);
    CHECK(cup_player_death_field_remove(stats,one) && cup_player_death_field_read(stats,&snapshot) && !snapshot);
    CHECK(cup_rt_store_ref(stats+OFFSET,same,CUP_ON_PLAYER_DEATH_HANDLER_TAG) &&
          cup_player_death_field_read(stats,&snapshot) && snapshot==same);
    CHECK(cup_u_finalize_destroy(stats) && cup_player_death_field_read(stats,&snapshot) && snapshot==same);
    CHECK(cup_player_death_field_read(other,&snapshot) && !snapshot);
    /* Out-of-memory cannot replace the old delegate. */
    while(cup_rt_new(0x02000af0u,4)) {}
    CHECK(!cup_player_death_field_add(stats,one) && cup_player_death_field_read(stats,&snapshot) && snapshot==same);
    CHECK(cup_rt_bind_arena(replacement,sizeof replacement) && !cup_player_death_field_read(stats,&snapshot));
    CHECK(snapshot==same && cup_player_death_bind_field(&abi) && !cup_player_death_field_add(stats,one));
    return 0;
}
