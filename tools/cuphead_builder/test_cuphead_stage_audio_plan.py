import os
import unittest

from tools.cuphead_builder import cuphead_stage_audio_plan as plan
from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
from tools.cuphead_builder.cuphead_prefab_sprite_links import SpriteLinkError
from tools.cuphead_builder.cuphead_stage_audio_links import AudioSourceLink, Link


def fixture():
    _hash="0"*64
    world={"schema":1,"status":"verified_original_root_pack_structure","serialized_file":"level12",
           "serialized_sha256":_hash,"build_index":12,"roots":[{"owners":[{"game_object":1,
           "components":[{"type":"Transform","path_id":2},{"type":"AudioSource","path_id":3},
                         {"type":"AudioSource","path_id":4}]}]}]}
    clip=("stagefixture.assets",8,"AudioClip")
    mixer=("stagefixture.assets",9,"AudioMixerGroupController")
    scalars=(1,17,0,0x3f800000,0x3f800000,0,0,0,0)
    rows=tuple(AudioSourceLink(("level12",1,"GameObject"),("level12",cid,"AudioSource"),i,
                    Link("resolved_external",clip) if i==1 else Link("explicit_null"),
                    Link("resolved_external",mixer),scalars) for i,cid in ((1,3),(2,4)))
    curves={"serialized_file":"level12","serialized_sha256":_hash,"build_index":12,
            "rows":((3,1,((0,0,0,0),)*4),(4,1,((0,0,0,0),)*4))}
    return world,rows,curves,(clip,)


class StageAudioPlanTests(unittest.TestCase):
    def test_original_scope_join_prevents_missing_or_reassigned_assets(self):
        w,r,c,p=fixture()
        compiled=plan.compile_plan(w,r,c,p)
        self.assertEqual(compiled[3],(1,0))
        self.assertEqual([group[0][:4] for group in compiled[1]],[(0,1,1,2),(0,2,0,2)])
        self.assertNotIn(b"stagefixture",plan.c_source(compiled,1))
        with self.assertRaisesRegex(SpriteLinkError,"pcm_bank_does_not_cover_clips"):
            plan.compile_plan(w,r,c,())
        c["rows"]=(c["rows"][0],(4,2,c["rows"][1][2]))
        with self.assertRaisesRegex(SpriteLinkError,"owner_or_scalar"):
            plan.compile_plan(w,r,c,p)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_compiled_bound_clip_route_restores_all_exact_audio_slots(self):
        w,r,c,p=fixture()
        compiled=plan.compile_plan(w,r,c,p)
        source=plan.c_source(compiled,1).decode("ascii")
        run_private_arm11(source+r"""
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_audio_curves.h"
static _Alignas(8) unsigned char arena[8192];
static CupStageAudioBinding out[2],rel[2];
static uint32_t callbacks;
static int assets(void *ctx,uint32_t gen,uint32_t kind,uint32_t entry,CupStageAudioAssetReceipt *receipt) {
    if (ctx || !gen || (entry==1?kind!=CUP_STAGE_AUDIO_CLIP:kind!=CUP_STAGE_AUDIO_MIXER_GROUP)) return 0;
    uint32_t index=842;
    if (entry==1 && (!cup_stage_audio_pcm_index(&cup_root_pack_audio_restore_plan,entry,&index) || index))
        return 0;
    if (entry==2 && cup_stage_audio_pcm_index(&cup_root_pack_audio_restore_plan,entry,&index))
        return 0;
    ++callbacks;
    receipt->generation=gen;receipt->kind=kind;receipt->entry=entry;receipt->handle=entry+10;
    return 1;
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *one=cup_rt_new(CUP_NATIVE_AUDIO_SOURCE,cup_u_audio_source_scalar_payload_bytes());
    unsigned char *two=cup_rt_new(CUP_NATIVE_AUDIO_SOURCE,cup_u_audio_source_scalar_payload_bytes());
    if (!cup_u_register(owner,owner) || !cup_u_register(transform,owner) ||
        !cup_u_register(one,owner) || !cup_u_register(two,owner)) return 2;
    unsigned char *owners[]={owner},*parts[]={transform,one,two};
    uint32_t gen=cup_rt_generation();
    if (cup_stage_audio_restore(&cup_root_pack_audio_restore_plan,gen,owners,1,parts,3,assets,0,out,1) ||
        out[0].generation || callbacks) return 3;
    if (!cup_stage_audio_restore(&cup_root_pack_audio_restore_plan,gen,owners,1,parts,3,assets,0,out,2) ||
        !out[0].generation || !out[1].generation || callbacks!=3 || out[0].source!=one || out[1].source!=two ||
        out[0].clip_handle!=11 || out[1].clip_handle || out[0].mixer_handle!=12 || out[1].mixer_handle!=12) return 4;
    uint32_t value=1;
    if (!cup_u_read_audio_curve_packet_word(two,out[1].curve_packet,15,&value) || value ||
        cup_stage_audio_restore(&cup_root_pack_audio_restore_plan,gen,owners,1,parts,3,assets,0,out,2)) return 5;
    unsigned char *packets[]={ (unsigned char *)out[1].curve_packet, (unsigned char *)out[0].curve_packet };
    if (cup_stage_audio_link_restored(&cup_root_pack_audio_restore_plan,gen,owners,1,parts,3,
            packets,2,assets,0,rel,2) || rel[0].generation || callbacks!=3) return 6;
    packets[0]=(unsigned char *)out[0].curve_packet;
    packets[1]=(unsigned char *)out[1].curve_packet;
    if (!cup_stage_audio_link_restored(&cup_root_pack_audio_restore_plan,gen,owners,1,parts,3,
            packets,2,assets,0,rel,2) || rel[0].generation!=gen || rel[1].generation!=gen ||
        rel[0].source!=one || rel[1].source!=two || !rel[0].clip_handle || rel[1].clip_handle || callbacks!=6 ||
        cup_stage_audio_link_restored(&cup_root_pack_audio_restore_plan,gen,owners,1,parts,3,
            packets,2,assets,0,rel,2)) return 7;
    return 0;
}
""", os.environ["ARM11_CC"],extra_sources=("cuphead_stage_audio_plan.c","cuphead_stage_audio_binding.c",
             "cuphead_unity_audio_source_state.c","cuphead_unity_audio_curves.c"))
