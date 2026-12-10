"""Verify the actual PlayerData Level Manager hook and one shared enum provider."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools.cuphead_builder import cuphead_coin_progress_aot as coin
from tools.cuphead_builder import cuphead_level_manager_aot as level
from tools.cuphead_builder import test_cuphead_coin_startup_link as cf
from tools.cuphead_builder import test_cuphead_level_manager_aot as lf
from tools.cuphead_builder import test_cuphead_fixed_time as arm

aot=coin.aot


def fixture_link(archive=None):
    methods,coin_prepared=cf.fixture_link()
    records=methods[aot.COIN_PARENT_CTOR]["instructions"]
    records.pop()
    def ins(offset,op,code,arg=None):
        return dict(offset=offset,opcode=op,bytes=code,operand=arg)
    records.extend((
        ins(0x9256d,"ldarg.0","02"),
        ins(0x9256e,"newobj","73100f0006",dict(kind="metadata_token",table="MethodDef",rid=0xf10,
                                             symbol="PlayerLevelDataManager::.ctor")),
        ins(0x92573,"stfld","7dec170004",dict(kind="metadata_token",table="Field",rid=0x17ec,
                                            declaring_type_token=aot.COIN_PARENT_OWNER,
                                            symbol="PlayerData::levelDataManager")),
        ins(0x92578,"ret","2a"),
    ))
    method=methods[level.CTOR]=dict(assembly="Assembly-CSharp.dll",type="PlayerLevelDataManager",
        declaring_type_token=level.MANAGER,name=".ctor",signature_hex="200001",is_static=False,is_virtual=False,
        body_status="decoded",exception_handlers=[],local_signature_hex="0704118bb81d118bb808129064",instructions=[])
    manager_source=leaf_source=""
    if archive:
        actual=lf.archive_inputs(archive)
        manager_source,leaf_source=level.translate(*actual)
        method=methods[level.CTOR]=actual[0][level.CTOR]
    parent_hash=aot.coin_body_digest(methods[aot.COIN_PARENT_CTOR])
    coin_prepared[0]["parent_digest"]=parent_hash
    binding=dict(verified_private_level_native_source=True,type=level.MANAGER,payload_bytes=8,
                 parent_digest=parent_hash,callee_digest=aot.coin_body_digest(method),parent_store_offset=96)
    fields={f"0x{aot.LEVEL_PARENT_STORE:08x}":dict(aot.LEVEL_PARENT_LAYOUT)}
    return methods,coin_prepared,(binding,fields,manager_source,leaf_source,coin_prepared[-1])


def emit(methods,coin_prepared,level_prepared,enable=True):
    fields=coin_prepared[1] | level_prepared[1]
    refs,sizes={aot.COIN_PARENT_OWNER:"PlayerData"},{aot.COIN_PARENT_OWNER:104}
    cp=coin.enroll_coin_startup(coin_prepared,fields,refs,sizes)
    lp=level.enroll_level_startup(level_prepared,fields,refs,sizes)
    return aot.emit_c(methods,[aot.COIN_PARENT_CTOR],fields=fields,ref_types=refs,object_sizes=sizes,
                      arena_ref_writes=True,coin_progress_binding=cp,level_progress_binding=lp if enable else None,
                      factories=())


class LevelStartupLinkTests(unittest.TestCase):
    def test_pins_creation_and_store_and_fails_closed(self):
        methods,c,l=fixture_link()
        source=emit(methods,c,l)
        self.assertEqual(source.count("=cup_new_private_original_coin_manager();"),2)
        self.assertEqual(source.count("=cup_new_private_original_level_manager();"),1)
        self.assertIn("cup_rt_store_ref((self + 96u),",source)
        with self.assertRaises(aot.Unsupported):
            emit(methods,c,l,False)
        methods[aot.COIN_PARENT_CTOR]["instructions"][7]["operand"]["rid"]=0xf0d
        digest=aot.coin_body_digest(methods[aot.COIN_PARENT_CTOR])
        c[0]["parent_digest"]=l[0]["parent_digest"]=digest
        with self.assertRaisesRegex(aot.Unsupported,"level manager creation site"):
            emit(methods,c,l)
        methods,c,l=fixture_link()
        l[1][f"0x{aot.LEVEL_PARENT_STORE:08x}"]["offset"]=92
        with self.assertRaisesRegex(ValueError,"translation_unverified"):
            emit(methods,c,l)

    def test_mismatched_private_provider_is_refused_before_compilation(self):
        _,c,l=fixture_link()
        with tempfile.TemporaryDirectory() as d, patch.object(aot,"compile_object") as cc:
            with self.assertRaisesRegex(ValueError,"translation_unverified"):
                level.compile_progress_startup_objects(c,(*l[:-1],l[-1]+b"# changed"),d,[])
            cc.assert_not_called()
            self.assertEqual(list(Path(d).iterdir()),[])

    @unittest.skipUnless(os.getenv("ARM11_CC") and os.getenv("CUPHEAD_LOCAL_ARCHIVE"),
                         "requires ARM11 compiler and local archive")
    def test_combined_aggregate_links_only_one_enum_provider_and_executes_arm11(self):
        methods,c,l=fixture_link(os.environ["CUPHEAD_LOCAL_ARCHIVE"])
        compiler=shlex.split(os.environ["ARM11_CC"])
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp); caller=tmp/"parent.o"; harness=tmp/"main.c"; exe=tmp/"progress.elf"; ld=tmp/"entry.ld"
            aot.compile_object(emit(methods,c,l),caller,compiler)
            objects=level.compile_progress_startup_objects(c,l,tmp,compiler)
            self.assertEqual([x.name for x in objects],["original-coin-progress.o","original-level-progress.o",
                                                         "original-level-leaf.o","private-original-levels.o"])
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            harness.write_text(r"""
#include "cuphead_object_arena.h"
#include "cuphead_progress_ref_list.h"
#include "cuphead_levels_values.h"
extern void cup_aot_06000e82(unsigned char *);
static _Alignas(8) unsigned char arena[24576];
static uint32_t word(const unsigned char *p) {
    return (uint32_t)p[0]|(uint32_t)p[1]<<8|(uint32_t)p[2]<<16|(uint32_t)p[3]<<24;
}
static unsigned char *ref(const unsigned char *p) {return (unsigned char *)(uintptr_t)word(p);}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *self=cup_rt_new(0x0200040b,104);
    if (!self) return 2;
    cup_aot_06000e82(self);
    unsigned char *c=ref(self+72), *d=ref(self+76), *l=ref(self+96);
    if (c==d || !cup_rt_matches_payload(c,0x02000412,16) || !cup_rt_matches_payload(d,0x02000412,16)
        || !cup_rt_matches_payload(l,0x02000418,8)) return 3;
    unsigned char *lc=ref(c+12),*ld=ref(d+12),*ll=ref(l+4);
    for (unsigned i=0;i<70;++i) {
        unsigned char *a,*b,*x;
        if (!cup_progress_ref_list_get(CUP_PROGRESS_LEVEL_COINS,lc,i,&a) ||
            !cup_progress_ref_list_get(CUP_PROGRESS_LEVEL_COINS,ld,i,&b) ||
            !cup_progress_ref_list_get(CUP_PROGRESS_LEVEL_DATA,ll,i,&x) ||
            a==b || a==x || b==x || word(a)!=cup_levels_verified_source[i] || word(b)!=word(a)
            || word(x)!=word(a)) return 4;
    }
    return 0;
}
""",encoding="ascii")
            native_objects=[native/x for x in ("cuphead_object_arena.c","cuphead_progress_ref_list.c",
                "cuphead_levels_values.c","cuphead_levels_enumerator.c")]
            subprocess.run([*compiler,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                  "-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{ld}",str(harness),str(caller),
                  *(str(x) for x in [*objects,*native_objects]),"-o",str(exe)],check=True)
            arm.FixedTimeTests.run_elf(self,exe,instruction_budget=15000000)
