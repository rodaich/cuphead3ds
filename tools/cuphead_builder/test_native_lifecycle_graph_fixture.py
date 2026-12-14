"""Authored graph lifecycle integration fixture, executed as host and ARM11 code."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest
import cuphead_arm11_aot as aot
from test_native_prototype_fixture import generated

NATIVE = Path(__file__).resolve().parent / "native"

def callback_source():
    methods, fields, types = {}, {}, {}
    for node, name in ((1,"Example.Root"),(2,"Example.Child")):
        tag=f"0x0200000{node}"
        types[tag]=name
        field={"kind":"metadata_token","table":"Field","rid":node,
               "symbol":name+"::state","declaring_type_token":tag}
        fields[f"0x0400000{node}"]={"owner":name,"owner_token":tag,"symbol":name+"::state",
                                      "signature_hex":"0609","offset":0,"object_size":8}
        for event in range(1,7):
            token=0x06000900 + node*16 + event
            ops=[("ldarg.0",None),("ldarg.0",None),("ldfld",field),
                 ("ldc.i4",event),("add",None),("stfld",field),("ret",None)]
            methods[token]={"type":name,"name":"Callback","declaring_type_token":tag,
                            "signature_hex":"200001","body_status":"decoded","exception_handlers":[],
                            "instructions":[{"offset":i,"opcode":op,"operand":arg}
                                            for i,(op,arg) in enumerate(ops)]}
    return aot.emit_c(methods,list(methods),fields=fields,ref_types=types)

DECLS = "\n".join("extern void "+aot.export_name(0x06000900 + n*16 + e)+"(unsigned char *);"
                  for n in (1,2) for e in range(1,7))
DISPATCH = "\n".join(f"case {n*16+e}: {aot.export_name(0x06000900 + n*16 + e)}(self); break;"
                      for n in (1,2) for e in range(1,7))

HARNESS = r"""
#include "cuphead_lifecycle.h"
typedef unsigned char byte;
#define ROOT UINT32_C(0x02000001)
#define CHILD UINT32_C(0x02000002)
#define CHECK(x,n) do { if (!(x)) return (n); } while (0)
_Alignas(8) static byte arena_storage[1024];
static CupLcRecord records[16];
static CupLcWorld world;
static byte active_key, inactive_key, path;
static byte *nested, *demo;
static unsigned events[256], event_count, capture_events, bad, nested_mode;
extern byte *cup_aot_06000801(byte *);
extern byte *cup_aot_06000802(byte *);
""" + DECLS + r"""
static uint32_t bits(const byte *p) {
    return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
}
static byte *ref(const byte *p) { return (byte *)(uintptr_t)bits(p+4); }
static void record(unsigned code) {
    if (!capture_events) return;
    if (event_count >= sizeof events / sizeof events[0]) {bad=1; return;}
    events[event_count++]=code;
}
static void callback(byte *self, unsigned e) {
    unsigned type=cup_rt_typeof(self)==ROOT ? 1 : 2;
    byte *other=ref(self);
    if (!other || cup_rt_typeof(other)!=(type==1?CHILD:ROOT) || ref(other)!=self) bad=1;
    record(type*16+e);
    if (type==1 && ((e==1 && nested_mode==1) || (e==5 && nested_mode==2))) {
        nested_mode=0;
        nested=cup_aot_06000801(&active_key);
        if (!nested || nested==self) bad=1;
        record(99); /* outer callback still on the stack */
    } else if (type==1 && e==1 && nested_mode==3) {
        nested_mode=0;
        if (!cup_lc_set_enabled(&world,self,0)) bad=1;
        record(99);
    }
    switch(type*16+e) {
""" + DISPATCH + r"""
    default: bad=1; break;
    }
}
static void awake(byte *p){callback(p,1);}
static void on_enable(byte *p){callback(p,2);}
static void start(byte *p){callback(p,3);}
static void fixed_update(byte *p){callback(p,4);}
static void update(byte *p){callback(p,5);}
static void on_disable(byte *p){callback(p,6);}
static const CupLcCallbacks handlers={awake,on_enable,start,fixed_update,update,on_disable};
static const CupRtGraphNode nodes[]={{ROOT,8,0},{CHILD,8,0}};
static const CupRtGraphRef refs[]={{0,4,1},{1,4,0}};
static const CupRtGraph graph={nodes,2,refs,2,0};
static const CupRtPrototype entries[]={{ROOT,&active_key,&graph},{ROOT,&inactive_key,&graph}};
static const CupLcNode enabled[]={{ROOT,CUP_LC_ROOT,1,1,&handlers},{CHILD,0,1,0,&handlers}};
static const CupLcNode inactive[]={{ROOT,CUP_LC_ROOT,0,1,&handlers},{CHILD,0,1,1,&handlers}};
static const CupLcPlan plans[]={{enabled,2},{inactive,2}};
byte *cup_rt_resource_load(uint32_t type, byte *p) {
    return (type==ROOT && p==&path) ? &active_key : 0;
}
static int reset(uint32_t bytes, uint32_t capacity) {
    event_count=bad=nested_mode=0; nested=0; capture_events=1;
    return cup_rt_bind_arena(arena_storage,bytes) &&
        cup_lc_init(&world,records,capacity) &&
        cup_lc_bind_prototypes(&world,entries,plans,2);
}
static int eq(const unsigned *expected, unsigned n) {
    if (bad || event_count!=n) return 0;
    for(unsigned i=0;i<n;++i) if(events[i]!=expected[i])return 0;
    event_count=0;
    return 1;
}
#define EXPECT(n,...) do { static const unsigned expected[]={__VA_ARGS__}; \
    CHECK(eq(expected,sizeof expected/sizeof expected[0]),n); } while (0)
