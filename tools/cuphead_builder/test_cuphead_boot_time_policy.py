import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from .cuphead_stage_timing import opening_time_source

NATIVE=Path(__file__).with_name("native")
FIXTURE=r'''
#include <assert.h>
#include "cuphead_boot_time_policy.h"

static CupBootTimePolicy p;
static uint32_t g=5,e=2,calls,mode;
uint32_t cup_rt_generation(void) { return g; }
uint32_t cup_u_scene_membership_world_epoch(uint32_t generation) { return generation==g?e:0; }

static int effective(void *context,uint32_t gen,uint32_t epoch,uint32_t frame,
                     uint32_t *scale,uint32_t *limit)
{
    uint32_t out=7;
    assert(context==&calls && gen==g && epoch==e && frame==1);
    assert(!cup_boot_time_policy_sample(&p,g,e,frame,0,&out) && out==7);
    ++calls;
    *scale=mode==1?0:cup_original_boot_time_authored.scale;
    *limit=mode==2?0:cup_original_boot_time_authored.maximum_seconds;
    if (mode==3) ++g;
    if (mode==4) ++e;
    return mode!=5;
}

int main(void)
{
    uint32_t out=7;
    assert(!cup_boot_time_policy_bind(&p,g+1,effective,&calls));
    assert(cup_boot_time_policy_bind(&p,g,effective,&calls));
    assert(!cup_boot_time_policy_bind(&p,g,effective,&calls));
    const uint32_t cap=cup_original_boot_time_authored.maximum_seconds;
    assert(!cup_boot_time_policy_sample(&p,g,e,0,0,&out) && out==7 && !calls);
    assert(!cup_boot_time_policy_sample(&p,g,e+1,1,0,&out) && out==7 && !calls);
    assert(!cup_boot_time_policy_sample(&p,g,e,1,cap+1,&out) && out==7 && !calls);
    assert(!cup_boot_time_policy_sample(&p,g,e,1,0x7fc00000u,&out) && out==7 && !calls);
    assert(cup_boot_time_policy_sample(&p,g,e,1,cap,&out) && out==cap && calls==1);
    assert(cup_boot_time_policy_sample(&p,g,e,1,1,&out) && out==1 && calls==2);
    for (mode=1;mode<=5;++mode) {
        out=7;
        assert(!cup_boot_time_policy_sample(&p,g,e,1,0,&out) && out==7);
        g=5;
        e=2;
    }
    assert(calls==7);
    return 0;
}
'''


class BootTimePolicyTests(unittest.TestCase):
    def run_policy(self,unit):
        cc=shutil.which("cc")
        if not cc or os.name=="nt":
            self.skipTest("requires host C compiler")
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            auth=folder/"auth.c"
            auth.write_text(unit,encoding="ascii")
            fixture=folder/"case.c"
            fixture.write_text(FIXTURE,encoding="ascii")
            exe=folder/"test"
            subprocess.run([cc,"-std=c11","-O2","-Wall","-Wextra","-Werror","-fsanitize=undefined",
                            "-I",str(NATIVE),str(fixture),str(auth),str(NATIVE/"cuphead_boot_time_policy.c"),
                            "-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    def test_refuses_unobserved_engine_modes(self):
        self.run_policy('#include "cuphead_boot_time_policy.h"\n'
                        'const CupBootTimeAuthored cup_original_boot_time_authored='
                        '{0x3ca3d70a,0x3e800000,0x3f800000,0x3d000000};\n')

    @unittest.skipUnless(os.environ.get("CUPHEAD_ORIGINAL_INSTALL_ROOT"),"requires private original installation")
    def test_original_unity_time_manager(self):
        self.run_policy(opening_time_source(Path(os.environ["CUPHEAD_ORIGINAL_INSTALL_ROOT"])))
