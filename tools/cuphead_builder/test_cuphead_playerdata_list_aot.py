"""Checked ARM11 AOT lowering for the original two closed list newobj sites."""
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

OWNER="0x0200040b"
ZONE_ROOT=0x06000e82
PUZZLE_ROOT=0x06000e89


def fixture():
    """Synthetic truncated bodies exercise the exact layout and AOT ABI."""
    def row(name, ops, owner=OWNER, label="PlayerData", locals_hex=""):
        return dict(type=label,name=name,assembly="Assembly-CSharp.dll",declaring_type_token=owner,
                    signature_hex="200001",is_static=False,is_virtual=False,body_status="decoded",
                    exception_handlers=[],local_signature_hex=locals_hex,init_locals=True,
                    instructions=[dict(offset=o,opcode=op,operand=arg,bytes=data) for o,op,arg,data in ops])
    zone=dict(kind="metadata_token",table="MemberRef",rid=0x67c,symbol="::.ctor",signature_hex="200001")
    puzzle=dict(zone,rid=0x183,owner_type_spec_hex="1512050108",scope_assembly="mscorlib",
                scope_public_key_token="b77a5c561934e089",declaring_symbol="System.Collections.Generic.List`1::.ctor")
    field=dict(kind="metadata_token",table="Field",rid=0x17d2,declaring_type_token=OWNER,
               symbol="PlayerData::usedChessBossZones")
    methods={
        ZONE_ROOT:row(".ctor",[(0x92524,"ldarg.0",None,"02"),(0x92525,"newobj",zone,"737c06000a"),
                              (0x9252a,"stfld",field,"7dd2170004"),(0x9252f,"ret",None,"2a")]),
        PUZZLE_ROOT:row("CreateCursePuzzleVariables",
                       [(0x926ac,"newobj",puzzle,"738301000a"),(0x926b1,"stloc.1",None,"0b"),
                        (0x926b2,"ldloc.1",None,"07"),(0x926b3,"pop",None,"26"),
                        (0x926b4,"ret",None,"2a")],locals_hex="0704151205010815120501080808"),
        0x060012c4:row("CreatePlayers",[(1,"ret",None,"2a")],owner="0x02000491",label="Level"),
    }
    shape=dict(original_playerdata_lists_verified=True,zone_ctor_method=ZONE_ROOT,zone_ctor_site=0x92525,
        zone_ctor_member=0x0a00067c,zone_element_type=0x02000933,zone_store_field=0x040017d2,
        puzzle_init_method=PUZZLE_ROOT,puzzle_int32_sites={"ctor":(0x926ac,)},mono_ctor=0x06000d09,
        mono_cctor=0x06000d0d,mono_get_count=0x06000d5b,element_width=4,element_has_references=False,
        initial_count=0,initial_capacity=0,initial_version=0,covers_mutator_runtime=False)
    receipt=dict(original_find_player_controllers_verified=True,call_offset=0,controller_type=0x020009d2,
                 playerdata_lists=shape)
    opts=dict(fields={"0x040017d2":dict(owner="PlayerData",owner_token=OWNER,symbol=field["symbol"],
                                            signature_hex="061512050111a4cc",offset=28,object_size=104)},
              object_sizes={OWNER:104},ref_types={OWNER:"PlayerData","0x020009d2":"AbstractPlayerController"},
              unity_registry=True,arena_ref_writes=True)
    return methods,receipt,opts


def fixture_puzzle_array(receipt):
    receipt.update(
        puzzle_layout={"playerdata_puzzle_layout_verified":True,"owner":0x0200040b,"field":0x040017cf,
                       "offset":16,"payload_bytes":104,"int32_array_stride":4},
        save_slot={"original_playerdata_slot_verified":True,"method":0x06000e88,
                   "save_files_reads":(0x92614,0x9261e,0x92649,0x92666,0x92677,0x9268a,0x92696),
                   "key_array_reads":(0x92625,0x92631,0x9265a),
                   "new_typed_array":0x92638,"save_files_publish":0x9263d},
        save_index={"getter":0x06000e83,"setter":0x06000e84,"cctor":0x06000edc,
                    "index_field":0x040017bb,"keys_field":0x040017b7,
                    "clamp_member":0x0a0001f9,"key_count":3})
    receipt["playerdata_lists"]["puzzle_array"]={"element":0x01000090,"field":0x040017cf,
        "count":3,"sites":tuple(aot.PLAYERDATA_PUZZLE_ARRAY)}


