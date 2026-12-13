"""Original title-audio CIL proof and ARM11 live-registration fixture."""
import os
from pathlib import Path
import unittest

from tools.cuphead_builder.cuphead_arm11_aot import read_methods
from tools.cuphead_builder.cuphead_collision_layout import Metadata
from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
from tools.cuphead_builder.cuphead_stage_index import data_directory
from tools.cuphead_builder import cuphead_title_audio_awake as m


FIXTURE=r"""
static _Alignas(8) unsigned char arena[4096];
static _Alignas(8) unsigned char new_arena[4096];

int main(void)
{
    unsigned char *out=0;
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    unsigned char *go=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    unsigned char *audio=cup_rt_new(0x020009b5u,4);
    if (!go || !transform || !audio || !cup_u_register(go,go) ||
        !cup_u_register(transform,go) || !cup_u_register(audio,go) ||
        !cup_u_publish_monobehaviour_provenance(audio) ||
        !cup_u_publish_transform_parent(transform,0,CUP_NATIVE_TRANSFORM) ||
        !cup_u_publish_gameobject_active_self(go,1) ||
        !cup_aot_title_audio_read_current(&out) || out || cup_aot_title_audio_awake(audio))
        return 2;
    const CupSceneMembershipComponent parts[]={{transform,transform,0},{audio,transform,0}};
    if (!cup_u_scene_membership_open(g,0,0) || !cup_u_scene_membership_admit(g,transform,parts,2) ||
        !cup_u_scene_membership_set_complete(g,1) ||
        !cup_u_publish_gameobject_active_self(go,0) || cup_aot_title_audio_awake(audio) ||
        !cup_u_publish_gameobject_active_self(go,1) || !cup_aot_title_audio_awake(audio) ||
        !cup_u_scene_membership_is_persistent(g,go) || !cup_aot_title_audio_read_current(&out) || out!=audio)
        return 3;
    uint32_t gui=1;
    if (!cup_u_read_monobehaviour_use_gui_layout(audio,&gui) || gui) return 4;
    return !cup_rt_bind_arena(new_arena,sizeof new_arena) ||
           !cup_aot_title_audio_read_current(&out) || out ? 5 : 0;
}
"""


class TitleAudioAwakeTests(unittest.TestCase):
    def test_original_title_audio_awake_arm11(self):
        audit,cc=os.getenv("CUPHEAD_PRIVATE_AUDIT"),os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("requires authorized audit and ARM11 toolchain")
        root=Path(audit)
        audit_file=next(p for p in (root/"CUPHEAD-MANAGED-METHODS.jsonl",root/"methods.jsonl") if p.is_file())
        methods=read_methods(audit_file,m.GAME)
        if original:=os.getenv("CUPHEAD_ORIGINAL_INSTALL"):
            md=Metadata(data_directory(Path(original))/"Managed"/m.GAME)
            try:
                m.prove(md,methods)
            finally:
                md.close()
        targets={t:methods[t] for t in (m.AWAKE,m.GET,0x0600095f)}
        source=m.emit(targets)
        targets[m.AWAKE]=dict(targets[m.AWAKE],signature_hex="000001")
        with self.assertRaisesRegex(ValueError,"title_audio_awake_original_contract"):
            m.emit(targets)
        run_private_arm11(source+FIXTURE,cc,extra_sources=("cuphead_scene_membership.c",))
