import os
from types import SimpleNamespace
from pathlib import Path
import unittest

from tools.cuphead_builder.cuphead_boot_noise_source import emit_noise_resume,noise_slot,source_noise_prefab
from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11

class BootNoiseTests(unittest.TestCase):
    def test_typed_source_and_slot_never_accept_unrelated_components(self):
        from tools.cuphead_builder.test_cuphead_startup_prefab_source import ref
        base=("a.assets",1)
        target=("b.assets",2)
        script=("b.assets",8)
        rows={base:{"status":"script_generated","references":[
                        ref("/noiseHandler",2,"MonoBehaviour","b.assets")]},
              target:{"status":"script_header","references":[ref("/m_GameObject",3,"GameObject"),
                                                            ref("/m_Script",8,"MonoScript")]},
              ("b.assets",3):{"type":"GameObject","references":[ref("/m_Component/0/component",2,"MonoBehaviour")]}}
        meta={"m_AssemblyName":"Assembly-CSharp.dll","m_Namespace":"","m_ClassName":"AudioNoiseHandler"}
        api=SimpleNamespace(resolver=SimpleNamespace(load_node=lambda *location:rows[location]),
                            read=lambda key:meta if key==script else {})
        self.assertEqual(source_noise_prefab(api,base),
                         {"component":target,"owner":("b.assets",3),"type_tag":0x020003ce})
        meta["m_Namespace"]="Other"
        with self.assertRaisesRegex(ValueError,"wrong_prefab_script"):
            source_noise_prefab(api,base)
        field={"owner_token":"0x020003ed","symbol":"Cuphead::noiseHandler",
               "object_size":16,"offset":8,"signature_hex":"06128f38"}
        layout={"fields":{"0x0400170b":field},"object_sizes":{"0x020003ed":16}}
        self.assertEqual(noise_slot(layout),(16,8))
        field["offset"]=9
        with self.assertRaisesRegex(ValueError,"wrong_native_slot"):
            noise_slot(layout)

    def test_original_leaf_intake_requires_exact_owners_and_root(self):
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from tools.cuphead_builder.cuphead_boot_noise_structure import authored_leaf,CURVES
        from tools.cuphead_builder.cuphead_stage_audio_source_state import FLAGS,FLOATS,SINT
        from tools.cuphead_builder.test_cuphead_startup_prefab_source import ref
        with TemporaryDirectory() as tmp:
            data=Path(tmp)
            source=data/"resources.assets"
            source.write_bytes(b"controlled")
            scope=lambda pid:(source.name,pid)
            build=lambda kind,edges:dict(type=kind,status="decoded",references=edges)
            slots=[ref(f"/m_Component/{i}/component",i+2,k)
                   for i,k in enumerate(("Transform","AudioSource","MonoBehaviour"))]
            owner=ref("/m_GameObject",1,"GameObject")
            null=lambda key:dict(field=key,file_id=0,path_id=0,status="null")
            nodes={scope(1):build("GameObject",slots),scope(2):build("Transform",[owner]),
                   scope(3):build("AudioSource",[owner,null("/m_audioClip"),null("/OutputAudioMixerGroup")]),
                   scope(4):build("MonoBehaviour",[owner])}
            transform={"m_Father":{"m_FileID":0,"m_PathID":0},"m_Children":[],
                       "m_LocalPosition":{"x":-0.0,"y":0.0,"z":0.0},
                       "m_LocalRotation":{"x":0.0,"y":0.0,"z":0.0,"w":1.0},
                       "m_LocalScale":{"x":1.0,"y":1.0,"z":1.0}}
            curve={"m_Curve":[],"m_PreInfinity":0,"m_PostInfinity":0,"m_RotationOrder":0}
            audio={**dict.fromkeys(FLAGS,False),**dict.fromkeys(SINT,0),**dict.fromkeys(FLOATS,0.0),
                   **dict.fromkeys(CURVES,curve)}
            trees={scope(1):{"m_Name":"Fixture","m_Layer":1,"m_Tag":0,"m_IsActive":True},scope(2):transform,scope(3):audio}
            api=SimpleNamespace(resolver=SimpleNamespace(load_node=lambda *loc:nodes[loc]),
                                read=lambda key:trees[key],reader=lambda key:(source,object()))
            receipt={"owner":scope(1),"component":scope(4)}
            with patch("tools.cuphead_builder.cuphead_boot_noise_structure.script_header",
                       return_value={"m_Enabled":True}):
                result=authored_leaf(api,data,receipt)
                self.assertEqual(result["spatial"]["pose"][0][0],0x80000000)
                self.assertEqual(result["links"]["clip"]["status"],"authored_null")
                transform["m_Children"]=[{}]
                with self.assertRaisesRegex(ValueError,"noise_leaf_unverified_root_transform"):
                    authored_leaf(api,data,receipt)
                transform["m_Children"]=[]
                nodes[scope(3)]["references"][0]=ref("/m_GameObject",9,"GameObject")
                with self.assertRaisesRegex(ValueError,"noise_leaf_unverified_component_owner"):
                    authored_leaf(api,data,receipt)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_leaf_materializes_authored_order_pose_flags_and_all_curves(self):
        from tools.cuphead_builder.cuphead_boot_noise_structure import native_plan,verify_arm11
        record={"schema":"cuphead-boot-noise-leaf-v1","kinds":["MonoBehaviour","AudioSource","Transform"],
                "enabled":0,"scalars":(2,32,0,0x80000000,0x3f800000,0,0,0,0),
                "curves":[[1,0,0,0,0,0x80000000,0x7f800000,0xff800000],*([[0,0,0,0]]*3)],
                "spatial":{"parent":None,"rect":False,"transform_slot":2,"active":1,"layer":1,"name":"Fixture",
                    "pose":[[0x80000000,0,0],[0,0,0,0x3f800000],[0x3f800000]*3]}}
        with self.assertRaisesRegex(ValueError,"noise_leaf_wrong_structure"):
            native_plan({**record,"kinds":["MonoBehaviour","Transform","Transform"]},4,4,12)
        verify_arm11(native_plan(record,4,4,12),os.environ["ARM11_CC"])

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_noise_clone_updates_field_and_retains_world_pose_and_membership(self):
        self.verify_noise_clone("")

    @unittest.skipUnless(os.getenv("ARM11_CC") and os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                         "requires ARM11 compiler and private original body")
    def test_actual_archived_noise_awake_runs_before_reparent(self):
        from tools.cuphead_builder.cuphead_boot_noise_awake import emit
        from tools.cuphead_builder.cuphead_arm11_aot import read_methods
        root=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])
        candidates=(root/"CUPHEAD-MANAGED-METHODS.jsonl",root/"methods.jsonl")
        source=next((p for p in candidates if p.is_file()),None)
        self.assertIsNotNone(source)
        self.verify_noise_clone("#define ORIGINAL_NOISE_AWAKE 1\n"+emit(read_methods(source,"Assembly-CSharp.dll")))

    def verify_noise_clone(self,callback):
        run_private_arm11(emit_noise_resume((12,4))+callback+r'''
#include "cuphead_boot_statics.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_audio_source_state.h"
static _Alignas(8) unsigned char arena[4096];
static unsigned char *created,*created_tr,*created_go;
static unsigned calls,fail_pose;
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
    unsigned char *audio=0;
#ifdef ORIGINAL_NOISE_AWAKE
    if (tag==0x020003ceu)
        audio=cup_rt_new(CUP_NATIVE_AUDIO_SOURCE,cup_u_audio_source_scalar_payload_bytes());
#endif
    const CupPrefabComponentBoot components[]={{*tr,0},{actor,0},{audio,0}};
    const CupSceneMembershipComponent rows[]={{*tr,*tr,0},{actor,*tr,0},{audio,*tr,0}};
    const uint32_t count=audio ? 3u : 2u;
    if (!actor || !cup_u_register_prefab_structure(&owner,1,components,count) ||
        !cup_u_publish_complete_world_pose(*tr,pose) ||
        (admit && !cup_u_scene_membership_admit(cup_rt_generation(),*tr,rows,count))) return 0;
#ifdef ORIGINAL_NOISE_AWAKE
    if (tag==0x020003ceu) {
        static const CupAudioSourceAuthoredScalars fixture={0,128,0,0x3f800000,0x3f800000,0,0,0,0};
        if (!audio || !cup_u_publish_audio_source_scalars(audio,&fixture) ||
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
    return 0;
}
''',os.environ["ARM11_CC"],extra_sources=("cuphead_boot_noise.c","cuphead_boot_statics.c",
                                         "cuphead_scene_membership.c","cuphead_unity_audio_source_state.c"))