class PlayerDataListAotTests(unittest.TestCase):
    @staticmethod
    def emit(roots=(ZONE_ROOT,PUZZLE_ROOT), config=None):
        methods,receipt,opts=config or fixture()
        return aot.emit_c(methods,list(roots),player_find_proof=receipt,**opts)

    def test_proof_and_exact_legacy_and_scoped_member_sites(self):
        source=self.emit()
        self.assertIn("cup_u_new_playerdata_zone_list();",source)
        self.assertIn("cup_u_new_playerdata_int32_list();",source)
        self.assertIn("0x02b00003u",source)
        for root,n,key,bad in (
            (ZONE_ROOT,1,"rid",0x183),
            (ZONE_ROOT,1,"table","MethodDef"),
            (ZONE_ROOT,1,"signature_hex","20010108"),
            (ZONE_ROOT,2,"rid",0x17d3),
            (PUZZLE_ROOT,0,"scope_public_key_token",""),
            (PUZZLE_ROOT,0,"owner_type_spec_hex","1512050111a4cc"),
        ):
            methods,proof,opts=fixture()
            methods[root]["instructions"][n]["operand"][key]=bad
            with self.subTest(root=root,key=key),self.assertRaisesRegex(aot.Unsupported,"unverified"):
                self.emit(config=(methods,proof,opts))

    def test_absent_or_incomplete_proofs_refuse(self):
        methods,receipt,opts=fixture()
        del receipt["playerdata_lists"]
        for root in (ZONE_ROOT,PUZZLE_ROOT):
            with self.subTest(root=root),self.assertRaises(aot.Unsupported):
                self.emit((root,),(methods,receipt,opts))
        methods,receipt,opts=fixture()
        receipt["playerdata_lists"]["zone_element_type"]=0x02000934
        with self.assertRaisesRegex(aot.Unsupported,"closed value-list proof or layout"):
            self.emit(config=(methods,receipt,opts))
        for location, key, value in (("instructions","bytes","738301000a"),
                                    ("instructions","offset",0x92526),("method","type","Other")):
            data=fixture()
            row=data[0][ZONE_ROOT]
            (row["instructions"][1] if location=="instructions" else row)[key]=value
            with self.subTest(location=location,key=key),self.assertRaises(aot.Unsupported):
                self.emit(config=data)
        data=fixture()
        data[0][PUZZLE_ROOT]["local_signature_hex"]="0704151205010815120501080809"
        with self.assertRaisesRegex(aot.Unsupported,"Int32 list locals"):
            self.emit(config=data)

    @unittest.skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE"),"requires authorized archived original methods")
    def test_archived_puzzle_append_count_and_index_compile_without_random_substitute(self):
        folder=Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])
        methods,receipt,opts=fixture()
        original=aot.read_methods(folder/"methods.jsonl","Assembly-CSharp.dll")[PUZZLE_ROOT]
        # Exercise actual Add prefix; call Count/index separately in the fixture
        # without claiming the original RNG, loop or Remove was executed.
        prefix=[dict(v) for v in original["instructions"] if v["offset"]<0x926ea]
        positions={v["offset"]:v for v in original["instructions"]}
        suffix=[
            dict(offset=0x926ea,opcode="ldloc.1",bytes="07"),
            dict(positions[0x92703]),dict(offset=0x92708,opcode="pop",bytes="26"),
            dict(offset=0x92709,opcode="ldloc.1",bytes="07"),
            dict(offset=0x9270a,opcode="ldc.i4.0",bytes="16"),
            dict(positions[0x92717]),dict(offset=0x9271c,opcode="pop",bytes="26"),
            dict(offset=0x9271d,opcode="ret",bytes="2a")]
        methods[PUZZLE_ROOT]=dict(original,instructions=prefix+suffix)
        proof=receipt["playerdata_lists"]
        proof["puzzle_int32_sites"].update(add=(0x926b4,0x926bb,0x926c2,0x926c9,0x926d0,0x926d7,0x926de,0x926e5),
                                           count=(0x92703,),item=(0x92717,0x92720))
        with self.assertRaisesRegex(aot.Unsupported,"unverified original PlayerData Int32 list call"):
            self.emit((PUZZLE_ROOT,),(methods,receipt,opts))
        proof["puzzle_native_prefix"]=dict(closed_spec="1512050108",first_capacity=4,second_capacity=8,
            mono_tokens=(0x06000d1d,0x06000d5b,0x06000d5c),managed_exception_dispatch=False,remove_authenticated=False)
        source=self.emit((PUZZLE_ROOT,),(methods,receipt,opts))
        self.assertEqual(source.count("if (!cup_u_playerdata_int32_list_add("),8)
        self.assertIn("if (!cup_u_playerdata_int32_list_count(",source)
        self.assertIn("if (!cup_u_playerdata_int32_list_get_item(",source)
        if os.getenv("ARM11_CC"):
            with tempfile.TemporaryDirectory() as tmp:
                aot.compile_object(source,Path(tmp)/"puzzle-prefix.o",shlex.split(os.environ["ARM11_CC"]))
        proof["puzzle_int32_sites"]["add"]=(0x926bb,)
        with self.assertRaisesRegex(aot.Unsupported,"unverified original PlayerData Int32 list call"):
            self.emit((PUZZLE_ROOT,),(methods,receipt,opts))

    @unittest.skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE"),"requires authorized archived original methods")
    def test_archived_puzzle_array_preserves_checked_publish_and_element_store(self):
        methods,receipt,opts=fixture()
        folder=Path(os.environ["CUPHEAD_LOCAL_ARCHIVE"])
        game=aot.read_methods(folder/"methods.jsonl","Assembly-CSharp.dll")
        original=game[PUZZLE_ROOT]
        positions={v["offset"]:v for v in original["instructions"]}
        ops=[dict(positions[i]) for i in (0x926ee,0x926ef,0x926f0,0x926f5,0x9270e,0x9270f,
                                         0x92701,0x92701,0x9271c,0x92730,0x92731,0x92736)]
        ops[6]["offset"],ops[7]["offset"]=0x92714,0x92715
        ops += [dict(offset=0x92737,opcode="pop",bytes="26"),
                dict(offset=0x92738,opcode="ret",bytes="2a")]
        methods.update({PUZZLE_ROOT:dict(original,instructions=ops),
                        0x06000e88:game[0x06000e88],0x06000e83:game[0x06000e83]})
        fixture_puzzle_array(receipt)
        source=self.emit((PUZZLE_ROOT,),(methods,receipt,opts))
        self.assertIn("cup_u_new_playerdata_puzzle(s_1);",source)
        self.assertIn("cup_u_write_playerdata_puzzle(self,p_1)",source)
        self.assertIn("cup_u_store_playerdata_puzzle_word(p_0,s_1,s_2)",source)
        self.assertIn("cup_u_playerdata_puzzle_length(p_0,&s_0)",source)
        if os.getenv("ARM11_CC"):
            with tempfile.TemporaryDirectory() as tmp:
                aot.compile_object(source,Path(tmp)/"puzzle-array.o",shlex.split(os.environ["ARM11_CC"]))
        ops[2]["operand"]=dict(ops[2]["operand"],rid=0x91)
        with self.assertRaisesRegex(aot.Unsupported,"unverified original PlayerData puzzle allocation"):
            self.emit((PUZZLE_ROOT,),(methods,receipt,opts))

    @unittest.skipUnless(os.getenv("ARM11_CC") and (os.getenv("CUPHEAD_LOCAL_ARCHIVE") or os.getenv("CUPHEAD_PRIVATE_AUDIT")),
                         "needs ARM11 toolchain and authorized original methods")
    def test_original_puzzle_body_runs_with_controlled_draw_fixture(self):
        cc=shlex.split(os.environ["ARM11_CC"])
        native=Path(__file__).with_name("native")
        archive=os.getenv("CUPHEAD_LOCAL_ARCHIVE")
        log=(Path(archive)/"methods.jsonl" if archive else
             Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl")
        game=aot.read_methods(log,"Assembly-CSharp.dll")
        methods,receipt,opts=fixture()
        methods.update({token:game[token] for token in (PUZZLE_ROOT,0x06000e88,0x06000e83)})
        fixture_puzzle_array(receipt)
        receipt["puzzle_random"]={"caller":0x06000e89,"callsite":0x92708,"member":0x0a000172,
            "wrapper":0x06000b40,"native_draw":0x06000b41,"draw_count":3,"min_inclusive":0,
            "max_exclusive":"current_closed_int32_list_size","state_word_count":4,
            "covers_native_state_transitions":False}
        proof=receipt["playerdata_lists"]
        proof["puzzle_int32_sites"].update(add=(0x926b4,0x926bb,0x926c2,0x926c9,0x926d0,0x926d7,0x926de,0x926e5),
            count=(0x92703,),item=(0x92717,0x92720),remove=(0x92725,))
        proof["puzzle_native_prefix"]={"closed_spec":"1512050108","first_capacity":4,"second_capacity":8,
            "mono_tokens":(0x06000d1d,0x06000d5b,0x06000d5c),"managed_exception_dispatch":False,
            "remove_authenticated":False}
        with self.assertRaisesRegex(aot.Unsupported,"Int32 list Remove"):
            self.emit((PUZZLE_ROOT,),(methods,receipt,opts))
        proof["puzzle_native_remove"]={"closed_spec":"1512050108","remove_method":0x06000d4c,
            "first_match":True,"clears_tail":True,"managed_exception_dispatch":False}
        src=self.emit((PUZZLE_ROOT,),(methods,receipt,opts))
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); obj=p/"puzzle.o"; ld=p/"entry.ld"; elf=p/"check.elf"; c=p/"main.c"
            aot.compile_object(src,obj,cc)
            c.write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_startup_random.h"
