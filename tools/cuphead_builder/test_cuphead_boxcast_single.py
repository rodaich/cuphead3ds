"""Single-hit Physics2D.BoxCast audited scope and split-output ARM11 ABI."""
import copy
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import cuphead_arm11_aot as aot
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import cuphead_arm11_aot as aot
    import test_cuphead_fixed_time as arm

GAME, PHYSICS = "Assembly-CSharp.dll", "UnityEngine.Physics2DModule.dll"
NATIVE = Path(__file__).resolve().with_name("native")
HIT, VEC, COL = "0x01000040", "0x0100000b", "0x01000016"
TYPED = dict(hit=HIT,point=VEC,collider=COL,point_offset=8,collider_offset=32)
CAST = dict(kind="metadata_token",table="MemberRef",rid=0x6f8,
            symbol="UnityEngine.Physics2D::BoxCast",scope_assembly="UnityEngine.Physics2DModule",
            scope_public_key_token="",signature_hex="0006118101112d112d0c112d0c08")


class SingleBoxCastTests(unittest.TestCase):
    def test_rejects_multihit_and_foreign_scope(self):
        self.assertEqual(aot.unity_boxcast_single_abi(CAST,TYPED),("val:"+VEC,"val:"+HIT))
        for patch in (dict(rid=0xadb),dict(symbol="UnityEngine.Physics2D::BoxCastNonAlloc"),
                      dict(scope_assembly="UnityEngine.CoreModule"),dict(signature_hex="0006118101112d112d0c112d0c09")):
            self.assertIsNone(aot.unity_boxcast_single_abi(dict(CAST,**patch),TYPED))

    def test_original_overload_and_asymmetric_arm11_abi(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        log = Path(audit)/"CUPHEAD-MANAGED-METHODS.jsonl"
        if not log.is_file():
            log = Path(audit)/"methods.jsonl"
        physics = aot.read_methods(log,PHYSICS)
        proof = aot.audit_single_boxcast_overload(physics)
        bad = dict(physics)
        bad[0x06000044]=copy.deepcopy(physics[0x06000044])
        bad[0x06000044]["instructions"][3]["bytes"]="220000807f"
        with self.assertRaisesRegex(aot.Unsupported,"legacy depth"):
            aot.audit_single_boxcast_overload(bad)
        motor = aot.read_methods(log,GAME)[0x06003daa]
        operand = next(i["operand"] for i in motor["instructions"]
                       if aot.unity_boxcast_single_abi(i.get("operand"),TYPED))
        self.assertEqual({k:operand.get(k) for k in CAST},CAST)
        root = 0x06000001
        body = dict(type="Fixture",body_status="decoded",exception_handlers=[],signature_hex=CAST["signature_hex"],
                    instructions=[dict(opcode=op,operand=value,offset=i) for i,(op,value) in enumerate((
                        ("ldarg.0",None),("ldarg.1",None),("ldarg.2",None),("ldarg.3",None),
                        ("ldarg.s",4),("ldarg.s",5),("call",operand),("ret",None)))])
        source = aot.emit_c({root:body},[root],ref_types={COL:"UnityEngine.Collider2D"},
            value_types={VEC:8},external_types={VEC:"UnityEngine.Vector2",COL:"UnityEngine.Collider2D"},
            unity_registry=True,proven_collision_arrays={HIT:dict(name="UnityEngine.RaycastHit2D",tag="0x02d00001",
                                                                 stride=36,reference_offset=32)},
            hit_access=TYPED,single_boxcast_proof=proof)
        with tempfile.TemporaryDirectory() as tmp:
            work, compiler = Path(tmp), shlex.split(cc)
            aot.compile_object(source,work/"cast.o",compiler)
            (work/"main.c").write_text("""
#include <stdint.h>
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_boxcast_replay.h"
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
typedef struct {uint32_t w[2];} Vec;
typedef struct {uint32_t w[9];} Hit;
extern Hit cup_aot_06000001(Vec,Vec,float,Vec,float,uint32_t);
static _Alignas(8) unsigned char arena[512];
static unsigned char *box, *wrong;
static unsigned frame;
static CupBoxCastReplay replay;
static uint32_t bits(float f) {union {float f;uint32_t u;} v={.f=f};return v.u;}
static const uint32_t cells[8]={0x80000000u,0x7fc00001u,0x42300000u,0x41300000u,
                               0x3f000000u,0xbf000000u,0x40c00000u,0x3e000000u};
int cup_u_boxcast_single(const uint32_t o[2],const uint32_t s[2],float angle,const uint32_t dir[2],
                         float distance,uint32_t mask,uint32_t hit[8],unsigned char **collider) {
    if (o[0]!=0x80000000u || o[1]!=0x40e00000u || s[0]!=0x40400000u || s[1]!=0x40a00000u
        || dir[0]!=0xbf800000u || dir[1]!=0x3f000000u || bits(angle)!=0xc0c00000u
        || bits(distance)!=0x41200000u || mask!=0x12345u) return 0;
    if (frame==6) {
        CupBoxCastQuery q;
        return cup_boxcast_query_pack(&q,o,s,angle,dir,distance,mask) &&
               cup_boxcast_replay_read_single(&replay,7,&q,hit,collider);
    }
    for (unsigned i=0;i<8;++i) hit[i]=frame==1 ? 0u : cells[i];
    *collider = frame==0 || frame==4 ? box : frame==3 ? wrong : 0;
    return frame!=5;
}
int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *owner=cup_rt_new(0x02fffff9u,4);
    box=cup_rt_new(0x02fffffcu,4);
    wrong=cup_rt_new(0x02fffffeu,4);
    CHECK(owner&&box&&wrong&&cup_u_register(owner,owner)&&cup_u_register(box,owner)&&cup_u_register(wrong,owner));
    Vec o={{0x80000000u,0x40e00000u}}, s={{0x40400000u,0x40a00000u}}, d={{0xbf800000u,0x3f000000u}};
    Hit h = cup_aot_06000001(o,s,-6.f,d,10.f,0x12345u);
    for(unsigned i=0;i<8;++i) CHECK(h.w[i]==cells[i]);
    CHECK(h.w[8]==(uint32_t)(uintptr_t)box);
    frame=1;
    h=cup_aot_06000001(o,s,-6.f,d,10.f,0x12345u);
    for(unsigned i=0;i<9;++i) CHECK(h.w[i]==0);
    const CupBoxCastHit observed = {{0x80000000u,0x42200000u,0x42300000u,0x41300000u,
                                      0x3f000000u,0xbf000000u,0x40c00000u,0x3e000000u},box,0x02fffffcu};
    const CupOriginalBoxCast captured = {
        {{0x80000000u,0x40e00000u,0x40400000u,0x40a00000u,0xc0c00000u,0xbf800000u,0x3f000000u,0x41200000u},0x12345u},
        &observed,1,CUP_CAST_SINGLE
    };
    CHECK(cup_boxcast_replay_init(&replay,7,&captured,1));
    frame=6;
    h=cup_aot_06000001(o,s,-6.f,d,10.f,0x12345u);
    CHECK(cup_boxcast_replay_finish(&replay) && h.w[8]==(uint32_t)(uintptr_t)box);
    for(unsigned i=0;i<8;++i) CHECK(h.w[i]==observed.words[i]);
#if REJECT
    frame=REJECT;
    if (frame==4) CHECK(cup_u_finalize_destroy(box) && cup_u_equal(box,0));
    h=cup_aot_06000001(o,s,-6.f,d,10.f,0x12345u);
    return h.w[8] ? 98 : 99;
#endif
    return 0;
}
""")
            (work/"test.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            cmd = [*compiler,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding","-fno-sanitize=all",
                   "-nostdlib","-O2",f"-I{NATIVE}",f"-Wl,-e,main,-T,{work/'test.ld'}",str(work/"cast.o"),str(work/"main.c"),
                   *[str(NATIVE/n) for n in ("cuphead_object_arena.c","cuphead_unity_objects.c","cuphead_boxcast_replay.c")]]
            from unicorn import UcError, UC_ERR_INSN_INVALID
            for reject in (0,2,3,4,5):
                exe = work/f"case{reject}.elf"
                subprocess.run([*cmd,f"-DREJECT={reject}","-o",str(exe)],check=True)
                if not reject:
                    arm.FixedTimeTests.run_elf(self,exe)
                else:
                    with self.assertRaises(UcError) as trapped:
                        arm.FixedTimeTests.run_elf(self,exe)
                    self.assertEqual(trapped.exception.errno,UC_ERR_INSN_INVALID)
