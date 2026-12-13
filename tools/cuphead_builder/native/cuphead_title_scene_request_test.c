#include "cuphead_title_scene_request.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_boot_statics.h"
#include "cuphead_managed_string.h"

static _Alignas(8) unsigned char arena[8192];
static CupTitleSceneRequest request;
static CupBootStartFlow flow;
static unsigned issued,activated,ready,replace_on_callback;
static unsigned char *persist_go,*title_go,*title_tr,*next_go,*next_tr;

static void put(unsigned char *p,uint32_t w)
{
    for (unsigned i=0;i<4u;++i) p[i]=(unsigned char)(w>>(8u*i));
}
static int order(const CupSceneComponentRow *rows,uint32_t n,uint32_t *slots,void *opaque)
{
    if (opaque!=&ready || (!rows && n) || (n && !slots)) return 0;
    for (uint32_t i=0;i<n;++i) slots[i]=i;
    return 1;
}
static int enqueue(void *context,uint32_t g,uint32_t index,uint32_t mode,uint32_t *handle)
{
    if (context!=&issued || g!=cup_rt_generation() || index!=1u || mode || ++issued!=1u) return 0;
    *handle=47u;
    return 1;
}
static int replace(uint32_t g)
{
    const CupSceneMembershipComponent next_row={next_tr,next_tr,0u};
    const CupSceneWorldRoot next_root={next_tr,&next_row,1u};
    return cup_u_finalize_destroy(title_tr) && cup_u_finalize_destroy(title_go) &&
        cup_u_scene_membership_replace_world(g,cup_u_scene_membership_world_revision(g),
                                             &next_root,1u,order,&ready);
}
static int done(void *context,uint32_t g,uint32_t handle)
{
    if (context!=&issued || g!=cup_rt_generation() || handle!=47u || !ready) return 0;
    if (cup_title_scene_request_finish(&request,handle) ||
        cup_title_scene_request_is_active(&request)) return 0;
    if (!cup_u_scene_membership_mark_persistent(g,persist_go) ||
        (replace_on_callback && !replace(g))) return 0;
    ++activated;
    return 1;
}
static int make_world(unsigned char **owner,unsigned char **transform)
{
    *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
    *transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4u);
    return *owner && *transform && cup_u_register(*owner,*owner) &&
        cup_u_register(*transform,*owner) && cup_u_publish_transform_parent(*transform,0,CUP_NATIVE_TRANSFORM) &&
        cup_u_publish_gameobject_active_self(*owner,1u);
}

