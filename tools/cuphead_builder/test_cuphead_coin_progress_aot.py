"""Exercise the bounded exact-coin AOT path; never log private enum words."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import cuphead_coin_progress_aot as p
    from . import test_cuphead_fixed_time as arm
except ImportError:
    # unittest discovery from the repository root imports this file as a
    # top-level test. Keep its dependencies in their package context.
    from tools.cuphead_builder import cuphead_coin_progress_aot as p
    from tools.cuphead_builder import test_cuphead_fixed_time as arm


def fixture():
    base={"kind":"metadata_token","table":"MemberRef","rid":0x18c,"symbol":"System.Object::.ctor",
          "signature_hex":"200001","scope_assembly":"mscorlib","scope_public_key_token":"b77a5c561934e089"}
    game={p.COIN:{"assembly":p.GAME,"declaring_type_token":p.OWNER,"exception_handlers":p.EH,
                  "local_signature_hex":"0704118bb8125112904c128251"},
          p.ENTRY:{"assembly":p.GAME,"type":"LevelAndCoins","name":".ctor","declaring_type_token":p.ENTRY_TYPE,
                   "signature_hex":"200001","is_static":False,"is_virtual":False,"body_status":"decoded",
                   "exception_handlers":[],"local_signature_hex":"",
                   "instructions":[{"offset":0,"opcode":"ldarg.0","operand":None},
                                   {"offset":1,"opcode":"call","operand":base},
                                   {"offset":6,"opcode":"ret","operand":None}]}}
    proof={"coin_constructor_requires_enumerator_and_finally":True,
           "list_sites":{(p.COIN,k):v for k,v in {
               0x9467d:(0x0a00068c,0x04001809),0x94688:(0x0a00068d,0x0400180b),
               0x94699:(0x0a00068d,0x0400180b),0x946dd:(0x0a00068f,0x0400180b)}.items()},
           "layouts":{"object_sizes":{p.OWNER:16},
                      "fields":{"0x04001809":{"offset":4},"0x0400180b":{"offset":12}}}}
    cursor={"levels_cursor_il_verified":True,"implements_idisposable":False,"value_impl_is_native":True}
    payload={"object_sizes":{p.ENTRY_TYPE:12},
             "fields":{"0x0400180c":{"offset":0,"signature_hex":"06118bb8","owner_token":p.ENTRY_TYPE}}}
    enum_receipt={"source_sha256":{},"ordered_data_sha256":"fixture"}
    observed={"schema":p.CURSOR_SCHEMA,"source_sha256":{},"ordered_data_sha256":"fixture","count":p.COUNT,
              "exact_current_box_type":True,"exact_current_unboxed_bits":True,"implements_idisposable":False}
    return game, proof, cursor, payload, enum_receipt, observed


class CoinProgressAotTests(unittest.TestCase):
    def test_requires_observed_current_and_authentic_finally(self):
        args=fixture()
        self.assertIn("goto cleanup",p.emit_checked(*args))
        for k,bad in (("exact_current_box_type",False),("exact_current_unboxed_bits",1),
                      ("implements_idisposable",True),("ordered_data_sha256","other")):
            args=fixture()
            args[-1][k]=bad
            with self.subTest(key=k), self.assertRaisesRegex(p.CoinAotError,"positioned_cursor_witness"):
                p.emit_checked(*args)
        args=fixture()
        args[2]["implements_idisposable"]=True
        with self.assertRaisesRegex(p.CoinAotError,"finally_dispatch"):
            p.emit_checked(*args)

    def execute(self, source, private_unit):
        native=Path(__file__).with_name("native")
        cc=shlex.split(os.environ["ARM11_CC"])
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            g=tmp/"private_words.c"; m=tmp/"test.c"; ld=tmp/"entry.ld"; obj=tmp/"coin.o"; elf=tmp/"coin.elf"
            with os.fdopen(os.open(g,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as f:
                f.write(private_unit)
            aot=p.aot
            aot.compile_object(source,obj,cc)
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            m.write_text("""
#include "cuphead_levels_values.h"
#include "cuphead_object_arena.h"
#include "cuphead_progress_ref_list.h"
static _Alignas(8) unsigned char arena[16384];
extern void cup_aot_06000ef7(unsigned char *);
static uint32_t word(const unsigned char *p) {
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *pool[2];
    for (unsigned k=0;k<2;k++) {
        unsigned char *owner=cup_rt_new(0x02000412,16);
        if (!owner) return 2;
        cup_aot_06000ef7(owner);
        unsigned char *coins=(unsigned char *)(uintptr_t)word(owner+4);
        unsigned char *list=(unsigned char *)(uintptr_t)word(owner+12);
        CupProgressRefListState a,b;
        if (!cup_progress_ref_list_state(CUP_PROGRESS_COIN_PROPERTIES,coins,&a) || a.size || a.version ||
            !cup_progress_ref_list_state(CUP_PROGRESS_LEVEL_COINS,list,&b) ||
            b.size!=CUP_LEVELS_ARRAY_COUNT || b.version!=CUP_LEVELS_ARRAY_COUNT ||
            b.capacity<CUP_LEVELS_ARRAY_COUNT) return 3;
        unsigned char *last=0, *entry=0;
        for (unsigned n=0;n<CUP_LEVELS_ARRAY_COUNT;n++) {
            if (!cup_progress_ref_list_get(CUP_PROGRESS_LEVEL_COINS,list,n,&entry) ||
                !cup_rt_matches_payload(entry,0x02000413,12) || entry==last ||
                word(entry)!=cup_levels_verified_source[n] || word(entry+4) || word(entry+8))
                return 4;
            last=entry;
        }
        pool[k]=list;
    }
    return pool[0]==pool[1] ? 5 : 0;
}
""",encoding="ascii")
            paths=[native/name for name in ("cuphead_object_arena.c","cuphead_progress_ref_list.c",
                                            "cuphead_levels_values.c","cuphead_levels_enumerator.c")]
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding","-nostdlib",
                            "-O2",f"-I{native}",f"-Wl,-e,main,-T,{ld}",str(m),str(obj),str(g),
                            *(str(x) for x in paths),"-o",str(elf)],check=True,capture_output=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=5000000)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_fixture_cursor_finally_constructs_each_alias_entry_on_arm11(self):
        unit=('#include "cuphead_levels_values.h"\nconst uint32_t cup_levels_verified_source[70] = {'
              +','.join(str((n//2)*7) for n in range(70))+'};\n').encode("ascii")
        self.execute(p.emit_checked(*fixture()),unit)

    @unittest.skipUnless(all(os.getenv(k) for k in ("ARM11_CC","CUPHEAD_PRIVATE_AUDIT",
        "CUPHEAD_ORIGINAL_INSTALL_ROOT","CUPHEAD_PRIVATE_ENUM_RECEIPT","CUPHEAD_PRIVATE_CURSOR_RECEIPT")),
        "needs original linked images, private Windows receipts and ARM11 compiler")
    def test_exact_linked_original_coin_progression_on_arm11(self):
        try:
            source, data=p.emit_verified(Path(os.environ["CUPHEAD_ORIGINAL_INSTALL_ROOT"]),
                Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl",
                os.environ["CUPHEAD_PRIVATE_ENUM_RECEIPT"],os.environ["CUPHEAD_PRIVATE_CURSOR_RECEIPT"])
            self.execute(source,data)
        except Exception:
            self.fail("linked original coin progression execution unverified")
