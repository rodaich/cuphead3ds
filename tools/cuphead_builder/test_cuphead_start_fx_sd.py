from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import shutil
import tempfile
import unittest

from tools.cuphead_builder.cuphead_opening_trace_material_identity import emit_private_rule_set, emit_private_rules, match_material
from tools.cuphead_builder.cuphead_start_fx_sd import MIP_INDEX_NAME, NATIVE_NAME, SD_RELATIVE, stage_opening_sd

DATA=bytes(range(48))
DIGEST="0"*64


class OpeningSDTests(unittest.TestCase):
    def inputs(self,folder):
        archive=folder/"input.bin"
        archive.write_bytes(DATA)
        source={"bundle_sha":DIGEST,"textures":[["fx",8,4,2,"cab-first",-17]]}
        order=[("cab-first",-17)]
        sample=dict(mip_bias_bits=0,filter=1,aniso=0,wrap_u=0,wrap_v=0,wrap_w=0,color_space=0)
        raw=dict(schema=1,bundle_sha256=DIGEST,bytes=80,
                 rows=[dict(offset=0,bytes=80,base_bytes=0,format=29,sha256="1"*64,sampler=sample)])
        bc3=dict(schema=1,bundle_sha256=DIGEST,bytes=len(DATA),
                 rows=[dict(offset=0,bytes=len(DATA),base_bytes=32,format=12,
                            sha256=hashlib.sha256(DATA).hexdigest())])
        return archive,source,order,raw,bc3

    def test_layout_exact_and_never_overwrites(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            args=self.inputs(root)
            target=root/"private"
            data,c=stage_opening_sd(target,*args)
            self.assertEqual(data,target/"sd"/SD_RELATIVE)
            self.assertEqual(c,target/NATIVE_NAME)
            self.assertEqual(data.read_bytes(),DATA)
            self.assertFalse((target/"sd"/MIP_INDEX_NAME).exists())
            index=json.loads((target/MIP_INDEX_NAME).read_text(encoding="ascii"))
            self.assertEqual(index["rows"][0]["mips"],[hashlib.sha256(s).hexdigest() for s in
                             (DATA[:32],DATA[32:])])
            self.assertIn(f'"/{SD_RELATIVE}"',c.read_text())
            self.assertIn("&cup_original_screen_fx_bc3",c.read_text())
            with self.assertRaises(FileExistsError):
                stage_opening_sd(target,*args)
            self.assertEqual(data.read_bytes(),DATA)

    def test_wrong_hash_or_layout_leaves_no_stage(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            args=self.inputs(root)
            archive,_,_,_,bc3=args
            target=root/"private"
            archive.write_bytes(bytes(len(DATA)))
            with self.assertRaises(ValueError):
                stage_opening_sd(target,*args)
            self.assertFalse(target.exists())
            archive.write_bytes(DATA)
            bc3["rows"][0]["base_bytes"]=16
            with self.assertRaises(ValueError):
                stage_opening_sd(target,*args)
            self.assertFalse(target.exists())

    def test_trace_identity_requires_unique_exact_slice(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            target=root/"private"
            stage_opening_sd(target,*self.inputs(root))
            index=json.loads((target/MIP_INDEX_NAME).read_text(encoding="ascii"))
        view=dict(format="DXGI_FORMAT_BC3_UNORM",levels=1,samples=1,quality=0,mip=1,width=4,height=2)
        row=dict(role="material",resource="_FX",texture_slot=6,sampler_slot=2,view=view,
                 selected_mip_sha256=hashlib.sha256(DATA[32:]).hexdigest(),restricted_candidate=True)
        capture=dict(schema="cuphead-opening-stock-views-v1",shader_pass=1,draw_call=10,
                     shader_sha256="a"*64,rows=[row,dict(row,sampler_slot=3)])
        phase,found=match_material(capture,index)
        self.assertEqual(phase,"unique")
        self.assertEqual((found["row"],found["mip"],found["width"],found["height"]),(0,1,4,2))
        self.assertFalse(found["live_material_wrapper_verified"])
        generated=emit_private_rules(capture,found)
        self.assertIn('.sampler_slot=2u,.resource="_FX"',generated)
        self.assertIn('.sampler_slot=3u,.resource="_FX"',generated)
        self.assertIn('const CupOpeningFxMipRules cup_original_opening_material_mips',generated)
        self.assertIn('views->rules=&cup_original_opening_material_mips;',generated)
        self.assertIn('views->require_catalog=1;',generated)
        alternate=deepcopy(index["rows"][0])
        alternate.update(row=1,offset=len(DATA),sha256="4"*64)
        alternate["mips"][1]="3"*64
        multi=deepcopy(index)
        multi["rows"].append(alternate)
        multi["bytes"]*=2
        other_capture=deepcopy(capture)
        other_capture["draw_call"]=11
        for item in other_capture["rows"]:
            item["selected_mip_sha256"]="3"*64
        _,other=match_material(other_capture,multi)
        self.assertEqual(other["row"],1)
        pair=[(capture,found),(other_capture,other)]
        merged=emit_private_rule_set(pair)
        self.assertEqual(merged,emit_private_rule_set([pair[1],*pair]))
        self.assertEqual(merged.count(".row=0u"),2)
        self.assertEqual(merged.count(".row=1u"),2)
        with self.assertRaises(ValueError):
            emit_private_rule_set([*pair,(other_capture,dict(other,row_sha256="5"*64))])
        with self.assertRaises(ValueError):
            emit_private_rule_set([*pair,(other_capture,dict(other,bundle_sha256="5"*64))])
        if shutil.which("cc"):
            with tempfile.TemporaryDirectory() as d:
                path=Path(d)/"proof.private.c"
                path.write_text(merged,encoding="ascii")
                subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-fsyntax-only",
                                "-I",Path(__file__).with_name("native"),path],check=True)
        for key,bad_value in (("sampler_slot",2),("restricted_candidate",False),("selected_mip_sha256","0"*64)):
            bad=deepcopy(capture)
            bad["rows"][1][key]=bad_value
            with self.assertRaises(ValueError):
                emit_private_rules(bad,found)

        for field,wrong in (("mip",0),("width",3),("height",1)):
            with self.subTest(field=field):
                old=view[field];view[field]=wrong
                self.assertEqual(match_material(capture,index),("missing",None))
                view[field]=old
        changed=deepcopy(index)
        changed["rows"].append(dict(index["rows"][0],row=1,offset=len(DATA)))
        changed["bytes"]*=2
        self.assertEqual(match_material(capture,changed),("ambiguous",None))
        changed["rows"][1]["offset"]+=1
        with self.assertRaises(ValueError):
            match_material(capture,changed)
        capture["rows"][1]["texture_slot"]=7
        with self.assertRaises(ValueError):
            match_material(capture,index)

    @unittest.skipUnless(os.environ.get("CUPHEAD_CTRU_SRC"),"local pinned SDK headers not supplied")
    def test_generated_route_calls_sdk_with_paired_catalogs(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            _,c=stage_opening_sd(root/"private",*self.inputs(root))
            sdk=Path(os.environ["CUPHEAD_CTRU_SRC"])/"libctru/include"
            base=Path(__file__).parent
            run=root/"verify"
            fixture=root/"test.c"
            fixture.write_text(r"""
#include "cuphead_start_fx_file_3ds.h"
#include "cuphead_start_fx_sampler.h"
#include <assert.h>
#include <string.h>
static CupStartFxFile3ds file;
static unsigned opened,mounted,closed,refuse;
int cup_start_fx_file_3ds_open(CupStartFxFile3ds *f,uint32_t g,const char *path,
    const CupStartFxTexturePlan *p,const CupStartFxPayloadCatalog *c,
    unsigned char **wrappers,uint32_t cap,CupStartFxTextureInput *out)
{
    assert(f==&file && g==19 && cap==1 && out && wrappers && !wrappers[0]);
    assert(!strcmp(path,"/3ds/cuphead3ds/opening-screen-fx.bc3"));
    assert(p->count==1 && p->order[0].path==-17 && c->count==1 && c->bytes==48);
    assert(c->rows[0].format==12 && c->rows[0].base_bytes==32 && c->rows[0].bytes==48);
    assert(!strcmp(c->bundle_sha256,p->bundle_sha256));
    assert(cup_original_screen_fx_samplers.rows[0].filter==1);
    ++opened;
    return 1;
}
int cup_start_fx_file_3ds_mount_scene(CupStartFxFile3ds *f,CupStartFxTextureCache *cache,
    CupOpeningFxViews *views,CupBootStartServices *boot)
{
    assert(f==&file && cache && views && boot && !boot->textures);
    ++mounted;
    if (refuse) return 0;
    boot->textures=cache;
    return 1;
}
int cup_start_fx_file_3ds_close(CupStartFxFile3ds *f)
{
    assert(f==&file);
    ++closed;
    return 1;
}
int main(void) {
    unsigned char *wrapper=0;
    CupStartFxTextureInput out={0};
    assert(cup_original_screen_fx_sd_open(&file,19,&wrapper,1,&out));
    CupStartFxTextureCache cache={0};
    CupOpeningFxViews views={0};
    CupBootStartServices boot={0};
    refuse=1;
    assert(!cup_original_screen_fx_sd_mount(&file,19,&wrapper,1,&cache,&views,&boot));
    assert(opened==2 && mounted==1 && closed==1 && !boot.textures);
    refuse=0;
    assert(cup_original_screen_fx_sd_mount(&file,19,&wrapper,1,&cache,&views,&boot));
    assert(opened==3 && mounted==2 && closed==1 && boot.textures==&cache);
    return 0;
}
""",encoding="ascii")
            subprocess.run(["cc","-std=gnu11","-Wall","-Wextra","-Werror","-I",base/"native",
                            "-I",base/"platform","-isystem",sdk,c,fixture,"-o",run],check=True)
            subprocess.run([run],check=True)