int run_lifecycle(void) {
    CHECK(reset(sizeof arena_storage,16),1);
    byte *a=cup_aot_06000802(&path);
    CHECK(a && world.count==2 && cup_lc_is_active(&world,a),2);
    byte *b=ref(a);
    /* Disabled component still awakens; it does not enable or start. */
    EXPECT(3,17,33,18);
    CHECK(bits(a)==3 && bits(b)==1,4);
    CHECK(cup_lc_step(&world,2),5);
    EXPECT(6,19,20,20,21);
    CHECK(cup_lc_set_enabled(&world,b,1),7);
    EXPECT(8,34);
    CHECK(cup_lc_step(&world,1),9);
    EXPECT(10,35,20,36,21,37);
    CHECK(cup_lc_set_active(&world,a,0) && !cup_lc_is_active(&world,b),11);
    EXPECT(12,22,38);
    CHECK(cup_lc_step(&world,2) && !event_count,13);
    CHECK(cup_lc_set_active(&world,a,1),14);
    EXPECT(15,18,34);
    CHECK(cup_lc_step(&world,0),16);
    EXPECT(17,21,37); /* no second Awake/Start */
    byte *c=cup_aot_06000801(&inactive_key);
    CHECK(c && !cup_lc_is_active(&world,c) && !cup_lc_is_active(&world,ref(c))
          && !bits(c) && !bits(ref(c)) && !event_count,18);
    CHECK(cup_lc_set_active(&world,c,1),19);
    EXPECT(20,17,33,18,34);
    CHECK(cup_lc_step(&world,0),21);
    EXPECT(22,19,35,21,37,21,37);
    CHECK(!cup_lc_step(&world,CUP_LC_MAX_FIXED_STEPS+1) && !event_count,23);
    CHECK(!cup_lc_set_active(&world,0,1) && !cup_lc_set_enabled(&world,a,2)
          && !event_count,24);

    CHECK(reset(sizeof arena_storage,16),25);
    nested_mode=1;
    a=cup_aot_06000801(&active_key);
    CHECK(a && nested && world.count==4 && ref(a)!=ref(nested),26);
    /* Nested reconcile sees outer Awake in progress, so outer OnEnable
       cannot fire until the callback actually returns. */
    EXPECT(27,17,33,17,33,18,99,18);
    CHECK(cup_lc_step(&world,0),28);
    EXPECT(29,19,19,21,21);

    CHECK(reset(sizeof arena_storage,16),45);
    a=cup_aot_06000801(&active_key);
    EXPECT(46,17,33,18);
    nested_mode=2;
    CHECK(cup_lc_step(&world,0) && nested && world.count==4,47);
    EXPECT(48,19,21,17,33,18,99);
    CHECK(cup_lc_step(&world,0),49);
    EXPECT(50,19,21,21); /* Update-created instance waits for the next frame. */

    CHECK(reset(sizeof arena_storage,16),51);
    nested_mode=3;
    a=cup_aot_06000801(&active_key);
    EXPECT(52,17,33,99); /* disable during Awake, no premature OnEnable */
    CHECK(cup_lc_set_enabled(&world,a,1),53);
    EXPECT(54,18);
    CHECK(cup_lc_step(&world,0),55);
    EXPECT(56,19,21);

    CHECK(reset(48,16),30);
    CHECK(cup_rt_instantiate(ROOT,&active_key)!=0,31);
    EXPECT(32,17,33,18);
    CHECK(!cup_rt_instantiate(ROOT,&active_key) && world.count==2 && !event_count,33);
    CHECK(cup_rt_new(ROOT,8)==arena_storage+40,34); /* allocation rollback */

    CHECK(reset(sizeof arena_storage,1),35);
    CHECK(!cup_rt_instantiate(ROOT,&active_key) && !world.count && !event_count,36);
    byte *out[]={&active_key,&inactive_key};
    CHECK(!cup_rt_clone_graph_into(&graph,out,1) && out[0]==&active_key &&
          out[1]==&inactive_key,57);
    CHECK(cup_rt_new(ROOT,8)==arena_storage+8,37); /* scheduler cap checked first */

    CHECK(reset(sizeof arena_storage,16),38);
    CupLcNode malformed[]={{ROOT,1,1,1,&handlers},{CHILD,0,1,1,&handlers}};
    CupLcPlan invalid[]={{malformed,2},{inactive,2}};
    CHECK(!cup_lc_bind_prototypes(&world,entries,invalid,2),39);
    malformed[0].parent=CUP_LC_ROOT; malformed[0].type=CHILD;
    CHECK(!cup_lc_bind_prototypes(&world,entries,invalid,2),40);
    CHECK(cup_rt_instantiate(ROOT,&active_key)!=0,41); /* old binding retained */
    CHECK(cup_rt_bind_arena(arena_storage,sizeof arena_storage),42);
    CHECK(!cup_lc_step(&world,1) && !cup_rt_instantiate(ROOT,&active_key),43);
    return bad ? 44 : 0;
}

