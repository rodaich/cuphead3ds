"""The optional BoxCast bridge consumes captures, not native Unity physics."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from .cuphead_arm11_aot import Unsupported, compile_object, emit_c, unity_boxcast_replay_abi
    from . import test_cuphead_fixed_time as arm
except ImportError:
    from cuphead_arm11_aot import Unsupported, compile_object, emit_c, unity_boxcast_replay_abi
    import test_cuphead_fixed_time as arm

VEC = "0x0100000b"
HIT = "0x01000040"
LIBRARY = {VEC: "UnityEngine.Vector2"}
ARRAY = {HIT: {"name": "UnityEngine.RaycastHit2D", "tag": "0x02d00001",
              "stride": 36, "reference_offset": 32}}
CAST = {"kind": "metadata_token", "table": "MemberRef", "scope_assembly": "UnityEngine.Physics2DModule",
        "scope_public_key_token": "", "symbol": "UnityEngine.Physics2D::BoxCastNonAlloc",
        "signature_hex": "000708112d112d0c112d1d1181010c08"}
ROOT = 0x06000001


def record(operand=CAST):
    ins = [("ldarg.0", None), ("ldarg.1", None), ("ldarg.2", None), ("ldarg.3", None),
           ("ldc.i4.s", 25),
           ("newarr", {"kind": "metadata_token", "table": "TypeRef", "rid": 64, "symbol": "UnityEngine.RaycastHit2D"}),
           ("ldarg", 4), ("ldarg", 5), ("call", operand), ("ret", None)]
    return {"signature_hex": "000608112d112d0c112d0c08", "body_status": "decoded",
            "exception_handlers": [], "instructions": [
                {"offset": pos, "opcode": op, "operand": arg} for pos, (op, arg) in enumerate(ins)]}


def generated(enabled):
    return emit_c({ROOT: record()}, [ROOT], external_types=LIBRARY, value_types={VEC: 8},
                  proven_collision_arrays=ARRAY, boxcast_replay=enabled)


class BoxCastBindingTests(unittest.TestCase):
    def test_requires_exact_signature_and_explicit_replay(self):
        self.assertEqual(unity_boxcast_replay_abi(CAST, LIBRARY, ARRAY), ("val:" + VEC, "ref:0x02d00001"))
        self.assertIsNone(unity_boxcast_replay_abi(dict(CAST, scope_assembly="UnityEngine.CoreModule"), LIBRARY, ARRAY))
        self.assertIsNone(unity_boxcast_replay_abi(dict(CAST, signature_hex=CAST["signature_hex"]+"08"), LIBRARY, ARRAY))
        self.assertIsNone(unity_boxcast_replay_abi(CAST, LIBRARY, {HIT: dict(ARRAY[HIT], stride=40)}))
        self.assertIn("cup_u_replay_boxcast_nonalloc", generated(True))
        with self.assertRaises(Unsupported):
            generated(False)

    def test_arm11_caller_passes_exact_query_and_receives_count(self):
        cc = os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC")
        native = Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            compiler = shlex.split(cc)
            compile_object(generated(True), root/"game.o", compiler)
            (root/"main.c").write_text("""
#include "cuphead_boxcast_replay.h"
#include "cuphead_object_arena.h"
typedef struct { uint32_t w[2]; } Vec2;
extern uint32_t cup_aot_06000001(Vec2,Vec2,float,Vec2,float,uint32_t);
static CupBoxCastReplay replay;
static _Alignas(8) unsigned char storage[2048];
static uint32_t bits(float f) { union {float f;uint32_t u;} v = {.f=f}; return v.u; }
int cup_u_replay_boxcast_nonalloc(const uint32_t o[2], const uint32_t s[2], float angle,
                                 const uint32_t d[2], unsigned char *out, float distance,
                                 uint32_t mask, uint32_t *count) {
    CupBoxCastQuery q = {{o[0],o[1],s[0],s[1],bits(angle),d[0],d[1],bits(distance)},mask};
    return cup_boxcast_replay_read(&replay, 70, &q, out, 0x02d00001u, count);
}
int main(void) {
    if (!cup_rt_bind_arena(storage, sizeof storage)) return 1;
    unsigned char *box = cup_rt_new(0x02fffffcu,4);
    if (!box) return 2;
    const CupBoxCastQuery expected = {{0x80000000u,0x3f800000u,0x40000000u,0x40800000u,
                                    0x3f800000u,0u,0xbf800000u,0x41000000u},0x100000u};
    const CupBoxCastHit hit = {{0u,0u,0u,0u,0u,0x3f800000u,0x3f800000u,0x3e800000u},box,0x02fffffcu};
    const CupOriginalBoxCast cast = {.query=expected,.hits=&hit,.count=1,.kind=CUP_CAST_NONALLOC};
    const Vec2 origin = {{0x80000000u,0x3f800000u}}, size = {{0x40000000u,0x40800000u}}, direction = {{0u,0xbf800000u}};
    if (!cup_boxcast_replay_init(&replay,70,&cast,1)) return 3;
    if (cup_aot_06000001(origin,size,1.f,direction,8.f,0x100000u) != 1u) return 4;
    if (!cup_boxcast_replay_finish(&replay)) return 5;
    return 0;
}
""")
            (root/"mem.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                            "-ffreestanding", "-nostdlib", "-O2", "-Wall", "-Wextra", "-Werror",
                            f"-Wl,-e,main,-T,{root/'mem.ld'}", "-I", str(native),
                            str(root/"game.o"), str(root/"main.c"), str(native/"cuphead_boxcast_replay.c"),
                            str(native/"cuphead_object_arena.c"), "-o", str(root/"test.elf")], check=True)
            arm.FixedTimeTests.run_elf(self, root/"test.elf")
