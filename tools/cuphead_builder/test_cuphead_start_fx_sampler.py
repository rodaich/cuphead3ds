import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder.cuphead_start_fx_sampler_source import emit_sampler_catalog,settings


class OpeningSamplerSettings(unittest.TestCase):
    def test_ordered_wrapper_resolves_original_modes_and_preserves_bias(self):
        row=settings({"m_ColorSpace":1,"m_TextureSettings":dict(m_FilterMode=2,m_Aniso=1,
                     m_WrapU=3,m_WrapV=1,m_WrapW=0,m_MipBias=-0.0)})
        self.assertEqual(row["mip_bias_bits"],0x80000000)
        self.assertIsNone(settings({"m_ColorSpace":1,"m_TextureSettings":{}}))
        digest="a"*64
        generated=emit_sampler_catalog(dict(bundle_sha256=digest,rows=[{"sampler":row}]))
        with self.assertRaisesRegex(ValueError,"start_fx_sampler_unverified"):
            emit_sampler_catalog(dict(bundle_sha256=digest,rows=[{"sampler":None}]))
        if shutil.which("cc"):
            with tempfile.TemporaryDirectory() as tmp:
                d=Path(tmp)
                (d/"catalog.c").write_text(generated)
                (d/"test.c").write_text(r'''
#include "cuphead_start_fx_sampler.h"
#include <assert.h>
#include <string.h>
static const char hash[]="aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
static unsigned char tex;
int cup_start_fx_payload_texture_index(const CupStartFxPayload *p,const unsigned char *t,uint32_t *i){
    if (!p || t!=&tex) return 0;
    *i=0;
    return 1;
}
int main(void){
    CupStartFxPayloadCatalog bank={hash,0,1,0};
    CupStartFxPayload payload={.catalog=&bank};
    CupStartFxSamplerRow row={0};
    assert(cup_start_fx_read_sampler(&payload,&tex,&row));
    assert(row.mip_bias_bits==0x80000000 && row.color_space==1);
    CupOpeningSampler view={0};
    assert(cup_start_fx_apply_sampler(&row,&view));
    assert(view.wrap_u==CUP_OPENING_MIRROR_ONCE && view.wrap_v==CUP_OPENING_CLAMP &&
           view.min_filter==CUP_OPENING_LINEAR && view.mag_filter==CUP_OPENING_LINEAR &&
           view.mip_filter==CUP_OPENING_LINEAR);
    row.aniso=8; view.wrap_u=99;
    assert(!cup_start_fx_apply_sampler(&row,&view) && view.wrap_u==99);
    bank.bundle_sha256="other";
    assert(!cup_start_fx_read_sampler(&payload,&tex,&row) && row.aniso==8);
    return 0;
}
''')
                native=Path(__file__).with_name("native")
                subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",*([] if os.name=="nt" else ["-fsanitize=undefined"]),
                                "-I",str(native),str(native/"cuphead_start_fx_sampler.c"),
                                str(d/"catalog.c"),str(d/"test.c"),"-o",str(d/("test.exe" if os.name=="nt" else "test"))],check=True)
                subprocess.run([str(d/("test.exe" if os.name=="nt" else "test"))],check=True)
