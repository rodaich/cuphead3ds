#include "cuphead_boot_resource.h"
#include "cuphead_boot_statics.h"
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

#define CHECK(x) do { if (!(x)) return __LINE__; } while (0)
#define BOOT_TYPE 0x020003edu
static _Alignas(8) unsigned char arena[4096],next[4096];
static unsigned calls;
static uint32_t generation,mode;
static unsigned char *expected_asset,*original_key;

static int clone(void *context,unsigned char *asset,unsigned char **output)
{
    if (context!=&calls || asset!=expected_asset) return 0;
    ++calls;
    unsigned char *reentry=0;
    if (cup_u_boot_resource_load(original_key,&reentry) ||
        cup_u_boot_resource_instantiate(asset,&reentry)) return 0;
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *tr=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *cup=cup_rt_new(BOOT_TYPE,4);
    if (!go || !tr || !cup || !cup_u_register(go,go) || !cup_u_register(tr,go) || !cup_u_register(cup,go) ||
        !cup_u_publish_transform_parent(tr,0,CUP_NATIVE_TRANSFORM)) return 0;
    const CupSceneMembershipComponent rows[]={{tr,tr,0},{cup,tr,0}};
    if (!cup_u_scene_membership_admit(generation,tr,rows,2) || !cup_u_boot_store_current(cup))
        return 0;
    /* This fixture provides test state, not the original managed Awake.
     * The integration API must refuse a provider that forgot this step. */
    if (mode && !cup_u_scene_membership_mark_persistent(generation,go)) return 0;
    *output=cup;
    return 1;
}

static int prepare(unsigned char *storage,uint32_t length)
{
    static const uint16_t key[]={97,98};
    if (!cup_rt_bind_arena(storage,length)) return 0;
    generation=cup_rt_generation();
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    expected_asset=cup_rt_new(BOOT_TYPE,4);
    original_key=cup_rt_intern_string(key,2);
    return original_key && owner && expected_asset && cup_u_register(owner,owner) &&
           cup_u_register(expected_asset,owner) && cup_u_scene_membership_open(generation,0,0) &&
           !cup_u_bind_boot_resource(generation,original_key,owner,clone,&calls) &&
           cup_u_bind_boot_resource(generation,original_key,expected_asset,clone,&calls);
}

int main(void)
{
    CHECK(prepare(arena,sizeof arena));
    unsigned char *value=0;
    CHECK(cup_u_boot_resource_load(original_key,&value) && value==expected_asset &&
          !cup_u_boot_resource_load(0,&value) && value==expected_asset &&
          !cup_u_boot_resource_instantiate(0,&value) && !calls);
    CHECK(!cup_u_boot_resource_instantiate(value,&value) && value==expected_asset && calls==1 &&
          !cup_u_boot_resource_instantiate(value,&value) && calls==1 &&
          !cup_u_boot_resource_load(original_key,&value));
    CHECK(prepare(next,sizeof next));
    mode=1;
    unsigned char *owner=0,*current=0;
    CHECK(cup_u_boot_resource_load(original_key,&value) && value==expected_asset &&
          cup_u_boot_resource_instantiate(value,&value) && value!=expected_asset && calls==2 &&
          cup_rt_typeof(value)==BOOT_TYPE && cup_u_boot_read_current(&current) && value==current &&
          cup_u_read_component_gameobject(value,&owner) &&
          cup_u_scene_membership_is_persistent(generation,owner));
    return 0;
}
