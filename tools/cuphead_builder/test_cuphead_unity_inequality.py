"""Scoped Unity inequality: preserve actual destroyed-object/null behavior."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as fixed_test
    from .cuphead_arm11_aot import Unsupported, class_token_at, compile_object, emit_c, read_methods, unity_inequality
except ImportError:
    import test_cuphead_fixed_time as fixed_test
    from cuphead_arm11_aot import Unsupported, class_token_at, compile_object, emit_c, read_methods, unity_inequality

ASM = "Assembly-CSharp.dll"
CORE = "UnityEngine.CoreModule.dll"
TRANSFORM = "0x01000007"
MEMBER = dict(kind="metadata_token",table="MemberRef",scope_assembly="UnityEngine.CoreModule",
              scope_public_key_token="",symbol="UnityEngine.Object::op_Inequality",
              signature_hex="000202128205128205")


def f(sig, instructions, operand=MEMBER):
    return dict(type="Fixture",signature_hex=sig,body_status="decoded",exception_handlers=[],
                instructions=[dict(offset=i,opcode=ins,operand=operand if ins=="call" else None)
                              for i,ins in enumerate(instructions)])


class UnityInequalityTests(unittest.TestCase):
    def test_exact_scope_typed_receivers_and_opt_in(self):
        self.assertTrue(unity_inequality(MEMBER))
        self.assertFalse(unity_inequality(dict(MEMBER,scope_assembly="Other")))
        self.assertFalse(unity_inequality(dict(MEMBER,signature_hex="200202128205128205")))
        self.assertFalse(unity_inequality(dict(MEMBER,scope_public_key_token="b77a5c561934e089")))
        root=0x06000001
        record=f("000202121d121d",["ldarg.0","ldarg.1","call","ret"])
        ext={TRANSFORM:"UnityEngine.Transform"}
        src=emit_c({root:record},[root],ref_types=ext,external_types=ext,unity_registry=True)
        self.assertIn("!cup_u_equal(p_0, p_1)",src)
        with self.assertRaisesRegex(Unsupported,"same-module MethodDef"):
            emit_c({root:record},[root],ref_types=ext,external_types=ext)
        record=f("0001020e",["ldarg.0","ldnull","call","ret"])
        with self.assertRaisesRegex(Unsupported,"typed Unity wrappers"):
            emit_c({root:record},[root],managed_strings=True,unity_registry=True)

    def test_original_collider_inequality_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        path=Path(audit)/"methods.jsonl"
        core=read_methods(path,CORE)
        ops={}
        for n in ("op_Equality","op_Inequality"):
            r=next(m for m in core.values() if m["type"]=="UnityEngine.Object" and m["name"]==n)
            ops[n]=[i["opcode"] for i in r["instructions"]]
            self.assertEqual([i["operand"]["symbol"] for i in r["instructions"] if i["opcode"]=="call"],
                             ["UnityEngine.Object::CompareBaseObjects"])
        neq=ops["op_Inequality"]
        pos=neq.index("call")+1
        self.assertEqual(neq[pos:pos+2],["ldc.i4.0","ceq"])
        self.assertEqual(neq[:pos]+neq[pos+2:],ops["op_Equality"])

        methods=read_methods(path,ASM)
        root, og = next((t,m) for t,m in methods.items()
                       if m["type"]=="LevelPlayerMotor" and m["name"]=="DoesRaycastHitHaveCollider")
        sig=bytes.fromhex(og["signature_hex"])
        self.assertEqual(sig[:4],b"\x20\x01\x02\x11")
        hit,end=class_token_at(sig,4,allow_external=True)
        self.assertEqual(end,len(sig))
        getter=next(i["operand"] for i in og["instructions"] if i["opcode"]=="call"
                    and i["operand"]["symbol"]=="UnityEngine.RaycastHit2D::get_collider")
        collider,end=class_token_at(bytes.fromhex(getter["signature_hex"]),3,allow_external=True)
        point=next(i["operand"] for row in methods.values() for i in row.get("instructions",[])
                   if isinstance(i.get("operand"),dict) and i["operand"].get("symbol")=="UnityEngine.RaycastHit2D::get_point")
        vec,end=class_token_at(bytes.fromhex(point["signature_hex"]),3,allow_external=True)
        # Fixture consumes the verified 36-byte payload shape; fresh raw
        # hit layout and getter proof remains independently required in CI.
        proof=dict(hit=hit,point=vec,collider=collider,point_offset=8,collider_offset=32)
        arrays={hit:dict(name="UnityEngine.RaycastHit2D",tag="0x02d00001",stride=36,reference_offset=32)}
        proof_ctor = {TRANSFORM:"UnityEngine.Transform",collider:"UnityEngine.Collider2D"}
        other = 0x06000001
        out=emit_c({root:og,other:f("000202121d121d",["ldarg.0","ldarg.1","call","ret"])},
                   [root,other],hit_access=proof,proven_collision_arrays=arrays,value_types={vec:8},
                   ref_types=proof_ctor,external_types={vec:"UnityEngine.Vector2",**proof_ctor},unity_registry=True)
        compiler=shlex.split(cc)
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            compile_object(out,work/"game.o",compiler)
            (work/"test.ld").write_text("SECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            (work/"main.c").write_text(f"""
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
typedef struct {{uint32_t w[9];}} Hit;
extern uint32_t cup_aot_{root:08x}(unsigned char *,Hit);
extern uint32_t cup_aot_06000001(unsigned char *,unsigned char *);
#define CHECK(p) do{{if(!(p))return __LINE__;}}while(0)
int main(void){{
    _Alignas(8) unsigned char arena[128];
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *scene=cup_rt_new(0x02000001u,4);
    unsigned char *a=cup_rt_new(0x02fffffeu,4),*b=cup_rt_new(0x02fffffeu,4);
    unsigned char *hit=cup_rt_new(0x02fffffdu,4);
    CHECK(scene&&a&&b&&hit&&cup_u_register(scene,scene)&&cup_u_register(a,scene)
          &&cup_u_register(b,scene)&&cup_u_register(hit,scene));
    Hit value={{0}};
    CHECK(!cup_aot_{root:08x}(scene,value));
    value.w[8]=(uint32_t)hit;
    CHECK(cup_aot_{root:08x}(scene,value));
    CHECK(cup_u_finalize_destroy(hit));
    CHECK(!cup_aot_{root:08x}(scene,value)&&value.w[8]==(uint32_t)hit);
    CHECK(!cup_aot_06000001(0,0)&&!cup_aot_06000001(a,a)&&cup_aot_06000001(a,b)&&cup_aot_06000001(a,0));
    CHECK(cup_u_finalize_destroy(a));
    CHECK(!cup_aot_06000001(0,a)&&cup_aot_06000001(a,b));
    return 0;
}}
""")
            n=Path(__file__).resolve().with_name("native")
            subprocess.run([*compiler,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-fno-sanitize=all","-O2","-nostdlib",
                            f"-Wl,-e,main,-T,{work/'test.ld'}","-I",str(n),str(work/"game.o"),str(work/"main.c"),
                            str(n/"cuphead_object_arena.c"),str(n/"cuphead_unity_objects.c"),"-o",str(work/"test.elf")],check=True)
            fixed_test.FixedTimeTests.run_elf(self,work/"test.elf")


if __name__=="__main__":
    unittest.main()
