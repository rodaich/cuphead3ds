"""Link the exact PlayerData newobj sites to the independently gated Coin AOT."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

from tools.cuphead_builder import cuphead_coin_progress_aot as coin
from tools.cuphead_builder import test_cuphead_coin_progress_aot as fixture
from tools.cuphead_builder import test_cuphead_fixed_time as arm


aot=coin.aot
CALLER=aot.COIN_PARENT_CTOR
PARENT=aot.COIN_PARENT_OWNER


def fixture_link():
    methods,*rest=fixture.fixture()
    methods[coin.COIN].update(type="PlayerCoinManager",name=".ctor",signature_hex="200001",
                              is_static=False,body_status="decoded")
    fields={}
    items=[]
    def ins(offset,op,code,arg=None):
        return dict(offset=offset,opcode=op,bytes=code,operand=arg)
    for site,(store,rid,label) in aot.COIN_PARENT_SITES.items():
        field=dict(kind="metadata_token",table="Field",rid=rid,declaring_type_token=PARENT,
                   symbol=f"PlayerData::{label}")
        fields[f"0x{0x04000000|rid:08x}"]=dict(owner="PlayerData",owner_token=PARENT,
            symbol=field["symbol"],signature_hex="06129048",offset=72+(rid-0x17e3)*4,object_size=104)
        items.extend((ins(site-1,"ldarg.0","02"),ins(site,"newobj","73f70e0006",
            dict(kind="metadata_token",table="MethodDef",rid=0xef7,symbol="PlayerCoinManager::.ctor")),
            ins(store,"stfld","7d"+(0x04000000|rid).to_bytes(4,"little").hex(),field)))
    items.append(ins(0x92562,"ret","2a"))
    methods[CALLER]=dict(assembly=coin.GAME,type="PlayerData",declaring_type_token=PARENT,name=".ctor",
        signature_hex="200001",is_static=False,is_virtual=False,body_status="decoded",
        exception_handlers=[],local_signature_hex="",instructions=items)
    binding=dict(verified_private_coin_native_source=True,type=coin.OWNER,payload_bytes=16,
        parent_digest=aot.coin_body_digest(methods[CALLER]),callee_digest=aot.coin_body_digest(methods[coin.COIN]),
        parent_store_offsets={0x17e3:72,0x17e4:76})
    native_source=coin.emit_checked(methods,*rest)
    data=('#include "cuphead_levels_values.h"\nconst uint32_t cup_levels_verified_source[70] = {'
          +','.join(str(n//3) for n in range(70))+'};\n').encode("ascii")
    return methods,(binding,fields,native_source,data)


def emit(methods,prepared,enabled=True):
    fields=dict(prepared[1])
    refs,sizes={PARENT:"PlayerData"},{PARENT:104}
    binding=coin.enroll_coin_startup(prepared,fields,refs,sizes)
    return aot.emit_c(methods,[CALLER],fields=fields,ref_types=refs,object_sizes=sizes,
                      arena_ref_writes=True,coin_progress_binding=binding if enabled else None)


class CoinStartupLinkTests(unittest.TestCase):
    def test_pin_two_original_creations_and_fail_closed(self):
        methods,proved=fixture_link()
        self.assertEqual(emit(methods,proved).count("=cup_new_private_original_coin_manager();"),2)
        with self.assertRaises(aot.Unsupported):
            emit(methods,proved,False)
        methods[CALLER]["instructions"][4]["operand"]["rid"]=0xf0d
        with self.assertRaisesRegex(aot.Unsupported,"original private coin manager registration"):
            emit(methods,proved)
        proved[0]["parent_digest"]=aot.coin_body_digest(methods[CALLER])
        with self.assertRaisesRegex(aot.Unsupported,"corresponding store"):
            emit(methods,proved)
        methods,proved=fixture_link()
        methods[coin.COIN]["exception_handlers"]=[]
        with self.assertRaisesRegex(aot.Unsupported,"original private coin manager registration"):
            emit(methods,proved)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_distinct_caller_and_coin_objects_link_and_run_arm11(self):
        methods,proved=fixture_link()
        compiler=shlex.split(os.environ["ARM11_CC"])
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            caller=tmp/"caller.o"
            aot.compile_object(emit(methods,proved),caller,compiler)
            child,items=coin.compile_coin_objects(proved,tmp,compiler)
            m=tmp/"main.c"; elf=tmp/"startup.elf"; ld=tmp/"entry.ld"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            m.write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_progress_ref_list.h"
#include "cuphead_levels_values.h"
static _Alignas(8) unsigned char arena[16384];
extern void cup_aot_06000e82(unsigned char *);
static uint32_t word(const unsigned char *p) {
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static unsigned char *ref(const unsigned char *p) {return (unsigned char *)(uintptr_t)word(p);}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *self=cup_rt_new(0x0200040b,104);
    if (!self) return 2;
    cup_aot_06000e82(self);
    unsigned char *owners[]={ref(self+72),ref(self+76)};
    unsigned char *previous_list=0;
    if (owners[0]==owners[1]) return 3;
    for (unsigned k=0;k<2;k++) {
        if (!cup_rt_matches_payload(owners[k],0x02000412,16)) return 4;
        unsigned char *list=ref(owners[k]+12), *entry;
        CupProgressRefListState state;
        if (list==previous_list || !cup_progress_ref_list_state(CUP_PROGRESS_LEVEL_COINS,list,&state)
            || state.size!=70 || state.version!=70) return 5;
        previous_list=list;
        for (unsigned n=0;n<70;n++) {
            if (!cup_progress_ref_list_get(CUP_PROGRESS_LEVEL_COINS,list,n,&entry)
                || !cup_rt_matches_payload(entry,0x02000413,12)
                || word(entry)!=cup_levels_verified_source[n]) return 6;
        }
    }
    return 0;
}
""",encoding="ascii")
            components=[native/n for n in ("cuphead_object_arena.c","cuphead_progress_ref_list.c",
                                            "cuphead_levels_values.c","cuphead_levels_enumerator.c")]
            subprocess.run([*compiler,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                "-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{ld}",str(m),str(caller),str(child),str(items),
                *(str(x) for x in components),"-o",str(elf)],check=True,capture_output=True)
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=5000000)
