"""Controlled ARM11 harness for linked original noise Awake and persistent reparenting."""
from .cuphead_boot_noise_source import emit_noise_resume
from .cuphead_player_template_native import run_private_arm11


def verify_noise_clone(callback,compiler):
    run_private_arm11(emit_noise_resume((12,4))+callback+r'''
#include "cuphead_boot_statics.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_audio_source_state.h"
static _Alignas(8) unsigned char arena[8192];
static unsigned char *created,*created_tr,*created_go;
static unsigned calls,fail_pose;
#ifdef ORIGINAL_NOISE_AWAKE
static unsigned two_audio;
static unsigned char *first_audio,*second_audio;
#endif
static const CupTransformPoseWords identity={
    {0,0,0},{0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}
};
static const CupTransformPoseWords position={
    {0x3f800000u,0x40000000u,0x80000000u},{0,0,0,0x3f800000u},
    {0x3f800000u,0x3f800000u,0x3f800000u}
};

static unsigned char *boot(uint32_t tag,uint32_t size,const CupTransformPoseWords *pose,
    unsigned char **go,unsigned char **tr,int admit)
{
    *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4); *tr=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *actor=cup_rt_new(tag,size);
    const CupPrefabOwnerBoot owner={*go,*tr,UINT32_MAX,1u,CUP_U_TRANSFORM_PLAIN,0u,pose};
    unsigned char *audio=0,*another=0;
#ifdef ORIGINAL_NOISE_AWAKE
    if (tag==0x020003ceu) {
        audio=cup_rt_new(CUP_NATIVE_AUDIO_SOURCE,cup_u_audio_source_scalar_payload_bytes());
        if (two_audio)
            another=cup_rt_new(CUP_NATIVE_AUDIO_SOURCE,cup_u_audio_source_scalar_payload_bytes());
        first_audio=audio;
        second_audio=another;
    }
#endif
    const CupPrefabComponentBoot components[]={{*tr,0},{actor,0},{audio,0},{another,0}};
    const CupSceneMembershipComponent rows[]={{*tr,*tr,0},{actor,*tr,0},{audio,*tr,0},{another,*tr,0}};
    const uint32_t count=another ? 4u : (audio ? 3u : 2u);
    if (!actor || !cup_u_register_prefab_structure(&owner,1,components,count) ||
        !cup_u_publish_complete_world_pose(*tr,pose) ||
        (admit && !cup_u_scene_membership_admit(cup_rt_generation(),*tr,rows,count))) return 0;
#ifdef ORIGINAL_NOISE_AWAKE
    if (tag==0x020003ceu) {
        static const CupAudioSourceAuthoredScalars fixture={0,128,0,0x3f800000,0x3f800000,0,0,0,0};
        if (!audio || !cup_u_publish_audio_source_scalars(audio,&fixture) ||
            (two_audio && (!another || !cup_u_publish_audio_source_scalars(another,&fixture))) ||
            !cup_u_publish_monobehaviour_provenance(actor)) return 0;
    }
#endif
    return actor;
}
static int instantiate(void *expected,unsigned char *source,unsigned char **out)
{
    if (expected!=source) return 0;
    ++calls;
    created=boot(0x020003ceu,4,&position,&created_go,&created_tr,1);
    if (!created) return 0;
#ifdef ORIGINAL_NOISE_AWAKE
    if (!cup_aot_boot_noise_awake(created)) return 0;
#else
    if (!cup_u_scene_membership_mark_persistent(cup_rt_generation(),created_go)) return 0;
#endif
    if (fail_pose && !cup_u_apply_known_transform_local_scale(created_tr,identity.position))
        return 0; /* force SetParent refusal after the real Awake order */
    *out=created;
    return 1;
}
static int order(const CupSceneComponentRow *rows,uint32_t n,uint32_t *out,void *ctx)
{
    if (!rows || !out || ctx) return 0;
    for(uint32_t i=0;i<n;++i) out[i]=i;
    return 1;
}
static uint32_t word(const unsigned char *p)
{
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
#ifdef ORIGINAL_NOISE_AWAKE
static int is_fixture_audio(uint32_t tag) { return tag==CUP_NATIVE_AUDIO_SOURCE; }
#endif
static int verify_subtree(uint32_t g,unsigned char *parent)
{
    unsigned char *root_owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *child_owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *root=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *child=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *actor=cup_rt_new(0x020003ceu,4);
    const CupPrefabOwnerBoot local[]={
        {root_owner,root,UINT32_MAX,1u,CUP_U_TRANSFORM_PLAIN,0u,&position},
        {child_owner,child,0u,0u,CUP_U_TRANSFORM_PLAIN,0u,&position}
    };
    const CupPrefabComponentBoot components[]={{root,0},{actor,0},{child,1}};
    const CupSceneMembershipComponent membership[]={{root,root,0},{actor,root,0},{child,child,1}};
    const unsigned char *partial[]={root,actor};
    const unsigned char *duplicates[]={root,child,child};
    unsigned char *current_parent=0;
    CupTransformPoseWords child_pose;
    uint32_t child_active=2;
    if (!root || !child || !cup_u_register_prefab_structure(local,2,components,3) ||
        !cup_u_publish_complete_world_pose(root,&position) ||
        cup_u_reparent_subtree_into_identity(root,parent,partial,2) ||
        cup_u_reparent_subtree_into_identity(root,parent,duplicates,3) ||
        !cup_u_read_transform_parent(root,CUP_NATIVE_TRANSFORM,&current_parent) || current_parent ||
        !cup_u_scene_membership_admit(g,root,membership,3) ||
        !cup_u_scene_membership_mark_persistent(g,root_owner) ||
        cup_u_scene_reparent_leaf_to_persistent_identity(g,root,parent) ||
        !cup_u_scene_reparent_subtree_to_persistent_identity(g,root,parent) ||
        !cup_u_read_transform_parent(root,CUP_NATIVE_TRANSFORM,&current_parent) || current_parent!=parent ||
        !cup_u_read_transform_parent(child,CUP_NATIVE_TRANSFORM,&current_parent) || current_parent!=root ||
        !cup_u_read_verified_local_pose(child,&child_pose) || child_pose.position[2]!=position.position[2] ||
        cup_u_read_complete_world_pose(child,&child_pose) ||
        !cup_u_read_transform_owner_active_in_hierarchy(child,CUP_NATIVE_TRANSFORM,&child_active) || child_active ||
        !cup_u_scene_contains_live(g,child,CUP_NATIVE_TRANSFORM,child) ||
        cup_u_scene_membership_is_persistent(g,root_owner) || cup_u_scene_membership_remove(g,root))
        return 0;
    return 1;
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        !cup_u_scene_membership_open(cup_rt_generation(),order,0)) return 1;
    uint32_t g=cup_rt_generation();
    unsigned char *cup_go,*cup_tr,*source_go,*source_tr;
    unsigned char *cup=boot(0x020003edu,12,&identity,&cup_go,&cup_tr,1);
    unsigned char *source=boot(0x020003ceu,4,&position,&source_go,&source_tr,0);
    if (!cup || !source || !cup_u_boot_store_current(cup) ||
        !cup_u_scene_membership_set_complete(g,1) ||
        !cup_rt_store_ref(cup+4,source,0x020003ceu) ||
        cup_aot_boot_noise_resume(cup,source,instantiate,source) || calls) return 2;
    if (!cup_u_scene_membership_mark_persistent(g,cup_go) ||
        !cup_aot_boot_noise_resume(cup,source,instantiate,source) || calls!=1 ||
        !created || created==source || word(cup+4)!=(uint32_t)(uintptr_t)created ||
        !cup_u_scene_contains_live(g,created,0x020003ceu,created_tr)) return 3;
#ifdef ORIGINAL_NOISE_AWAKE
    unsigned char *current=0;
    uint32_t setting=2;
    unsigned char *audio=cup_u_get_component(created,is_fixture_audio);
    if (!cup_aot_boot_noise_read_current(&current) || current!=created ||
        !cup_u_read_monobehaviour_use_gui_layout(created,&setting) || setting ||
        !cup_u_audio_source_read_ignore_listener_pause(audio,&setting) || setting!=1u) return 6;
#endif
    unsigned char *parent=0;
    CupTransformPoseWords pose;
    if (!cup_u_read_transform_parent(created_tr,CUP_NATIVE_TRANSFORM,&parent) || parent!=cup_tr ||
        !cup_u_read_verified_local_pose(created_tr,&pose) ||
        pose.position[0]!=position.position[0] || pose.position[1]!=position.position[1] ||
        pose.position[2]!=position.position[2] ||
        !cup_u_read_complete_world_pose(created_tr,&pose) || pose.position[2]!=position.position[2] ||
        cup_u_scene_membership_is_persistent(g,created_go) || !cup_u_scene_membership_is_persistent(g,cup_go) ||
        cup_aot_boot_noise_resume(cup,source,instantiate,source) || calls!=1 ||
        cup_u_scene_membership_remove(g,created_tr)) return 4;
    /* Admission/SetParent fault occurs after the managed field assignment. */
    fail_pose=1;
    if (!cup_rt_store_ref(cup+4,source,0x020003ceu) ||
        cup_aot_boot_noise_resume(cup,source,instantiate,source) || calls!=2 ||
        word(cup+4)!=(uint32_t)(uintptr_t)created ||
        !cup_u_read_transform_parent(created_tr,CUP_NATIVE_TRANSFORM,&parent) || parent) return 5;
#ifdef ORIGINAL_NOISE_AWAKE
    two_audio=1;
    unsigned char *dual_go=0,*dual_tr=0;
    unsigned char *dual=boot(0x020003ceu,4,&position,&dual_go,&dual_tr,1);
    if (!dual || !first_audio || !second_audio || cup_aot_boot_noise_awake(dual) ||
        !cup_aot_boot_noise_read_current(&current) || current!=dual ||
        cup_u_audio_source_read_ignore_listener_pause(first_audio,&setting) ||
        cup_u_audio_source_read_ignore_listener_pause(second_audio,&setting) ||
        cup_u_scene_membership_is_persistent(g,dual_go)) return 7;
#endif
    if (!verify_subtree(g,cup_tr)) return 8;
    return 0;
}
''',compiler,extra_sources=("cuphead_boot_noise.c","cuphead_boot_statics.c",
                                         "cuphead_scene_membership.c","cuphead_unity_audio_source_state.c"))
