import json
from pathlib import Path
import tempfile
from types import SimpleNamespace as Row
import unittest
from unittest.mock import patch

from tools.cuphead_builder import cuphead_stage_pcm_archive as stage
from tools.cuphead_builder.cuphead_audio_pcm import PCM16
from tools.cuphead_builder.cuphead_prefab_sprite_links import Link, SpriteLinkError


class StagePCMArchiveTests(unittest.TestCase):
    def rows(self):
        keys=(("stage-source-a.assets",8,"AudioClip"),("stage-source-b.assets",8,"AudioClip"))
        rows=(Row(clip=Link("resolved_external",keys[0])),Row(clip=Link("explicit_null")),
              Row(clip=Link("resolved_external",keys[0])),Row(clip=Link("resolved_external",keys[1])))
        return rows,keys

    def test_bounded_exact_scoped_frame_bank(self):
        rows,keys=self.rows()
        with tempfile.TemporaryDirectory() as tmp, patch.object(stage,"decode_source_clip",
            side_effect=(PCM16(22050,1,2,b"\x10\x11\x12\x13"),PCM16(32000,2,1,b"\x08\x09\x0a\x0b"))) as decode:
            out=Path(tmp)/"private"
            summary=stage.pack(rows,None,out)
            self.assertEqual([call.args[0] for call in decode.call_args_list],list(keys))
            self.assertEqual((summary["clips"],summary["payload_bytes"]),(2,8))
            self.assertNotIn("stage-source",repr(summary))
            cat=json.loads((out/stage.CATALOG).read_text())
            self.assertEqual([x["offset"] for x in cat["entries"]],[0,4])
            self.assertEqual((out/stage.ARCHIVE).read_bytes(),b"\x10\x11\x12\x13\x08\x09\x0a\x0b")

    def test_invalid_decode_or_pointer_leaves_no_package(self):
        rows,_=self.rows()
        with tempfile.TemporaryDirectory() as tmp, patch.object(stage,"decode_source_clip",
            side_effect=(PCM16(22050,1,1,b"\x00\x00"),PCM16(22050,2,3,b"\x10"))):
            out=Path(tmp)/"private"
            with self.assertRaisesRegex(SpriteLinkError,"bad_frame_extent"):
                stage.pack(rows,None,out)
            self.assertFalse(out.exists())
            with self.assertRaisesRegex(SpriteLinkError,"unverified_clip_link"):
                stage.pack((*rows,Row(clip=Link("missing_local"))),None,out)
            self.assertFalse(out.exists())