int main(int argc,char **argv)
{
    (void)argv;
    replace_on_callback=argc>1;
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    flow.owner=&flow;
    flow.generation=g;
    flow.parent.iterator=cup_rt_new(CUP_FIRST_START_ITERATOR,92u);
    if (!flow.parent.iterator) return 2;
    const CupTitleSceneBackend b={&issued,enqueue,done};
    unsigned char *operation=0;
    if (!cup_title_scene_request_bind(&request,g,&flow,&b) ||
        cup_title_scene_request_start(&request,1u,0u,&operation) || issued || operation) return 3;
    unsigned char *old_owner=0,*old_transform=0;
    if (!make_world(&old_owner,&old_transform)) return 4;
    const CupSceneMembershipComponent row={old_transform,old_transform,0u};
    const CupSceneWorldRoot root={old_transform,&row,1u};
    if (!cup_u_scene_membership_publish_world(g,&root,1u,order,&ready)) return 5;
    static const uint16_t title[]={'s','c','e','n','e','_','t','i','t','l','e'};
    unsigned char *key=cup_rt_intern_string(title,sizeof title/sizeof *title);
    if (!key || !cup_rt_store_ref(flow.parent.iterator+40u,key,CUP_MANAGED_STRING_TAG)) return 6;
    flow.busy=flow.parent.busy=1u;
    put(flow.parent.iterator+88u,UINT32_MAX);
    if (cup_title_scene_request_start(&request,1u,0u,&operation) || issued ||
        !cup_u_boot_store_flag(0x8c91cu,1u) ||
        cup_title_scene_request_start(&request,2u,0u,&operation) || issued ||
        !cup_title_scene_request_start(&request,1u,0u,&operation) ||
        !cup_rt_matches_payload(operation,CUP_START_ASYNC_OPERATION,4u) ||
        issued!=1u || cup_title_scene_request_is_active(&request) ||
        cup_scene_destination_step(&request.world,9u)!=CUP_SCENE_ASYNC_REJECT) return 7;
    if (!make_world(&title_go,&title_tr) || !make_world(&next_go,&next_tr)) return 8;
    static const CupPrefabOwnerSpec owners[]={{.payload_bytes=4u,.parent_owner_index=UINT32_MAX,.active_self=1u}};
    static const CupPrefabComponentSpec components[]={{0u,CUP_NATIVE_TRANSFORM,4u}};
    CupSceneForestContract plan={1u,1u,1u,1u,owners,components};
    unsigned char *native_owners[]={title_go},*native_components[]={title_tr};
    const uint8_t exclusions[]={0u};
    const uint32_t root_slots[]={0u};
    CupVerifiedSceneForestInstance instance={g,46u,1u,1u,native_owners,native_components,
                                              exclusions,order,&ready,root_slots,1u};
    if (cup_title_scene_request_finish(&request,47u) ||
        cup_title_scene_request_publish(&request,&plan,&instance)) return 9;
    instance.loader_handle=47u;
    if (cup_title_scene_request_publish(&request,&plan,&instance) ||
        !cup_u_finalize_destroy(old_transform) || !cup_u_finalize_destroy(old_owner)) return 13;
    if (!cup_title_scene_request_publish(&request,&plan,&instance) ||
        cup_title_scene_request_publish(&request,&plan,&instance) ||
        cup_title_scene_request_is_active(&request) || cup_title_scene_request_finish(&request,47u))
        return 10;
    const uint32_t epoch=cup_u_scene_membership_world_epoch(g);
    const uint32_t revision=cup_u_scene_membership_world_revision(g);
    unsigned char *persist_tr=0;
    if (epoch!=2u || !make_world(&persist_go,&persist_tr)) return 14;
    const CupSceneMembershipComponent persist_row={persist_tr,persist_tr,0u};
    if (!cup_u_scene_membership_admit(g,persist_tr,&persist_row,1u) ||
        cup_u_scene_membership_world_epoch(g)!=epoch ||
        cup_u_scene_membership_world_revision(g)!=revision+1u) return 15;
    ready=1u;
    if (replace_on_callback) {
        return !cup_title_scene_request_finish(&request,47u) && activated==1u &&
            !cup_title_scene_request_is_active(&request) &&
            !cup_title_scene_request_finish(&request,47u) &&
            cup_u_scene_membership_world_epoch(g)==epoch+1u ? 0 : 16;
    }
    if (!cup_title_scene_request_finish(&request,47u) || activated!=1u ||
        !cup_title_scene_request_is_active(&request) || cup_title_scene_request_finish(&request,47u)) return 11;
    if (!cup_u_scene_membership_is_persistent(g,persist_go) ||
        cup_u_scene_membership_world_epoch(g)!=epoch ||
        cup_u_scene_membership_world_revision(g)!=revision+2u ||
        cup_u_scene_membership_replace_world(g,revision,0,0,order,&ready) ||
        !cup_title_scene_request_is_active(&request)) return 17;
    if (!replace(g) || cup_title_scene_request_is_active(&request) ||
        !cup_u_scene_membership_is_persistent(g,persist_go) ||
        cup_u_scene_membership_world_epoch(g)!=epoch+1u) return 18;
    if (!cup_rt_bind_arena(arena,sizeof arena) || cup_u_scene_membership_world_epoch(g) ||
        cup_title_scene_request_is_active(&request)) return 12;
    return 0;
}
