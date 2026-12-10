"""Scoped mapped hit snapshots and raw collider identity on ARM11."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import test_cuphead_settings_hot as warm_test
    from .cuphead_arm11_aot import Unsupported, compile_object, emit_c, read_methods, scoped_hit_getter
except ImportError:
    import test_cuphead_settings_hot as warm_test
    from cuphead_arm11_aot import Unsupported, compile_object, emit_c, read_methods, scoped_hit_getter

HIT, POINT, COLLIDER = ("0x01000001", "0x01000002", "0x01000003")
OWNER, ARRAY = "0x02000002", "0x02d00001"
PROOF = dict(hit=HIT, point=POINT, collider=COLLIDER, point_offset=8, collider_offset=32)
ELEM = dict(kind="metadata_token", table="TypeRef", rid=1, symbol="UnityEngine.RaycastHit2D")
FIELD = dict(kind="metadata_token", table="Field", rid=1, symbol="Fixture::hits", declaring_type_token=OWNER)


def getter(name, sig):
    return dict(kind="metadata_token", table="MemberRef", symbol=f"UnityEngine.RaycastHit2D::{name}",
                signature_hex=sig, scope_assembly="UnityEngine.Physics2DModule", scope_public_key_token="")


def options():
    return dict(hit_access=PROOF, value_types={POINT:8}, ref_types={OWNER:"Fixture",COLLIDER:"UnityEngine.Collider2D"},
                external_types={POINT:"UnityEngine.Vector2",COLLIDER:"UnityEngine.Collider2D"},
                proven_collision_arrays={HIT:dict(name="UnityEngine.RaycastHit2D",tag=ARRAY,stride=36,reference_offset=32)},
                fields={"0x04000001":dict(owner="Fixture",owner_token=OWNER,symbol="Fixture::hits",
                                          signature_hex="061d1105",offset=0,object_size=4)})


PREFIX = (("ldarg.0",),("ldfld",FIELD),("ldarg.1",),("ldelema",ELEM),("ldobj",ELEM),("stloc.0",))
POINT_GET = getter("get_point","20001109")
COLLIDER_GET = getter("get_collider","2000120d")


def body(sig, *ops):
    return dict(type="Fixture",declaring_type_token=OWNER,body_status="decoded",
                signature_hex=sig,local_signature_hex="07011105",init_locals=False,
                exception_handlers=[],instructions=[dict(offset=i,opcode=op[0],
                    operand=op[1] if len(op)>1 else None) for i,op in enumerate(ops)])


class HitCopyTests(unittest.TestCase):
    def test_proof_scopes_addresses_and_order(self):
        self.assertEqual(scoped_hit_getter(POINT_GET,PROOF),"val:"+POINT)
        self.assertEqual(scoped_hit_getter(COLLIDER_GET,PROOF),"ref:"+COLLIDER)
        self.assertIsNone(scoped_hit_getter(dict(POINT_GET,scope_assembly="UnityEngine.CoreModule"),PROOF))
        self.assertIsNone(scoped_hit_getter(dict(COLLIDER_GET,signature_hex="20001205"),PROOF))
        t=0x06000001
        good=body("2001110508",*PREFIX,("ldloc.0",),("ret",))
        src=emit_c({t:good},[t],**options())
        self.assertIn("cup_rt_checked_mapped_element(p_0, 0x02d00001u, s_1, 36u, 32u)",src)
        for op,pattern in ((("dup",),"immediate ldobj"),(("ldobj",dict(ELEM,rid=2)),"matching ldobj")):
            bad=body("2001110508",*PREFIX[:4],op,*PREFIX[5:],("ldloc.0",),("ret",))
            with self.assertRaisesRegex(Unsupported,pattern):
                emit_c({t:bad},[t],**options())
        bad=body("2001110508",*PREFIX[:5],("nop",),*PREFIX[5:],("ldloc.0",),("ret",))
        with self.assertRaisesRegex(Unsupported,"immediate typed stloc"):
            emit_c({t:bad},[t],**options())

    def test_private_original_getters_are_pure_named_field_loads(self):
        audit=os.getenv("CUPHEAD_PRIVATE_AUDIT")
        if not audit:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT")
        core=read_methods(Path(audit)/"methods.jsonl","UnityEngine.Physics2DModule.dll")
        for prop,field in (("point","m_Point"),("collider","m_Collider")):
            rows=[r for r in core.values() if r["type"]=="UnityEngine.RaycastHit2D" and r["name"]==f"get_{prop}"]
            self.assertEqual(len(rows),1)
            code=rows[0]["instructions"]
            self.assertEqual(rows[0]["exception_handlers"],[])
            self.assertEqual([i["operand"]["symbol"] for i in code if i["opcode"]=="ldfld"],
                             [f"UnityEngine.RaycastHit2D::{field}"])
            self.assertTrue(all(i["opcode"] in {"nop","ldarg.0","ldfld","stloc.0","br","ldloc.0","ret"} for i in code))
            self.assertFalse(any(i["opcode"] in {"call","callvirt"} for i in code))

    def test_arm11_entire_copy_and_destroyed_reference_with_bounds(self):
        cc=os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC")
        roots={
            0x06000001:body("2001110508",*PREFIX,("ldloc.0",),("ret",)),
            0x06000002:body("2001110908",*PREFIX,("ldloca.s",0),("call",POINT_GET),("ret",)),
            0x06000003:body("2001120d08",*PREFIX,("ldloca.s",0),("call",COLLIDER_GET),("ret",)),
        }
        source=emit_c(roots,list(roots),**options())
        compiler=shlex.split(cc)
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            compile_object(source,work/"game.o",compiler)
            (work/"test.ld").write_text("SECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            (work/"main.c").write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
typedef struct {uint32_t w[9];} Hit;
typedef struct {uint32_t w[2];} Vec;
extern Hit cup_aot_06000001(unsigned char *, uint32_t);
extern Vec cup_aot_06000002(unsigned char *, uint32_t);
extern unsigned char *cup_aot_06000003(unsigned char *, uint32_t);
static void store(unsigned char *p,uint32_t x){for(unsigned j=0;j<4;++j)p[j]=(unsigned char)(x>>(8*j));}
#define CHECK(pred) do{if(!(pred))return __LINE__;}while(0)
int main(unsigned scenario) {
    const uint32_t array_tag=0x02d00001u, collider_tag=0x02fffffdu;
    _Alignas(8) unsigned char storage[256];
    CHECK(cup_rt_bind_arena(storage,sizeof storage));
    unsigned char *scene=cup_rt_new(0x02000001u,4);
    unsigned char *owner=cup_rt_new(0x02000002u,4);
    unsigned char *collider=cup_rt_new(collider_tag,4);
    uint32_t tag=scenario==5?0x02d00002u:array_tag;
    unsigned char *array=cup_rt_new_mapped_array(tag,3,scenario==3?40:36,scenario==4?28:32);
    CHECK(scene&&owner&&collider&&array);
    CHECK(cup_u_register(scene,scene)&&cup_u_register(collider,scene));
    CHECK(cup_rt_store_ref(owner,array,tag));
    if(scenario){
        unsigned index=scenario==1?3:scenario==2?0xffffffffu:1;
        (void)cup_aot_06000001(owner,index);
        return 99;
    }
    unsigned char *second=cup_rt_array_element(array,array_tag,1);
    CHECK(second);
    for(unsigned j=0;j<8;++j)store(second+4*j,0xca807f09u+j);
    store(second+8,0x80000000u);
    store(second+12,0x7fc00001u);
    CHECK(cup_rt_store_ref(second+32,collider,collider_tag));
    CHECK(cup_u_finalize_destroy(collider)&&cup_u_equal(collider,0));
    CHECK(cup_aot_06000003(owner,1)==collider);
    CHECK(cup_aot_06000003(owner,0)==0);
    Vec pt=cup_aot_06000002(owner,1);
    CHECK(pt.w[0]==0x80000000u&&pt.w[1]==0x7fc00001u);
    Hit hit=cup_aot_06000001(owner,1);
    for(unsigned j=0;j<8;++j)
       CHECK(hit.w[j]==(j==2?0x80000000u:j==3?0x7fc00001u:0xca807f09u+j));
    CHECK(hit.w[8]==(uint32_t)collider);
    return 0;
}
""")
            native=Path(__file__).resolve().with_name("native")
            subprocess.run([*compiler,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-fno-sanitize=all","-O2","-nostdlib",
                            f"-Wl,-e,main,-T,{work/'test.ld'}","-I",str(native),
                            str(work/"game.o"),str(work/"main.c"),str(native/"cuphead_object_arena.c"),
                            str(native/"cuphead_unity_objects.c"),"-o",str(work/"test.elf")],check=True)
            from unicorn import UcError, UC_ERR_EXCEPTION, UC_ERR_INSN_INVALID
            from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R0
            for case in range(6):
                u,start,stop=warm_test.SettingsHotTests.prepare(self,work/"test.elf",case)
                if case:
                    with self.assertRaises(UcError) as raised:
                        u.emu_start(start,stop,count=30000)
                    self.assertIn(raised.exception.errno,(UC_ERR_EXCEPTION,UC_ERR_INSN_INVALID))
                else:
                    u.emu_start(start,stop,count=30000)
                    self.assertEqual(u.reg_read(UC_ARM_REG_PC),stop)
                    self.assertEqual(u.reg_read(UC_ARM_REG_R0),0)


if __name__=="__main__":
    unittest.main()
