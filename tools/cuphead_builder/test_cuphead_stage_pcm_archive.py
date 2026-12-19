import json
import os
import shutil
import subprocess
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

    @unittest.skipUnless(os.name!="nt" and shutil.which("cc"),"requires Unix C compiler")
    def test_generated_catalog_feeds_checked_ndsp_blocks_without_double_submission(self):
        rows,_=self.rows()
        with tempfile.TemporaryDirectory() as tmp, patch.object(stage,"decode_source_clip",
            side_effect=(PCM16(22050,1,4097,b"\x10\x11"*4097),PCM16(32000,2,14,b"\x08\x09\x0a\x0b"*14))):
            tmp=Path(tmp)
            out=tmp/"private"
            stage.pack(rows,None,out)
            native=Path(__file__).with_name("native")
            test=tmp/"test.c"
            test.write_text(r"""
#include "root-pack-audio.inc"
#include "cuphead_object_arena.h"
static unsigned tries,accepted,busy=128;
static _Alignas(8) unsigned char arena[8192],scratch[16384];
CupNdspPcm16Result cup_ndsp_pcm16_open(uint32_t channel,uint32_t rate,uint32_t channels,uint32_t capacity,uint32_t *token) {
    if (channel!=3 || (rate!=22050 && rate!=32000) || (channels!=1 && channels!=2) || !capacity)
        return CUP_NDSP_PCM16_INVALID;
    *token=5;return CUP_NDSP_PCM16_OK;
}
CupNdspPcm16Result cup_ndsp_pcm16_submit(uint32_t token,const void *data,uint32_t bytes,uint32_t frames) {
    if (token!=5 || !frames || !bytes || !data) return CUP_NDSP_PCM16_INVALID;
    const unsigned char *actual=data;
    if (accepted<2u && (actual[0]!=0x10 || actual[1]!=0x11)) return CUP_NDSP_PCM16_INVALID;
    ++tries;
    if (busy) {--busy;return CUP_NDSP_PCM16_BUSY;}
    ++accepted;
    return CUP_NDSP_PCM16_OK;
}
CupNdspPcm16Result cup_ndsp_pcm16_close(uint32_t token) {
    if (token!=5) return CUP_NDSP_PCM16_INVALID;
    if (busy) {--busy;return CUP_NDSP_PCM16_BUSY;}
    return CUP_NDSP_PCM16_OK;
}
int main(int argc,char **argv) {
    CupStagePcmFile state={0};
    if (argc!=2 || !cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    union { CupStagePcmFile stream; unsigned char scratch[16384]; } alias={0};
    if (cup_stage_pcm_file_open(&alias.stream,g,argv[1],&cup_root_pack_pcm_catalog,0,3,
            alias.scratch,sizeof alias.scratch)!=CUP_NDSP_PCM16_INVALID || alias.stream.owner ||
        cup_stage_pcm_file_open(&alias.stream,g,argv[1],&cup_root_pack_pcm_catalog,0,3,
            alias.scratch+sizeof alias.stream-1,sizeof alias.scratch/2)!=CUP_NDSP_PCM16_INVALID ||
        alias.stream.owner) return 13;
    if (cup_stage_pcm_file_open(&state,g,argv[1],&cup_root_pack_pcm_catalog,0,3,scratch,sizeof scratch)
            !=CUP_NDSP_PCM16_OK) return 2;
    const long next_offset=(long)cup_root_pack_pcm_catalog.blocks[1].offset;
    if (cup_stage_pcm_file_pump(&state)!=CUP_NDSP_PCM16_BUSY || state.next!=0 ||
        !state.staged || next_offset<=0 || ftell(state.file)!=next_offset) return 3;
    // The reader owns the sequential cursor. Retrying a staged block must
    // leave it at the start of the next block; don't seek behind its back.
    for (unsigned i=1;i<128u;++i) {
        if (cup_stage_pcm_file_pump(&state)!=CUP_NDSP_PCM16_BUSY || state.next!=0 ||
            !state.staged || ftell(state.file)!=next_offset) return 8;
    }
    if (cup_stage_pcm_file_pump(&state)!=CUP_NDSP_PCM16_OK || state.next!=1 ||
        state.staged || ftell(state.file)!=next_offset ||
        cup_stage_pcm_file_pump(&state)!=CUP_NDSP_PCM16_OK || state.next!=2 ||
        cup_stage_pcm_file_pump(&state)!=CUP_STAGE_PCM_EOF || tries!=130 || accepted!=2) return 9;
    busy=1;
    if (cup_stage_pcm_file_close(&state)!=CUP_NDSP_PCM16_BUSY ||
        cup_stage_pcm_file_close(&state)!=CUP_NDSP_PCM16_OK) return 4;
    if (cup_stage_pcm_file_open(&state,g,argv[1],&cup_root_pack_pcm_catalog,1,3,scratch,sizeof scratch)
            !=CUP_NDSP_PCM16_OK ||
        cup_stage_pcm_file_pump(&state)!=CUP_NDSP_PCM16_OK ||
        cup_stage_pcm_file_close(&state)!=CUP_NDSP_PCM16_OK) return 5;
    busy=1;
    if (cup_stage_pcm_file_open(&state,g,argv[1],&cup_root_pack_pcm_catalog,1,3,scratch,sizeof scratch)
            !=CUP_NDSP_PCM16_OK ||
        cup_stage_pcm_file_pump(&state)!=CUP_NDSP_PCM16_BUSY || !state.staged ||
        cup_stage_pcm_file_close(&state)!=CUP_NDSP_PCM16_OK || state.staged || accepted!=3) return 10;
    FILE *bad=fopen(argv[1],"r+b");
    if (!bad || fputc(0,bad)==EOF || fclose(bad)) return 6;
    if (cup_stage_pcm_file_open(&state,g,argv[1],&cup_root_pack_pcm_catalog,0,3,scratch,sizeof scratch)
            !=CUP_NDSP_PCM16_OK ||
        cup_stage_pcm_file_pump(&state)!=CUP_NDSP_PCM16_BACKEND_ERROR ||
        state.next!=0 || state.staged || !state.failed ||
        cup_stage_pcm_file_pump(&state)!=CUP_NDSP_PCM16_BACKEND_ERROR ||
        tries!=132 || cup_stage_pcm_file_close(&state)!=CUP_NDSP_PCM16_OK) return 7;
    return 0;
}
""",encoding="ascii")
            exe=tmp/"test"
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2","-fsanitize=undefined",
                "-fno-sanitize-recover=undefined","-I",str(native),"-I",str(out),str(test),
                *(str(native/name) for name in ("cuphead_stage_pcm_file_3ds.c","cuphead_sha256.c","cuphead_object_arena.c")),
                "-o",str(exe)],check=True)
            subprocess.run([str(exe),str(out/stage.ARCHIVE)],check=True)
