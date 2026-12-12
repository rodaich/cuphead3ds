"""Controlled source PPtrs and loose audio survive exact native slot routing."""
from dataclasses import replace
from io import BytesIO
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace as Row
import unittest
import wave

from tools.cuphead_builder import cuphead_stage_audio_links as audio
from tools.cuphead_builder.cuphead_prefab_sprite_links import Link, SpriteLinkError
from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11
from tools.cuphead_builder.cuphead_stage_audio_source_state import FLAGS, SINT, FLOATS


def ptr(pid=0, fid=0):
    return {"m_FileID":fid,"m_PathID":pid}


class StageAudioLinksTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.data=Path(t.name)
        self.tables={}
        self.state={k:False for k in FLAGS}
        self.state.update({k:0 for k in SINT})
        self.state.update({k:0.0 for k in FLOATS})
        self.state.update(m_GameObject=ptr(1),m_audioClip=ptr(67,1),OutputAudioMixerGroup=ptr(68,1))
        self.second={**self.state,"m_audioClip":ptr(),"OutputAudioMixerGroup":ptr(68,1)}
        self.owner={"m_Component":[{"component":ptr(n)} for n in (2,3,4)]}
        w=BytesIO()
        with wave.open(w,"wb") as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(22050)
            out.writeframes(b"\x11\x22\x33\x44")
        chunk=w.getvalue()
        (self.data/"example.resource").write_bytes(b"x"+chunk)
        self.clip={"m_Frequency":22050,"m_Channels":1,"m_SubsoundIndex":0,
                   "m_Resource":{"m_Source":"example.resource","m_Offset":1,"m_Size":len(chunk)}}
        self.table("level12",[(1,"GameObject",self.owner),(2,"Transform",{}),
                   (3,"AudioSource",self.state),(4,"AudioSource",self.second),
                   (67,"AudioClip",{}),(68,"AudioClip",{})],
                   [Row(path="sharedassets12.assets",guid=bytes(16),type=0)])
        self.group={"m_AudioMixer":ptr(69),"m_Children":[]}
        self.mixer={"m_MasterGroup":ptr(68)}
        self.table("sharedassets12.assets",[(67,"AudioClip",self.clip),(68,"AudioMixerGroupController",self.group),
                                             (69,"AudioMixerController",self.mixer)],[])
        self.plan={"schema":1,"status":"verified_original_root_pack_structure","build_index":12,
                   "serialized_file":"level12","roots":[{"owners":[{"game_object":1,"components":[
                        {"type":k,"path_id":pid,"source_status":"decoded"}
                        for k,pid in (("Transform",2),("AudioSource",3),("AudioSource",4))]}]}]}
        self.forest=Row(owners=(None,),member_paths=(1,2,3,4),
                        components=((0,0x02fffffe,4),(0,audio.AUDIO_TAG,36),(0,audio.AUDIO_TAG,36)))

    def table(self, name, rows, externals):
        (self.data/name).touch()
        source=Row(name=name,externals=externals)
        def reader(tree):
            def read(*,check_read):
                self.assertTrue(check_read)
                return tree
            return read
        self.tables[name]=Row(file=source,objects=[Row(assets_file=source,path_id=pid,type=Row(name=kind,value=(audio.GROUP_CLASSES|audio.MIXER_CLASSES|{"AudioClip":83}).get(kind)),
             parse_as_dict=reader(tree)) for pid,kind,tree in rows])

    def rows(self):
        resolver=audio.LocalExternalResolver(self.data,lambda p:self.tables[Path(p).name])
        return audio.source_rows(self.plan,resolver,count=2),resolver

    def test_exact_typed_scope_to_component_and_shared_mixer_slot(self):
        rows,resolver=self.rows()
        bound,assets=audio.bind_stage_audio_indices(self.forest,rows)
        self.assertEqual([row[:4] for row in bound],[(0,1,1,2),(0,2,0,2)])
        self.assertEqual(assets,(("sharedassets12.assets",67,"AudioClip"),("sharedassets12.assets",68,"AudioMixerGroupController")))
        pcm=audio.decode_source_clip(assets[0],resolver)
        self.assertEqual((pcm.rate,pcm.frames,pcm.data),(22050,2,b"\x11\x22\x33\x44"))
        self.assertNotIn("sharedassets",repr(rows))
        self.assertNotIn("sharedassets",repr(audio.summary(rows,resolver)))

    def test_boot_clip_and_mixer_rebind_without_accepting_fixture_as_a_scene(self):
        from tools.cuphead_builder.cuphead_boot_noise_structure import authored_audio_assets,audio_asset_manifest,verify_noise_clip_decodes
        from tools.cuphead_builder.cuphead_original_boot_scene import file_sha
        _,resolver=self.rows()
        topology=([{"components":[{"kind":"AudioSource","slot":1,"scope":("level12",3)},
                                  {"kind":"AudioSource","slot":2,"scope":("level12",4)}]}],
                  {"level12":file_sha(self.data/"level12")})
        assets=authored_audio_assets(Row(resolver=resolver),self.data,topology)
        result=audio_asset_manifest(topology,assets)
        self.assertEqual(result["sources"],[(0,1,1,2),(0,2,0,2)])
        self.assertEqual(verify_noise_clip_decodes(Row(resolver=resolver),self.data,result),
                         {"distinct":1,"decoded":1,"unverified":0,"reasons":{}})
        self.clip["m_Resource"]["m_Source"]="replacement.resource"
        self.assertEqual(verify_noise_clip_decodes(Row(resolver=resolver),self.data,result)["decoded"],0)
        self.clip["m_Resource"]["m_Source"]="example.resource"
        self.assertEqual(result["assets"],(("sharedassets12.assets",67,"AudioClip"),
                                           ("sharedassets12.assets",68,"AudioMixerGroupController")))
        with self.assertRaisesRegex(ValueError,"noise_asset_unverified_source_slots"):
            audio_asset_manifest(topology,list(reversed(assets)))
        self.mixer["m_MasterGroup"]=ptr(67)
        assets=authored_audio_assets(Row(resolver=resolver),self.data,topology)
        self.assertEqual(assets[0]["mixer"]["status"],"unverified_mixer_group_graph")
        with self.assertRaisesRegex(ValueError,"noise_asset_unresolved_source"):
            audio_asset_manifest(topology,assets)
        (self.data/"level12").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError,"noise_leaf_source_changed"):
            authored_audio_assets(Row(resolver=resolver),self.data,topology)

    def test_wrong_kind_unresolved_or_undeclared_slot_cannot_become_null(self):
        self.state["OutputAudioMixerGroup"]=ptr(68)  # same ID, wrong serialized file and class
        rows,_=self.rows()
        self.assertEqual(rows[0].mixer.status,"wrong_target_class")
        with self.assertRaisesRegex(SpriteLinkError,"stage_audio_unresolved_asset"):
            audio.bind_stage_audio_indices(self.forest,rows)
        rows=(replace(rows[0],mixer=Link("explicit_null",(1,2,3))),rows[1])
        with self.assertRaisesRegex(SpriteLinkError,"stage_audio_invalid_null_asset"):
            audio.bind_stage_audio_indices(self.forest,rows)
        self.owner["m_Component"].reverse()
        with self.assertRaisesRegex(SpriteLinkError,"stage_audio_unverified_owner_slot"):
            self.rows()

    def test_serialized_mixer_group_must_be_reachable_from_its_own_master(self):
        self.mixer["m_MasterGroup"]=ptr(67)
        rows,_=self.rows()
        self.assertEqual(rows[0].mixer.status,"unverified_mixer_group_graph")
        self.mixer["m_MasterGroup"]=ptr(68)
        self.group["m_Children"]=[ptr(68)]
        rows,_=self.rows()
        self.assertEqual(rows[0].mixer.status,"unverified_mixer_group_graph")

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM compiler")
    def test_compiled_source_indices_bind_exact_native_clip_and_mixer(self):
        rows,_=self.rows()
        bound,_=audio.bind_stage_audio_indices(self.forest,rows)
        numeric=",".join("{"+",".join(str(word)+"u" for word in row[:4])+"}" for row in bound)
        run_private_arm11(r"""
#include "cuphead_stage_audio_binding.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_audio_curves.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"
static _Alignas(8) unsigned char arena[4096];
static const uint32_t src[][4]={ @rows@ };
static const uint32_t curves[16]={0};
static const CupAudioSourceAuthoredScalars original={1,12,0,0x3f800000,0,0,0,0,0};
static CupStageAudioBinding bindings[2];
static unsigned tries,bad;
static int resolve(void *ctx,uint32_t generation,uint32_t kind,uint32_t entry,CupStageAudioAssetReceipt *out)
{
    if (ctx || !entry) return 0;
    ++tries;
    out->generation=generation;
    out->kind=bad?kind+1:kind;
    out->entry=entry;
    out->handle=entry+2048;
    return 1;
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    if (!cup_u_register(owner,owner)) return 2;
    for (unsigned i=0;i<2;++i) {
        unsigned char *a=cup_rt_new(CUP_NATIVE_AUDIO_SOURCE,cup_u_audio_source_scalar_payload_bytes()),*packet=0;
        CupAudioSourceAuthoredScalars got;
        if (!cup_u_register(a,owner) ||
            !cup_u_materialize_audio_curve_packet(a,curves,16,&packet)) return 3;
        if (cup_u_stage_publish_audio(g,owner,a,src[i][1]+1,src[i][1],src[i][2],src[i][3],
                &original,packet,resolve,0,&bindings[i])) return 4;
        bad=1;
        if (cup_u_stage_publish_audio(g,owner,a,src[i][1],src[i][1],src[i][2],src[i][3],
                &original,packet,resolve,0,&bindings[i]) || bindings[i].generation ||
                cup_u_read_audio_source_scalars(a,&got)) return 5;
        bad=0;
        if (!cup_u_stage_publish_audio(g,owner,a,src[i][1],src[i][1],src[i][2],src[i][3],
                &original,packet,resolve,0,&bindings[i]) ||
                !cup_u_read_audio_source_scalars(a,&got) || got.volume!=original.volume ||
                bindings[i].generation!=g || bindings[i].clip_handle!=(src[i][2]?2049:0) ||
                bindings[i].mixer_handle!=2050 || bindings[i].curve_packet!=packet) return 6;
    }
    return tries==5?0:7;
}
""".replace("@rows@",numeric),os.environ["ARM11_CC"],extra_sources=(
            "cuphead_stage_audio_binding.c","cuphead_unity_audio_source_state.c","cuphead_unity_audio_curves.c"))
