import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from .cuphead_stage_timing import opening_time_source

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
static CupDeviceOpeningClock3ds mounted;
static CupOriginalDeviceBootServices services;
static uint32_t gen=8,calls,mode,expected=0x3a8313d4u;
static int live;
static uint64_t ticks=268111856u,elapsed=268123u;

uint32_t cup_rt_generation(void) { return gen; }
uint32_t cup_u_scene_membership_world_epoch(uint32_t g) { return g==gen?boot.timing_epoch:0; }

static int effective(void *context,uint32_t g,uint32_t e,uint32_t f,uint32_t *scale,uint32_t *cap)
{
    assert(context==&services && g==gen && e==boot.timing_epoch && f==boot.timing_frame);
    assert(!cup_device_opening_clock_3ds_unmount(&mounted));
    *scale=mode?0:cup_original_boot_time_authored.scale;
    *cap=cup_original_boot_time_authored.maximum_seconds;
    return 1;
}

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

    services.pipeline.boot.clock=delta; /* reject replacing a live owner */
    assert(!cup_device_opening_clock_3ds_mount(&mounted,&boot,&services,gen,effective,&services));
    assert(!mounted.owner && services.pipeline.boot.clock.context==&clock);
    services.pipeline.boot.clock=(CupStartFxAnimation){0};
    assert(!cup_device_opening_clock_3ds_mount(&mounted,&boot,&services,gen+1,effective,&services));
    assert(!mounted.owner && !services.pipeline.boot.clock.context);
    assert(cup_device_opening_clock_3ds_mount(&mounted,&boot,&services,gen,effective,&services));
    CupStartFxAnimation bridge=services.pipeline.boot.clock;
    assert(bridge.context==&mounted.clock && bridge.delta_time);
    elapsed=268123u;
    boot.timing_frame=4;
    mode=1;
    value=67;
    assert(!bridge.delta_time(bridge.context,&value) && value==67);
    mode=0;
    assert(bridge.delta_time(bridge.context,&value) && value==0x3a8313d4u);
    CupDeviceOpeningClock3ds copy=mounted;
    assert(!cup_device_opening_clock_3ds_unmount(&copy));
    boot.input_scope_busy=1;
    assert(!cup_device_opening_clock_3ds_unmount(&mounted));
    boot.input_scope_busy=0;
    services.pipeline.boot.clock=delta;
    assert(!cup_device_opening_clock_3ds_unmount(&mounted));
    services.pipeline.boot.clock=bridge;
    assert(cup_device_opening_clock_3ds_unmount(&mounted));
    assert(!services.pipeline.boot.clock.context && !services.pipeline.boot.clock.delta_time);
    assert(cup_device_opening_clock_3ds_unmount(&mounted));
    assert(!bridge.delta_time(bridge.context,&value));
    return 0;
}
'''


class DeviceBootClock3dsTests(unittest.TestCase):
    def run_clock(self, authored_source):
        compiler=shutil.which("cc")
        if os.name=="nt" or not compiler:
            self.skipTest("requires a host C compiler")
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            (d/"3ds").mkdir()
            (d/"3ds/os.h").write_text(SDK_HEADER,encoding="ascii")
            fixture=d/"fixture.c"
            fixture.write_text(FIXTURE,encoding="ascii")
            auth=d/"time-manager.c"
            auth.write_text(authored_source,encoding="ascii")
            exe=d/"fixture"
            subprocess.run([compiler,"-std=c11","-O2","-Wall","-Wextra","-Werror","-fsanitize=undefined",
                            "-I",str(d),"-I",str(PLATFORM),"-I",str(NATIVE),str(fixture),
                            str(PLATFORM/"cuphead_device_boot_clock_3ds.c"),
                            str(NATIVE/"cuphead_boot_time_policy.c"),str(auth),"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    def test_exact_hardware_scale_and_live_scope(self):
        self.run_clock('#include "cuphead_boot_time_policy.h"\n'
                       'const CupBootTimeAuthored cup_original_boot_time_authored='
                       '{0x3ca3d70a,0x3e800000,0x3f800000,0x3d000000};\n')

    @unittest.skipUnless(os.environ.get("CUPHEAD_ORIGINAL_INSTALL_ROOT"),"requires private original installation")
    def test_mounts_the_original_authored_time_manager(self):
        self.run_clock(opening_time_source(Path(os.environ["CUPHEAD_ORIGINAL_INSTALL_ROOT"])))
