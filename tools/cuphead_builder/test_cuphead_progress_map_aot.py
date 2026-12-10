"""Execute original MapDataManager allocation without claiming save/phase boot."""
from copy import deepcopy
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import cuphead_arm11_aot as aot
    from . import cuphead_progress_startup_sites as progression
    from . import test_cuphead_fixed_time as arm
    from .cuphead_collision_layout import Metadata
    from .cuphead_player_startup_probe import enroll_map_startup
    from .cuphead_level_progress_managers import ProgressManagerError
except ImportError:
    import cuphead_arm11_aot as aot
    import cuphead_progress_startup_sites as progression
    import test_cuphead_fixed_time as arm
    from cuphead_collision_layout import Metadata
    from cuphead_player_startup_probe import enroll_map_startup
    from cuphead_level_progress_managers import ProgressManagerError


CTOR=0x06000f0d
OWNER="0x02000417"


def fixture_proof():
    fields={}
    for token,label,sig,offset in (("0x04001821","currentMap","06118be0",0),
                                  ("0x04001822","mapData","0615120501129054",4)):
        fields[token]=dict(owner="MapDataManager",owner_token=OWNER,symbol="MapDataManager::"+label,
                           signature_hex=sig,offset=offset,object_size=8)
    return dict(proves_runtime_enumeration=False,list_sites={(CTOR,0x94e45):(0x0a000693,0x04001822)},
                layouts=dict(object_sizes={OWNER:8},fields=fields,closed_list_slots={
                    "0x04001822":{"spec":"15120501129054","element":"0x02000415"}}))


def fixture_methods():
    def field(rid,symbol):
        return dict(kind="metadata_token",table="Field",rid=rid,symbol="MapDataManager::"+symbol,
                    declaring_type_token=OWNER)
    base=dict(kind="metadata_token",table="MemberRef",rid=0x18c,symbol="System.Object::.ctor",
              scope_assembly="mscorlib",scope_public_key_token="b77a5c561934e089",signature_hex="200001")
    new=dict(kind="metadata_token",table="MemberRef",rid=0x693,symbol="::.ctor",signature_hex="200001",
             scope_assembly="mscorlib",scope_public_key_token="b77a5c561934e089",
             declaring_symbol="System.Collections.Generic.List`1::.ctor",owner_type_spec_hex="15120501129054")
    ops=[(0x94e37,"ldarg.0","02",None),(0x94e38,"ldc.i4.3","19",None),
         (0x94e39,"stfld","7d21180004",field(0x1821,"currentMap")),
         (0x94e3e,"ldarg.0","02",None),(0x94e3f,"call","288c01000a",base),
         (0x94e44,"ldarg.0","02",None),(0x94e45,"newobj","739306000a",new),
         (0x94e4a,"stfld","7d22180004",field(0x1822,"mapData")),(0x94e4f,"ret","2a",None)]
    return {CTOR:dict(assembly="Assembly-CSharp.dll",type="MapDataManager",declaring_type_token=OWNER,name=".ctor",
                      signature_hex="200001",is_static=False,is_virtual=False,body_status="decoded",
                      exception_handlers=[],local_signature_hex="",
                      instructions=[dict(offset=o,opcode=op,bytes=bits,operand=arg) for o,op,bits,arg in ops])}


def emit(methods, proof, binding=True):
    fields,refs,sizes={},{},{}
    enroll_map_startup(proof,fields,refs,sizes)
    return aot.emit_c(methods,[CTOR],factories=(CTOR,),fields=fields,object_sizes=sizes,
                      ref_types=refs,enum32={"0x020002f8":"08"},
                      arena_ref_writes=True,map_progress_proof=proof if binding else None)


