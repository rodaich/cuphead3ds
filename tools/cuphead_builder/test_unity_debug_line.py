"""Verify the native DrawLine sink contract; not a renderer or gameplay test."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as arm
    from . import cuphead_arm11_aot as aot
    from . import test_cuphead_raycast_debug as crossing
    from .cuphead_raycast_debug import PROOF, WRAPPER
except ImportError:
    import test_cuphead_fixed_time as arm
    import cuphead_arm11_aot as aot
    import test_cuphead_raycast_debug as crossing
    from cuphead_raycast_debug import PROOF, WRAPPER


class UnityDebugLineTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_exact_request_and_epoch_refusal_on_arm11(self):
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as folder:
            work=Path(folder)
            source=work/"main.c"
            obj=work/"wrapper.o"
            v3="0x01000008"
            c=aot.emit_c({WRAPPER:crossing.fixture()},[WRAPPER],
                         external_types={v3:"UnityEngine.Vector3"},value_types={v3:12},
                         raycast_color_proof=(0x3f800000,0,0,0x3f800000),raycast_debug_proof=PROOF)
            aot.compile_object(c,obj,shlex.split(os.environ["ARM11_CC"]))
            source.write_text("""
#include "cuphead_unity_debug_line.h"
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char arena[64];
static const uint32_t a[3]={0x80000000,0xc0200000,0x40000000};
static const uint32_t b[3]={0,0x40400000,0x7fc01234};
static const uint32_t color[4]={0x3f800000,0,0x3e800000,0x3f000000};
static unsigned received, accept_next;
typedef struct { uint32_t w[3]; } Vec3;
typedef struct { uint32_t w[4]; } Color;
extern void cup_aot_06000f3a(Vec3,Vec3,Color);
#define CHECK(x) do { if (!(x)) return __LINE__; } while(0)
static int sink(const CupDebugLine *line, void *context) {
    if (context!=&received || !line || line->duration_bits!=0 || line->depth_test!=1 ||
        cup_u_bind_debug_line_sink(0,0) || cup_u_debug_draw_line(a,b,color,0,1))
        return 0;
    for (unsigned i=0; i<3; ++i)
        if (line->start[i]!=a[i] || line->end[i]!=b[i]) return 0;
    for (unsigned i=0; i<4; ++i)
        if (line->rgba[i]!=color[i]) return 0;
    ++received;
    return accept_next;
}
int main(void) {
    CHECK(!cup_u_bind_debug_line_sink(sink,&received));
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    CHECK(!cup_u_debug_draw_line(a,b,color,0,1));
    CHECK(cup_u_bind_debug_line_sink(sink,&received));
    CHECK(!cup_u_debug_draw_line(a,b,color,0,2));
    CHECK(!cup_u_debug_draw_line(a,b,0,0,1) && received==0);
    CHECK(!cup_u_debug_draw_line(a,b,color,0,1) && received==1);
    accept_next=1;
    CHECK(cup_u_debug_draw_line(a,b,color,0,1) && received==2);
    CHECK(cup_u_debug_draw_line(a,b,color,0,1) && received==3);
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    CHECK(!cup_u_debug_draw_line(a,b,color,0,1) && received==3);
    CHECK(cup_u_bind_debug_line_sink(sink,&received));
    CHECK(cup_u_debug_draw_line(a,b,color,0,1) && received==4);
    cup_aot_06000f3a((Vec3){{a[0],a[1],a[2]}},(Vec3){{b[0],b[1],b[2]}},
                     (Color){{color[0],color[1],color[2],color[3]}});
    CHECK(received==5);
    CHECK(cup_u_bind_debug_line_sink(0,0));
    CHECK(!cup_u_debug_draw_line(a,b,color,0,1) && received==5);
    return 0;
}
""",encoding="ascii")
            ld=work/"proof.ld"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            elf=work/"proof.elf"
            subprocess.run([*shlex.split(os.environ["ARM11_CC"]),"-march=armv6k","-marm","-mfloat-abi=hard",
                            "-mfpu=vfp","-ffreestanding","-nostdlib","-O2","-Wall","-Wextra","-Werror",
                            f"-Wl,-e,main,-T,{ld}","-I",str(native),str(source),
                            str(obj),
                            str(native/"cuphead_unity_debug_line.c"),str(native/"cuphead_object_arena.c"),
                            "-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
