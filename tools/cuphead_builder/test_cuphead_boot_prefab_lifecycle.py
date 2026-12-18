import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder.cuphead_player_template_native import run_private_arm11


NATIVE=Path(__file__).with_name("native")
UNITS=("cuphead_boot_prefab_lifecycle.c","cuphead_scene_membership.c")
SOURCE=r"""
#include "cuphead_boot_prefab_lifecycle.h"
#include "cuphead_boot_renderer_setup.h"
#include "cuphead_object_arena.h"
#include "cuphead_scene_membership.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"

static _Alignas(8) unsigned char arena[2048];
static unsigned char *actor,*renderer,*owner;
static unsigned char *components[3];
static unsigned mode,seen;
static const CupBootOrderedAwakeRow first[]={{2,0x02000af9u},{1,0x020003edu}};
static const CupBootOrderedAwakeRow second[]={{1,0x020003edu},{2,0x02000af9u}};
static const CupBootOrderedAwakeRow invalid[]={{2,0x02000af9u},{2,0x02000af9u}};
static const CupBootOrderedAwakePlan plan_first={first,2},plan_second={second,2},bad={invalid,2};
static CupBootOrderedAwakeServices services;
static int boot(void *ctx,unsigned char *p)
{
    if (ctx!=&mode || p!=actor || seen!=(mode==0 ? 8u : mode>=3 ? 86u : 0u)) return 0;
    seen=seen*10u+3u;
    return 1;
}
static int disable(void *ctx,unsigned char *p,uint32_t enabled)
{
    return ctx==&mode && p==renderer && enabled==0u;
}
static int render(void *ctx,unsigned char *p,uint32_t slot,uint32_t tag)
{
    if (ctx!=&mode || p!=renderer || slot!=2 || tag!=CUP_BOOT_RENDERER ||
        seen!=(mode==1 ? 3u : 0u) ||
        cup_boot_prefab_run_ordered_awake(cup_rt_generation(),actor,renderer,components,3,&plan_first,
            &services,boot,&mode))
        return 0;
    seen=seen*10u+8u;
    if (mode==4) return cup_u_set_behaviour_enabled_scoped(renderer,CUP_BOOT_RENDERER,0,disable,&mode);
    return mode!=2 || cup_u_publish_gameobject_active_self(owner,0);
}
static int enable(void *ctx,unsigned char *p,uint32_t slot,uint32_t tag)
{
    if (ctx!=&mode || p!=renderer || slot!=2 || tag!=CUP_BOOT_RENDERER || seen!=8u)
        return 0;
    seen=86u;
    return 1;
}
static int order(const CupSceneComponentRow *x,uint32_t n,uint32_t *out,void *ctx)
{
    (void)x;(void)ctx;
    for (uint32_t i=0;i<n;++i) out[i]=i;
    return 1;
}
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    unsigned char *t=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
    actor=cup_rt_new(0x020003edu,8);
    renderer=cup_rt_new(CUP_BOOT_RENDERER,8);
    if (!owner || !t || !actor || !renderer) return 2;
    components[0]=t;components[1]=actor;components[2]=renderer;
    const CupTransformPoseWords identity={{0,0,0},{0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}};
    const CupPrefabOwnerBoot root={owner,t,UINT32_MAX,1,CUP_U_TRANSFORM_PLAIN,0,&identity};
    const CupPrefabComponentBoot registered[]={{t,0},{actor,0},{renderer,0}};
    const CupSceneMembershipComponent live[]={{t,t,0},{actor,t,0},{renderer,t,0}};
    const CupSceneWorldRoot world={t,live,3};
    if (!cup_u_register_prefab_structure(&root,1,registered,3) ||
        !cup_u_scene_membership_publish_world(g,&world,1,order,0))
        return 3;
    services=(CupBootOrderedAwakeServices){&mode,render};
    if (cup_boot_prefab_run_ordered_awake(g,actor,renderer,components,3,&bad,&services,boot,&mode) || seen ||
        !cup_boot_prefab_run_ordered_awake(g,actor,renderer,components,3,&plan_first,&services,boot,&mode) || seen!=83)
        return 4;
    mode=1;seen=0;
    if (!cup_boot_prefab_run_ordered_awake(g,actor,renderer,components,3,&plan_second,&services,boot,&mode) || seen!=38)
        return 5;
    mode=2;seen=0;
    if (cup_boot_prefab_run_ordered_awake(g,actor,renderer,components,3,&plan_first,&services,boot,&mode) || seen!=8)
        return 6;
    const CupAuthoredBehaviour flags[]={{actor,0x020003edu,0},{renderer,CUP_BOOT_RENDERER,1}};
    if (!cup_u_publish_gameobject_active_self(owner,1) ||
        !cup_u_restore_authored_behaviour_batch(g,flags,2)) return 7;
    static const CupBootOrderedAwakeRow rows[]={{2,CUP_BOOT_RENDERER},{2,CUP_BOOT_RENDERER},
        {1,0x020003edu},{1,0x020003edu}};
    static const uint8_t events[]={CUP_BOOT_LIFECYCLE_AWAKE,CUP_BOOT_LIFECYCLE_ON_ENABLE,
        CUP_BOOT_LIFECYCLE_AWAKE,CUP_BOOT_LIFECYCLE_ON_ENABLE};
    static const uint8_t misordered[]={CUP_BOOT_LIFECYCLE_ON_ENABLE,CUP_BOOT_LIFECYCLE_AWAKE,
        CUP_BOOT_LIFECYCLE_AWAKE};
    static const uint8_t duplicate[]={CUP_BOOT_LIFECYCLE_AWAKE,CUP_BOOT_LIFECYCLE_AWAKE,
        CUP_BOOT_LIFECYCLE_AWAKE};
    const CupBootOrderedAwakePlan first_three={rows,3},all={rows,4};
    const CupBootActivationPlan bad_order={&first_three,misordered},bad_duplicate={&first_three,duplicate},
        interleaved={&first_three,events},disabled_enable={&all,events};
    mode=3;seen=0;
    if (cup_boot_prefab_run_activation(g,actor,renderer,components,3,&bad_order,&services,enable,boot,&mode) ||
        cup_boot_prefab_run_activation(g,actor,renderer,components,3,&bad_duplicate,&services,enable,boot,&mode) ||
        seen) return 8;
    if (!cup_boot_prefab_run_activation(g,actor,renderer,components,3,&interleaved,&services,enable,boot,&mode) ||
        seen!=863u) return 9;
    seen=0;
    if (cup_boot_prefab_run_activation(g,actor,renderer,components,3,&disabled_enable,&services,enable,boot,&mode) ||
        seen!=863u) return 10;
    mode=4;seen=0;
    uint32_t authored=0,current=1;
    if (cup_boot_prefab_run_activation(g,actor,renderer,components,3,&interleaved,&services,enable,boot,&mode) ||
        seen!=8u || !cup_u_read_authored_behaviour_enabled(renderer,&authored) || authored!=1 ||
        !cup_u_read_current_behaviour_enabled(renderer,&current) || current!=0) return 11;
    return 0;
}
"""


class BootPrefabLifecycleTests(unittest.TestCase):
    def test_host_dispatch_keeps_supplied_order_and_checks_activation(self):
        cc=shutil.which("cc")
        if not cc or os.name=="nt":
            self.skipTest("requires host C compiler")
        with tempfile.TemporaryDirectory() as d:
            source,exe=Path(d)/"fixture.c",Path(d)/"fixture"
            source.write_text(SOURCE,encoding="ascii")
            subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror","-no-pie","-fsanitize=undefined",
                            "-fno-sanitize-recover=undefined","-I",str(NATIVE),str(source),
                            *(str(NATIVE/n) for n in (*UNITS,"cuphead_object_arena.c","cuphead_unity_objects.c")),
                            "-o",str(exe)],check=True)
            subprocess.run([str(exe)],check=True)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11 compiler")
    def test_arm11_dispatch_keeps_supplied_order_and_checks_activation(self):
        run_private_arm11(SOURCE,os.environ["ARM11_CC"],extra_sources=UNITS)
