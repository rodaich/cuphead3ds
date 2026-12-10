"""Verify cold, initialized and reset generations without fabricating XML."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

from tools.cuphead_builder import test_cuphead_fixed_time as arm
from tools.cuphead_builder import cuphead_arm11_aot as aot


class DialogueCacheTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE"),"needs authorized archived methods")
    def test_archived_constructor_suffix_compiles_with_scoped_fixture_callees(self):
        folder=Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])
        raw=aot.read_methods(folder/"methods.jsonl","Assembly-CSharp.dll")
        ctor,cctor,init,xml=(0x06000e82,0x06000edc,0x060045f7,0x06004605)
        methods={t:dict(raw[t]) for t in (ctor,cctor,init,xml)}
        # This fixture isolates the actual constructor suffix. The test-only
        # callee bodies do not stand in for Dialoguer in a production build.
        methods[ctor]["instructions"]=methods[ctor]["instructions"][-12:]
        tail=methods[cctor]["instructions"][-9:-7]
        methods[cctor]["instructions"]=[*tail,dict(offset=0x943aa,opcode="ret",bytes="2a")]
        methods[init]["instructions"]=[dict(offset=10,opcode="ret",bytes="2a")]
        methods[xml]["instructions"]=[dict(offset=10,opcode="ldstr",operand={"kind":"string","value":"fixture"}),
                                     dict(offset=15,opcode="ret",bytes="2a")]
        proof=dict(ctor_digest=aot.coin_body_digest(methods[ctor]),cctor_digest=aot.coin_body_digest(methods[cctor]),
                   signed_string_predicate_verified=True,constructor_callable=False,string_call_site=0x9258e,
                   requires_authored_resources=True,requires_xml_serialization=True)
        owner="0x0200040b"
        layout={"0x040017e2":dict(owner="PlayerData",owner_token=owner,
                                 symbol="PlayerData::dialoguerState",signature_hex="060e",offset=68,object_size=104)}
        opts=dict(fields=layout,object_sizes={owner:104},ref_types={owner:"PlayerData"},
                  arena_ref_writes=True,managed_strings=True)
        with self.assertRaises(aot.Unsupported):
            aot.emit_c(methods,[ctor,cctor],**opts)
        source=aot.emit_c(methods,[ctor,cctor],dialogue_progress_proof=proof,**opts)
        for name in ("cup_u_dialogue_cache_read","cup_u_dialogue_cache_publish_empty","cup_u_dialogue_cache_store",
                     "cup_rt_string_is_null_or_empty","cup_aot_060045f7","cup_aot_06004605"):
            self.assertGreater(source.count(name),1)
        if os.getenv("ARM11_CC"):
            with tempfile.TemporaryDirectory() as tmp:
                aot.compile_object(source,Path(tmp)/"dialogue-tail.o",shlex.split(os.environ["ARM11_CC"]))
        proof["ctor_digest"]="wrong"
        with self.assertRaisesRegex(aot.Unsupported,"dialogue method receipt"):
            aot.emit_c(methods,[ctor,cctor],dialogue_progress_proof=proof,**opts)

    @unittest.skipUnless(os.getenv("ARM11_CC"), "requires ARM11 compiler")
    def test_dialogue_cache_and_string_branch_on_arm11(self):
        cc=shlex.split(os.environ["ARM11_CC"])
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            entry=p/"cache.c"
            entry.write_text(r"""
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#include "cuphead_playerdata_dialogue_cache.h"

static _Alignas(8) unsigned char first[1024], second[1024];

int main(void)
{
    static const uint16_t fixture[] = {88u};
    unsigned char *out = first;
    uint32_t accepted = 999u;
    if (!cup_rt_bind_arena(first,sizeof first) ||
        cup_u_dialogue_cache_read(&out) || out != first ||
        cup_u_dialogue_cache_store(0)) return 1;
    unsigned char *empty=cup_rt_intern_string(0,0);
    unsigned char *value=cup_rt_intern_string(fixture,1);
    if (!value || !empty || cup_u_dialogue_cache_publish_empty(value) ||
        !cup_u_dialogue_cache_publish_empty(empty) ||
        cup_u_dialogue_cache_publish_empty(empty) ||
        !cup_u_dialogue_cache_read(&out) || out!=empty ||
        !cup_rt_string_is_null_or_empty(out,&accepted) || accepted!=1) return 2;
    if (cup_u_dialogue_cache_store(first) || !cup_u_dialogue_cache_store(value) ||
        !cup_u_dialogue_cache_read(&out) || out!=value ||
        !cup_rt_string_is_null_or_empty(out,&accepted) || accepted!=0 ||
        !cup_u_dialogue_cache_store(0) || !cup_u_dialogue_cache_read(&out) || out ||
        !cup_rt_string_is_null_or_empty(out,&accepted) || accepted!=1) return 3;
    if (!cup_rt_bind_arena(second,sizeof second) || cup_u_dialogue_cache_read(&out) ||
        cup_u_dialogue_cache_store(value) || cup_u_dialogue_cache_publish_empty(empty)) return 4;
    empty=cup_rt_intern_string(0,0);
    if (!cup_u_dialogue_cache_publish_empty(empty) ||
        !cup_u_dialogue_cache_read(&out) || out!=empty) return 5;
    return 0;
}
""",encoding="ascii")
            ld=p/"entry.ld"
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            elf=p/"cache.elf"
            files=[native/n for n in ("cuphead_managed_string.c","cuphead_object_arena.c",
                                       "cuphead_playerdata_dialogue_cache.c")]
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-O2",
                            "-nostdlib","-ffreestanding",f"-I{native}",f"-Wl,-e,main,-T,{ld}",
                            str(entry),*map(str,files),"-o",str(elf)],check=True,capture_output=True)
            arm.FixedTimeTests.run_elf(self,elf)