/* The standalone GPU demo drives a fresh, authored graph each frame. */
int demo_begin(void) {
    if (!reset(sizeof arena_storage,16)) return 0;
    capture_events=0;
    demo=cup_aot_06000802(&path);
    return demo!=0 && !bad;
}
int demo_step(void){return demo && cup_lc_step(&world,1) && !bad;}
uint32_t demo_value(void){return demo?bits(demo):0;}
int demo_active(int on){return demo && cup_lc_set_active(&world,demo,on);}
"""

class LifecycleGraphTests(unittest.TestCase):
    def sources(self, root):
        (root/"generated.c").write_text(generated(),encoding="utf-8")
        (root/"callbacks.c").write_text(callback_source(),encoding="utf-8")
        (root/"harness.c").write_text(HARNESS,encoding="utf-8")
        return [root/"generated.c",root/"callbacks.c",root/"harness.c",
                NATIVE/"cuphead_object_arena.c",NATIVE/"cuphead_lifecycle.c"]

    def test_host_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); src=self.sources(root)
            (root/"main.c").write_text("int run_lifecycle(void); int main(void){return run_lifecycle();}")
            flags=(["-Wl,--disable-dynamicbase,--image-base,0x400000"]
                   if os.name=="nt" else ["-fno-pie","-no-pie","-fsanitize=undefined"])
            exe=root/("run.exe" if os.name=="nt" else "run")
            subprocess.run(["cc","-std=c11","-O2","-Wall","-Wextra","-Werror",*flags,
                            "-I",str(NATIVE),*map(str,src),str(root/"main.c"),"-o",str(exe)],check=True)
            result=subprocess.run([str(exe)])
            self.assertEqual(result.returncode,0,f"lifecycle fixture check {result.returncode}")

    def test_arm1176_lifecycle(self):
        cc=shlex.split(os.environ.get("ARM_CC","arm-none-eabi-gcc"))
        qemu=os.environ.get("ARM_QEMU","qemu-arm")
        if not cc or not shutil.which(cc[0]) or not shutil.which(qemu):
            if "ARM_QEMU" in os.environ: self.fail("Explicit ARM tools unavailable")
            self.skipTest("ARM cross-compiler or QEMU unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            flags=["-march=armv6k","-mtune=mpcore","-marm","-mfloat-abi=hard","-mfpu=vfp"]
            objects=[]
            for source in self.sources(root):
                obj=root/(source.stem+".o"); objects.append(str(obj))
                subprocess.run([*cc,*flags,"-std=c11","-O2","-ffreestanding","-Wall","-Wextra","-Werror",
                                "-fno-unwind-tables","-fno-asynchronous-unwind-tables","-I",str(NATIVE),
                                "-c",str(source),"-o",str(obj)],check=True)
            start=root/"start.S"
            start.write_text(".text\n.arm\n.global _start\n.type _start,%function\n"
                             "_start:\n bl run_lifecycle\n mov r7,#1\n svc #0\n b .\n"
                             '.section .note.GNU-stack,"",%progbits\n')
            exe=root/"run.elf"
            subprocess.run([*cc,*flags,"-nostdlib","-static","-Wl,-Ttext=0x10000",
                            "-Wl,-e,_start",str(start),*objects,"-lgcc","-o",str(exe)],check=True)
            result=subprocess.run([qemu,"-cpu","arm1176",str(exe)],timeout=30)
            self.assertEqual(result.returncode,0,f"ARM lifecycle fixture check {result.returncode}")
            print("ARM1176 graph lifecycle and CIL callbacks passed")