class MapProgressAotTests(unittest.TestCase):
    def test_startup_enrolls_only_map_and_rejects_conflicts_atomically(self):
        proof=fixture_proof()
        proof["layouts"]["fields"]["0x0400180a"]={"owner_token":"0x02000412"}
        proof["layouts"]["object_sizes"]["0x02000412"]=12
        fields,refs,sizes={}, {}, {OWNER:12}
        with self.assertRaisesRegex(ProgressManagerError,"progress_startup_map_layout_conflict"):
            enroll_map_startup(proof,fields,refs,sizes)
        self.assertEqual((fields,refs,sizes),({},{},{OWNER:12}))
        sizes.clear()
        proven=proof["layouts"]["fields"]["0x04001822"]
        fields["0x04001822"]=dict(proven,offset=16,object_size=32)
        provisional=deepcopy(fields)
        with self.assertRaises(ProgressManagerError):
            enroll_map_startup(proof,fields,refs,sizes)
        altered=deepcopy(provisional)
        altered["0x04001822"]["signature_hex"]="0608"
        with self.assertRaises(ProgressManagerError):
            enroll_map_startup(proof,fields,refs,sizes,altered)
        self.assertEqual((fields,refs,sizes),(provisional,{},{}))
        enroll_map_startup(proof,fields,refs,sizes,provisional)
        self.assertEqual(fields["0x04001822"],proven)
        enroll_map_startup(proof,fields,refs,sizes)
        self.assertEqual(set(fields),{"0x04001821","0x04001822"})
        self.assertEqual(refs,{OWNER:"MapDataManager"})
        self.assertEqual(sizes,{OWNER:8})

    def test_map_ctor_requires_proved_scoped_sites_and_layout(self):
        game=fixture_methods()
        proof=fixture_proof()
        source=emit(game,proof)
        self.assertIn("cup_progress_ref_list_create(2);",source)
        self.assertIn("cup_rt_store_ref(self+4u,",source)
        with self.assertRaises(aot.Unsupported):
            emit(game,proof,binding=False)
        for index,key,bad in (
            (6,"rid",0x697),(6,"owner_type_spec_hex","15120501129064"),(7,"rid",0x1824),
        ):
            altered=deepcopy(game)
            altered[CTOR]["instructions"][index]["operand"][key]=bad
            with self.subTest(index=index,key=key),self.assertRaises(aot.Unsupported):
                emit(altered,proof)
        proof["layouts"]["fields"]["0x04001822"]["offset"]=0
        with self.assertRaisesRegex(aot.Unsupported,"map progression field layout"):
            emit(game,proof)

    def execute_arm(self, source):
        cc=shlex.split(os.environ["ARM11_CC"])
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); m=p/"main.c"; obj=p/"original.o"; elf=p/"map.elf"; ld=p/"entry.ld"
            aot.compile_object(source,obj,cc)
            m.write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_progress_ref_list.h"
static _Alignas(8) unsigned char arena[1024];
extern unsigned char *cup_new_06000f0d(void);
static uint32_t word(const unsigned char *p) {
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *a=cup_new_06000f0d(), *b=cup_new_06000f0d();
    if (a==b || !cup_rt_matches_payload(a,0x02000417,8) || !cup_rt_matches_payload(b,0x02000417,8)
        || word(a)!=3 || word(b)!=3) return 2;
    unsigned char *la=(unsigned char *)(uintptr_t)word(a+4), *lb=(unsigned char *)(uintptr_t)word(b+4);
    CupProgressRefListState sa,sb;
    if (la==lb || !cup_progress_ref_list_state(CUP_PROGRESS_MAP_DATA,la,&sa)
        || !cup_progress_ref_list_state(CUP_PROGRESS_MAP_DATA,lb,&sb)
        || sa.items!=sb.items || sa.size || sb.size || sa.capacity || sb.capacity || sa.version || sb.version)
        return 3;
    if (cup_progress_ref_list_state(CUP_PROGRESS_LEVEL_DATA,la,&sa)) return 4;
    return 0;
}
""",encoding="ascii")
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                 "-ffreestanding","-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{ld}",
                 str(m),str(obj),str(native/"cuphead_object_arena.c"),str(native/"cuphead_progress_ref_list.c"),
                 "-o",str(elf)],check=True,capture_output=True)
            arm.FixedTimeTests.run_elf(self,elf)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"needs ARM11 compiler")
    def test_map_ctor_fixture_executes_arm11(self):
        self.execute_arm(emit(fixture_methods(),fixture_proof()))

    @unittest.skipUnless(all(os.getenv(k) for k in ("ARM11_CC","CUPHEAD_PRIVATE_AUDIT","CUPHEAD_ORIGINAL_GAME_ASSEMBLY")),
                         "needs untouched linked original DLLs and ARM11 compiler")
    def test_exact_linked_original_map_ctor_executes_on_arm11(self):
        audit=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=None
        try:
            md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
            methods=aot.read_methods(audit,"Assembly-CSharp.dll")
            proof=progression.prove_original_progress_startup(md,methods,aot.read_methods(audit,progression.CLR))
            self.execute_arm(emit(methods,proof))
        except Exception:
            self.fail("linked original map progression constructor execution unverified")
        finally:
            if md is not None:
                md.close()
