#include "cuphead_curse_weapon_array.h"
#include "cuphead_object_arena.h"

#define CHECK(p) do { if (!(p)) return __LINE__; } while (0)

static _Alignas(8) unsigned char arena[128],later[128],tiny[32];
static uint32_t calls,mode;
/* Synthetic words including signed high bits; no original IDs. */
static const uint32_t words[CUP_CURSE_WEAPON_COUNT]={
    0,1,0x80000000u,0x7fffffffu,0xffffffffu,0xa0c0d005u,0x10000000u,8,0xf0440001u
};
static const CupCurseWeaponSourceABI abi={
    0x02000304u,0x06000887u,0x04001216u,0x0400576du,0x78823u,0x78828u
};

static int authored(void *ctx,CupCurseWeaponBlob *out)
{
    ++calls;
    unsigned char *prior=arena;
    if (ctx!=arena || cup_u_read_curse_weapon_array(&prior) || prior!=arena ||
        cup_u_publish_curse_weapon_array() || cup_u_bind_curse_weapon_source(&abi,authored,ctx))
        return 0;
    if (mode==1)
        return 0;
    out->generation=cup_rt_generation();
    out->class_init_completed=mode!=2;
    out->payload_bytes=mode==3 ? 35u : 36u;
    if (mode==4 && !cup_rt_bind_arena(later,sizeof later))
        return 0;
    for (uint32_t i=0;i<CUP_CURSE_WEAPON_COUNT;++i)
        for (uint32_t j=0;j<4;++j)
            out->little_endian[i*4+j]=(unsigned char)(words[i]>>(8u*j));
    return 1;
}

int main(void)
{
    unsigned char *published=arena;
    uint32_t value=17;
    CHECK(!cup_u_bind_curse_weapon_source(&abi,authored,arena));
    CHECK(!cup_u_publish_curse_weapon_array() && !calls);
    CHECK(cup_rt_bind_arena(tiny,sizeof tiny));
    CHECK(cup_u_bind_curse_weapon_source(&abi,authored,arena));
    CHECK(!cup_u_publish_curse_weapon_array() && calls==1 && !cup_rt_allocation_checkpoint());
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    static const CupCurseWeaponSourceABI foreign={0x02000a43u,0x06000887u,0x04001216u,0x0400576du,0x78823u,0x78828u};
    CHECK(!cup_u_bind_curse_weapon_source(&foreign,authored,arena));
    CHECK(cup_u_bind_curse_weapon_source(&abi,authored,arena));
    CHECK(!cup_u_bind_curse_weapon_source(&abi,authored,arena));
    CHECK(!cup_u_read_curse_weapon_array(&published) && published==arena && calls==1);
    for (mode=1;mode<=4;++mode) {
        CHECK(!cup_u_publish_curse_weapon_array() && calls==1+mode &&
              !cup_u_read_curse_weapon_array(&published) && published==arena &&
              !cup_rt_allocation_checkpoint());
    }
    CHECK(cup_u_bind_curse_weapon_source(&abi,authored,arena));
    mode=0;
    unsigned char *fake=cup_rt_new_array(CUP_CURSE_WEAPON_ARRAY_TAG,9,4);
    CHECK(fake && !cup_u_curse_weapon_array_length(fake,&value) && value==17);
    CHECK(cup_u_publish_curse_weapon_array() && !cup_u_publish_curse_weapon_array() && calls==6);
    CHECK(cup_u_read_curse_weapon_array(&published) && published!=fake);
    unsigned char *same=0;
    CHECK(cup_u_read_curse_weapon_array(&same) && same==published && calls==6);
    CHECK(cup_u_curse_weapon_array_length(published,&value) && value==9);
    for (uint32_t i=0;i<CUP_CURSE_WEAPON_COUNT;++i)
        CHECK(cup_u_curse_weapon_array_element(published,i,&value) && value==words[i]);
    CHECK(!cup_u_curse_weapon_array_element(published,UINT32_MAX,&value) && value==words[8]);
    CHECK(!cup_u_curse_weapon_array_element(fake,0,&value) && value==words[8]);
    published[4]=8;
    CHECK(!cup_u_read_curse_weapon_array(&same) && same==published);
    CHECK(!cup_u_curse_weapon_array_length(published,&value) && value==words[8]);
    CHECK(cup_rt_bind_arena(arena,sizeof arena) && !cup_u_curse_weapon_array_element(published,0,&value));
    CHECK(!cup_u_publish_curse_weapon_array() && calls==6);
    return 0;
}
