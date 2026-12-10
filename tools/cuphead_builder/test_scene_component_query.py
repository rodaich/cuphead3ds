"""ARM11 reference-array test for complete, ordered engine scene enumeration."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import test_cuphead_fixed_time as arm


class SceneComponentQueryTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_membership_order_exclusions_and_stale_scene_arm11(self):
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as folder:
            work=Path(folder)
            c=work/"main.c"
            c.write_text("""
#include "cuphead_scene_component_query.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_create.h"
#define T CUP_NATIVE_TRANSFORM
#define TAG 0x02d019a0u
#define CTRL 0x02001234u
#define VARIANT 0x02001235u
#define CHECK(x) do { if (!(x)) return __LINE__; } while(0)
static _Alignas(8) unsigned char mem[2048];
static int allowed(uint32_t tag) { return tag==CTRL || tag==VARIANT; }
static unsigned queries, complete=1;
static int enumerate(int (*accept)(uint32_t),const CupSceneComponentRow **rows,
                     uint32_t *count,void *context) {
    unsigned char *unexpected=0;
    if (accept!=allowed || !context || cup_u_bind_scene_enumerator(0,0) ||
        cup_u_find_active_components(allowed,TAG,&unexpected))
        return 0;
    ++queries;
    if (complete==CUP_SCENE_QUERY_NULL) {
        *rows=0;
        *count=0;
        return complete;
    }
    *rows=context;
    *count=5;
    return complete;
}
static unsigned char *object(uint32_t n) {
    unsigned char *o=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
    if (!o || !cup_u_register(o,o) || !cup_u_publish_gameobject_active_self(o,n)) return 0;
    return o;
}
static unsigned char *component(unsigned char *o,uint32_t t) {
    unsigned char *p=cup_rt_new(t,4);
    return p && cup_u_register(p,o) ? p : 0;
}
static uint32_t ref(unsigned char *arr,unsigned i) {
    const unsigned char *a=cup_rt_array_reference_slot(arr,TAG,i);
    return a ? (uint32_t)a[0]|(uint32_t)a[1]<<8|(uint32_t)a[2]<<16|(uint32_t)a[3]<<24 : 0u;
}
int main(void) {
    CHECK(cup_rt_bind_arena(mem,sizeof mem));
    uint32_t gen=cup_rt_generation();
    unsigned char *a=object(1), *b=object(1), *off=object(0), *child=object(1);
    CHECK(a && b && off && child);
    unsigned char *ta=component(a,T), *tb=component(b,T), *top=component(off,T), *tc=component(child,T);
    unsigned char *p=component(a,CTRL), *q=component(b,VARIANT), *r=component(child,CTRL);
    unsigned char *h=component(a,VARIANT), *asset=cup_rt_new(CTRL,4);
    CHECK(ta && tb && top && tc && p && q && r && h && asset);
    CHECK(cup_u_publish_transform_parent(ta,0,T) && cup_u_publish_transform_parent(tb,0,T));
    CHECK(cup_u_publish_transform_parent(top,0,T) && cup_u_publish_transform_parent(tc,top,T));
    CupSceneComponentRow rows[]={{q,tb,1,0},{asset,0,0,0},{h,ta,1,1},{r,tc,1,0},{p,ta,1,0}};
    unsigned char *arr=0;
    CHECK(!cup_u_find_active_components(allowed,TAG,&arr) && !arr);
    CHECK(cup_u_bind_scene_enumerator(enumerate,rows));
    CHECK(cup_u_find_active_components(allowed,TAG,&arr) && queries==1);
    unsigned char *original=arr;
    complete=0;
    CHECK(!cup_u_find_active_components(allowed,TAG,&arr) && queries==2 && arr==original);
    complete=1;
    uint32_t count=70;
    CHECK(!cup_rt_read_mapped_array_count(arr,TAG,8,0,&count) && count==70);
    CHECK(cup_rt_read_mapped_array_count(arr,TAG,4,0,&count) && count==2);
    CHECK(ref(arr,0)==(uint32_t)(uintptr_t)q && ref(arr,1)==(uint32_t)(uintptr_t)p && !ref(arr,2));
    CHECK(cup_u_publish_gameobject_active_self(off,1));
    CHECK(cup_u_materialize_active_components(rows,5,gen,TAG,allowed,&arr));
    CHECK(ref(arr,0)==(uint32_t)(uintptr_t)q && ref(arr,1)==(uint32_t)(uintptr_t)r
          && ref(arr,2)==(uint32_t)(uintptr_t)p && !ref(arr,3));
    unsigned char *old=arr;
    rows[4].transform=tb;
    CHECK(!cup_u_materialize_active_components(rows,5,gen,TAG,allowed,&arr) && arr==old);
    rows[4].transform=ta;
    rows[4].component=h;
    CHECK(!cup_u_materialize_active_components(rows,5,gen,TAG,allowed,&arr) && arr==old);
    rows[4].component=p;
    CHECK(cup_u_finalize_destroy(b));
    CHECK(!cup_u_materialize_active_components(rows,5,gen,TAG,allowed,&arr) && arr==old);
    CHECK(cup_u_materialize_active_components(0,0,gen,TAG,allowed,&arr));
    CHECK(arr && cup_rt_typeof(arr)==TAG && !ref(arr,0));
    CHECK(cup_rt_read_mapped_array_count(arr,TAG,4,0,&count) && count==0);
    unsigned char *lookalike=cup_rt_new(TAG,4);
    CHECK(lookalike && !cup_rt_read_mapped_array_count(lookalike,TAG,4,0,&count) && count==0);
    complete=CUP_SCENE_QUERY_NULL;
    CHECK(cup_u_find_active_components(allowed,TAG,&arr) && !arr && queries==3);
    CHECK(cup_rt_bind_arena(mem,sizeof mem));
    old=arr;
    CHECK(!cup_u_find_active_components(allowed,TAG,&arr) && queries==3 && arr==old);
    CHECK(!cup_u_materialize_active_components(0,0,gen,TAG,allowed,&arr) && arr==old);
    return 0;
}
""",encoding="ascii")
            ld=work/"proof.ld"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            elf=work/"proof.elf"
            inputs=("cuphead_scene_component_query.c","cuphead_object_arena.c","cuphead_unity_objects.c")
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm","-mfloat-abi=hard",
                            "-mfpu=vfp","-ffreestanding","-nostdlib","-O2","-Wall","-Wextra","-Werror",
                            f"-Wl,-e,main,-T,{ld}","-I",str(native),str(c),
                            *(str(native/s) for s in inputs),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
