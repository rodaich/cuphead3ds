import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

ROOT=Path(__file__).parent
PLATFORM=ROOT/"platform"
NATIVE=ROOT/"native"
SDK_HEADER="#define SYSCLOCK_ARM11 (16756991u * 16u)\n"
FIXTURE=r'''
#include <assert.h>
#include "cuphead_device_boot_clock_3ds.h"

static CupOriginalDeviceBoot boot;
static CupDeviceBootClock3ds clock;
static CupStartFxAnimation delta;
static uint32_t gen=8,calls,mode,expected=0x3a8313d4u;
static int live;
static uint64_t ticks=268111856u,elapsed=268123u;

uint32_t cup_rt_generation(void) { return gen; }

int cup_original_device_boot_read_frame_timing(const CupOriginalDeviceBoot *d,
    uint32_t generation,uint32_t frame,CupDeviceBootFrameTiming *out)
{
    if (d!=&boot || generation!=gen || !live || frame!=d->timing_frame) return 0;
    *out=(CupDeviceBootFrameTiming){ticks,elapsed};
    return 1;
}

static int policy(void *ctx,uint32_t generation,uint32_t epoch,uint32_t frame,
                  uint32_t unscaled,uint32_t *out)
{
    uint32_t untouched=7;
    assert(ctx==&calls && generation==gen && epoch==boot.timing_epoch && frame==boot.timing_frame);
    assert(unscaled==expected);
    assert(!delta.delta_time(delta.context,&untouched) && untouched==7);
    ++calls;
    if (mode==1) return 0;
    if (mode==2) *out=0x7fc00000u;
    else if (mode==3) *out=0xbf800000u;
    else if (mode==4) { *out=0; ++ticks; }
    else if (mode==5) { *out=0; ++gen; }
    else if (mode==6) { *out=0; ++boot.timing_epoch; }
    else if (mode==7) *out=0x80000000u;
    else if (mode==8) { *out=0; ++boot.timing_frame; }
    else *out=unscaled;
    return 1;
}

int main(void)
{
    assert(!cup_device_boot_clock_3ds_bind(&clock,&boot,gen+1,policy,&calls,&delta));
    assert(cup_device_boot_clock_3ds_bind(&clock,&boot,gen,policy,&calls,&delta));
    assert(!cup_device_boot_clock_3ds_bind(&clock,&boot,gen,policy,&calls,&delta));
    uint32_t value=67;
    assert(!delta.delta_time(delta.context,&value) && value==67);
    live=1;
    boot.timing_epoch=3;
    boot.timing_frame=1;
    boot.session.phase=CUP_ORIGINAL_BOOT_TITLE;
    assert(!delta.delta_time(delta.context,&value) && !calls && value==67);
    boot.session.phase=CUP_ORIGINAL_BOOT_OPENING;
    assert(delta.delta_time(delta.context,&value) && value==expected && calls==1);
    assert(delta.delta_time(delta.context,&value) && calls==1);
    boot.timing_epoch=4;
    assert(!delta.delta_time(delta.context,&value) && calls==1);
    boot.timing_epoch=3;
    boot.timing_frame=2;
    value=67;
    for (mode=1;mode<=6;++mode) {
        assert(!delta.delta_time(delta.context,&value) && value==67);
        gen=8;
        ticks=268111856u;
        boot.timing_epoch=3;
    }
    mode=7;
    assert(delta.delta_time(delta.context,&value) && value==0x80000000u);
    boot.timing_frame=1;
    assert(!delta.delta_time(delta.context,&value));
    boot.timing_frame=3;
    expected=0;
    elapsed=0;
    value=67;
    mode=8;
    assert(!delta.delta_time(delta.context,&value) && value==67);
    mode=0;
    boot.timing_frame=3;
    assert(delta.delta_time(delta.context,&value) && !value);
    return 0;
}
'''


class DeviceBootClock3dsTests(unittest.TestCase):
    def test_exact_hardware_scale_and_live_scope(self):
        compiler=shutil.which("cc")
        if os.name=="nt" or not compiler:
            self.skipTest("requires a host C compiler")
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            (d/"3ds").mkdir()
            (d/"3ds/os.h").write_text(SDK_HEADER,encoding="ascii")
            fixture=d/"fixture.c"
            fixture.write_text(FIXTURE,encoding="ascii")
            exe=d/"fixture"
            subprocess.run([compiler,"-std=c11","-O2","-Wall","-Wextra","-Werror","-fsanitize=undefined",
                            "-I",str(d),"-I",str(PLATFORM),"-I",str(NATIVE),str(fixture),
                            str(PLATFORM/"cuphead_device_boot_clock_3ds.c"),"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)
