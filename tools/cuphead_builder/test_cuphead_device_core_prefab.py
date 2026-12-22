import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from .cuphead_boot_asset_databases import emit
from .cuphead_player_template_native import run_private_arm11
from .test_cuphead_boot_asset_databases import fixture_plan


NATIVE=Path(__file__).resolve().with_name("native")
PLATFORM=NATIVE.parent/"platform"
UNITS=("cuphead_managed_string.c","../platform/cuphead_boot_asset_databases.c",
       "../platform/cuphead_device_core_prefab.c")

FIXTURE=r"""
#include "../platform/cuphead_device_core_prefab.h"
#include "cuphead_boot_asset_loader.h"
#include "cuphead_boot_renderer_setup.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"

static _Alignas(8) unsigned char arena[32768];
static CupDeviceCorePrefab state;
static CupBootPrefabResourceServices wired;
static unsigned char *components[5],*owners[1],*renderer;
static uint8_t exclusions[5];
static unsigned seen;
static uint32_t expected_checkpoint;

int cup_boot_prefab_bind_source_resource(uint32_t g,const CupBootPrefabResourceServices *s)
{
    if (g!=cup_rt_generation() || wired.restore || !s || !s->restore ||
        !s->awake.dispatch_lifecycle) return 0;
    wired=*s;
    return 1;
}

static int restore(void *cookie,uint32_t g,uint32_t checkpoint,unsigned char *prototype,unsigned char *const *o,
    uint32_t on,unsigned char *const *c,uint32_t n,uint8_t *e)
{
    if (cookie!=&seen || checkpoint!=expected_checkpoint || g!=cup_rt_generation() || prototype!=owners[0] ||
        o!=owners || on!=1u || c!=components || n!=5u) return 0;
    for (uint32_t i=0;i<n;++i) e[i]=0;
    return 1;
}

CupBootLoaderAwake cup_aot_boot_asset_loader_awake(uint32_t g,unsigned char *receiver)
{
    uint32_t i=seen+2u;
    if (g!=cup_rt_generation() || i>=5u || receiver!=components[i]) return CUP_BOOT_LOADER_FAULT;
    if (i<4u && !(receiver[0]|receiver[1]|receiver[2]|receiver[3])) return CUP_BOOT_LOADER_FAULT;
    if (i==4u && (receiver[0]|receiver[1]|receiver[2]|receiver[3])) return CUP_BOOT_LOADER_FAULT;
    ++seen;
    return CUP_BOOT_LOADER_PUBLISHED;
}

static int other_awake(void *cookie,unsigned char *p,uint32_t i,uint32_t tag)
{
    if (cookie!=&seen || p!=renderer || i || tag!=CUP_BOOT_RENDERER || seen!=3u) return 0;
    ++seen;
    return 1;
}

static int other_enable(void *cookie,unsigned char *p,uint32_t i,uint32_t tag)
{
    if (cookie!=&seen || p!=renderer || i || tag!=CUP_BOOT_RENDERER || seen!=4u) return 0;
    ++seen;
    return 1;
}

static int invoke(void *cookie,unsigned char *receiver)
{
    return cookie==&seen && receiver==owners[0] && seen==5u;
}

/* This boundary fixture drives the same callbacks as the independently
 * tested registry/activation executor; it does not assert real Unity order. */
int cup_boot_prefab_run_activation(uint32_t g,unsigned char *cuphead,unsigned char *render,
    unsigned char *const *c,uint32_t n,const CupBootActivationPlan *a,
    const CupBootOrderedAwakeServices *s,CupBootInvokeLifecycle enable,
    CupBootCloneInvokeCuphead head,void *ticket)
{
    if (g!=cup_rt_generation() || cuphead!=owners[0] || render!=renderer ||
        c!=components || n!=5u) return 0;
    for (uint32_t i=0;i<a->receivers->count;++i) {
        const CupBootOrderedAwakeRow r=a->receivers->rows[i];
        CupBootInvokeLifecycle f=a->events[i]?enable:s->invoke_component;
        if (!f(s->context,c[r.slot],r.slot,r.tag)) return 0;
    }
    return head(ticket,cuphead);
}

int main(void)
{
    static const CupBootOrderedAwakeRow rows[]={
        {2,CUP_BOOT_ATLAS_LOADER},{3,CUP_BOOT_MUSIC_LOADER},{4,CUP_BOOT_TEXTURE_LOADER},
        {0,CUP_BOOT_RENDERER},{0,CUP_BOOT_RENDERER}};
    static const uint8_t events[]={0,0,0,0,1};
    static const CupBootOrderedAwakePlan order={rows,5};
    static const CupBootActivationPlan activation={&order,events};
    static const CupDeviceCorePrefabServices ops={
        .source={.restore=restore,.restore_context=&seen},.activation=&activation,
        .ordered={&seen,other_awake},.on_enable=other_enable
    };
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    const CupBootAssetDbFixup *f=cup_original_boot_asset_databases.loaders;
    expected_checkpoint=cup_rt_allocation_checkpoint();
    owners[0]=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4u);
    components[0]=renderer=cup_rt_new(CUP_BOOT_RENDERER,4u);
    if (!owners[0] || !cup_u_register(owners[0],owners[0])) return 4;
    for (uint32_t i=0;i<4u;++i) {
        unsigned char *component=components[f[i].index]=cup_rt_new(f[i].tag,f[i].payload_bytes);
        if (!component || !cup_u_register(component,owners[0])) return 5;
    }
    if (!owners[0] || !renderer || !cup_device_core_prefab_bind(&state,g,&ops) ||
        cup_device_core_prefab_bind(&state,g,&ops) ||
        wired.awake.dispatch_lifecycle(wired.awake.lifecycle_context,g,owners[0],owners,1,components,5,invoke,&seen))
        return 2;
    if (!wired.restore(wired.restore_context,g,expected_checkpoint,owners[0],owners,1,components,5,exclusions) ||
        seen || !state.databases.owner ||
        wired.awake.dispatch_lifecycle(wired.awake.lifecycle_context,g+1,owners[0],owners,1,components,5,invoke,&seen) ||
        !wired.awake.dispatch_lifecycle(wired.awake.lifecycle_context,g,owners[0],owners,1,components,5,invoke,&seen) ||
        seen!=5u || state.prepared_components ||
        wired.awake.dispatch_lifecycle(wired.awake.lifecycle_context,g,owners[0],owners,1,components,5,invoke,&seen))
        return 3;
    return 0;
}
"""


class DeviceCorePrefabTests(unittest.TestCase):
    @unittest.skipUnless(os.name!="nt" and shutil.which("cc"),"requires host C compiler")
    def test_resource_mount_hydrates_before_ordered_loader_awake(self):
        with TemporaryDirectory() as d:
            fixture=Path(d)/"fixture.c"
            fixture.write_text(emit(fixture_plan())+FIXTURE,encoding="ascii")
            exe=Path(d)/"fixture"
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-fsanitize=undefined",
                            "-fno-sanitize-recover=undefined","-no-pie","-I",str(NATIVE),
                            str(fixture),*(str(NATIVE/n) for n in (*UNITS,"cuphead_object_arena.c",
                                "cuphead_unity_objects.c")),"-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 toolchain")
    def test_resource_mount_on_arm11(self):
        run_private_arm11(emit(fixture_plan())+FIXTURE,os.environ["ARM11_CC"],extra_sources=UNITS)
