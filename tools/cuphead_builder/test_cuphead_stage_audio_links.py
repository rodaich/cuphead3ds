"""Controlled source PPtrs and loose audio survive exact native slot routing."""
from dataclasses import replace
from io import BytesIO
from pathlib import Path
import tempfile
from types import SimpleNamespace as Row
import unittest
import wave

from tools.cuphead_builder import cuphead_stage_audio_links as audio
from tools.cuphead_builder.cuphead_prefab_sprite_links import Link, SpriteLinkError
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
        self.table("sharedassets12.assets",[(67,"AudioClip",self.clip),(68,"AudioMixerGroup",{})],[])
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
        self.tables[name]=Row(file=source,objects=[Row(assets_file=source,path_id=pid,type=Row(name=kind),
             parse_as_dict=reader(tree)) for pid,kind,tree in rows])

    def rows(self):
        resolver=audio.LocalExternalResolver(self.data,lambda p:self.tables[Path(p).name])
        return audio.source_rows(self.plan,resolver,count=2),resolver

    def test_exact_typed_scope_to_component_and_shared_mixer_slot(self):
        rows,resolver=self.rows()
        bound,assets=audio.bind_stage_audio_indices(self.forest,rows)
        self.assertEqual([row[:4] for row in bound],[(0,1,1,2),(0,2,0,2)])
        self.assertEqual(assets,(("sharedassets12.assets",67,"AudioClip"),("sharedassets12.assets",68,"AudioMixerGroup")))
        pcm=audio.decode_source_clip(assets[0],resolver)
        self.assertEqual((pcm.rate,pcm.frames,pcm.data),(22050,2,b"\x11\x22\x33\x44"))
        self.assertNotIn("sharedassets",repr(rows))
        self.assertNotIn("sharedassets",repr(audio.summary(rows,resolver)))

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