#include "cuphead_save_slot_array.h"
static _Alignas(8) unsigned char arena[1024];
extern void cup_aot_06000e89(unsigned char *);
static unsigned draws;
static unsigned char *actor;
static int replay(void *state,uint32_t min,uint32_t max,uint32_t *out) {
    unsigned char *dest=0;
    if (state!=actor || draws>=3 || min!=0 || max!=8-draws ||
        !cup_u_read_playerdata_puzzle(actor,&dest) || !dest) return 0;
    // List mutates 0..7 -> [0,1,2,4,5,6,7] -> [0,1,2,4,5,7].
    const unsigned indices[3]={3,5,0};
    const unsigned previous[3]={3,6,0};
    if (draws) {
        unsigned char *prior=cup_rt_array_element(dest,CUP_PLAYERDATA_PUZZLE_ARRAY_TAG,draws-1);
        if (!prior || prior[0]!=previous[draws-1]) return 0;
    }
    *out=indices[draws++];
    return 1;
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    actor=cup_rt_new(0x0200040bu,104);
    if (!actor || !cup_u_bind_startup_random(replay,actor)) return 2;
    cup_aot_06000e89(actor);
    unsigned char *dest=0;
    if (draws!=3 || !cup_u_read_playerdata_puzzle(actor,&dest)) return 3;
    const unsigned expected[3]={3,6,0};
    for (unsigned i=0;i<3;i++) {
        unsigned char *word=cup_rt_array_element(dest,CUP_PLAYERDATA_PUZZLE_ARRAY_TAG,i);
        if (!word || word[0]!=expected[i] || word[1] || word[2] || word[3]) return 4;
    }
    return 0;
}
""",encoding="ascii")
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                "-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{ld}",str(c),str(obj),
                *[str(native/name) for name in ("cuphead_object_arena.c","cuphead_startup_random.c",
                                               "cuphead_save_slot_array.c","cuphead_playerdata_list.c")],
                "-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_link_generated_constructor_prefixes_and_execute_arm11(self):
        cc=shlex.split(os.environ["ARM11_CC"])
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            tmp=Path(tmp)
            obj=tmp/"native.o"; elf=tmp/"fixture.elf"; ld=tmp/"entry.ld"; m=tmp/"main.c"
            aot.compile_object(self.emit(),obj,cc)
            m.write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_playerdata_list.h"
static _Alignas(8) unsigned char arena[512];
extern void cup_aot_06000e82(unsigned char *);
extern void cup_aot_06000e89(unsigned char *);
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *actor=cup_rt_new(0x0200040bu,104);
    if (!actor) return 2;
    cup_aot_06000e82(actor);
    uint32_t word=(uint32_t)actor[28] | (uint32_t)actor[29]<<8 |
                  (uint32_t)actor[30]<<16 | (uint32_t)actor[31]<<24;
    CupPlayerDataListInitialState s;
    if (!cup_u_read_initial_playerdata_list(CUP_PLAYERDATA_LIST_ZONE,
                                            (unsigned char *)(uintptr_t)word,&s) || s.size || s.version)
        return 3;
    uint32_t before=cup_rt_allocation_checkpoint();
    cup_aot_06000e89(actor);
    uint32_t after=cup_rt_allocation_checkpoint();
    if (after-before!=40) return 4;
    cup_aot_06000e89(actor);
    return cup_rt_allocation_checkpoint()-after==24 ? 0 : 5;
}
""",encoding="ascii")
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                 "-ffreestanding","-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{ld}",
                 str(m),str(obj),str(native/"cuphead_object_arena.c"),str(native/"cuphead_playerdata_list.c"),
                 "-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
