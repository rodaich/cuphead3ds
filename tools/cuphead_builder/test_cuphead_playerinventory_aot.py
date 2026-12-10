"""Native constructor execution for bounded original inventory initialization."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import cuphead_arm11_aot as aot
    from . import cuphead_playerinventory_layout as proof
    from . import test_cuphead_fixed_time as arm
    from .cuphead_collision_layout import Metadata
except ImportError:
    import cuphead_arm11_aot as aot
    import cuphead_playerinventory_layout as proof
    import test_cuphead_fixed_time as arm
    from cuphead_collision_layout import Metadata


def fixture_methods():
    def ins(o,op,operand=None,data=None):
        return dict(offset=o,opcode=op,operand=operand,bytes=data)
    def meta(table,rid,symbol,owner=None):
        item=dict(kind="metadata_token",table=table,rid=rid,symbol=symbol)
        if owner is not None:
            item["declaring_type_token"]=owner
        return item
    def row(token,label,ops):
        return dict(assembly="Assembly-CSharp.dll",declaring_type_token=token,type=label,
                    name=".ctor",signature_hex="200001",is_static=False,is_virtual=False,
                    body_status="decoded",exception_handlers=[],instructions=ops)
    base=dict(meta("MemberRef",0x18c,"System.Object::.ctor"),scope_assembly="mscorlib",
              scope_public_key_token="b77a5c561934e089",signature_hex="200001")
    left=meta("Field",0x1800,"PlayerInventories::playerOne","0x02000410")
    right=meta("Field",0x1801,"PlayerInventories::playerTwo","0x02000410")
    child=meta("MethodDef",0xef0,"PlayerInventory::.ctor")
    parent=[ins(0x9449d,"ldarg.0"),ins(0x9449e,"newobj",child),ins(0x944a3,"stfld",left),
            ins(0x944a8,"ldarg.0"),ins(0x944a9,"newobj",child),ins(0x944ae,"stfld",right),
            ins(0x944b3,"ldarg.0"),ins(0x944b4,"call",base),ins(0x944b9,"ret")]
    inv=[ins(0x944ec,"ldarg.0"),ins(0x944ed,"call",base),ins(0x944f2,"ldarg.0"),ins(0x944f3,"ldc.i4.0"),
         ins(0x944f4,"stfld",meta("Field",0x1803,"PlayerInventory::money","0x02000411"))]
    for e,(rid,label) in zip(proof.LISTS,((0x1805,"_weapons"),(0x1806,"_supers"),(0x1807,"_charms"))):
        pos=e[-1]
        member=dict(meta("MemberRef",e[4]&0xffffff,"::.ctor"),signature_hex="200001")
        field=meta("Field",rid,"PlayerInventory::"+label,"0x02000411")
        inv.extend((ins(pos-1,"ldarg.0"),ins(pos,"newobj",member,"73"+e[4].to_bytes(4,"little").hex()),
                    ins(pos+5,"stfld",field,"7d"+(0x04000000|rid).to_bytes(4,"little").hex())))
    add=dict(meta("MemberRef",0x67d,"::Add"),signature_hex="2001011300",owner_type_spec_hex=proof.LISTS[0][5],
             declaring_symbol="System.Collections.Generic.List`1::Add",scope_assembly="mscorlib",
             scope_public_key_token="b77a5c561934e089")
    for idx,seed in enumerate((0x44552211,-1)):
        site=0x94525+idx*16
        inv.extend((ins(site-11,"ldarg.0"),ins(site-10,"ldfld",meta("Field",0x1805,"PlayerInventory::_weapons",
                    "0x02000411"),"7b05180004"),ins(site-5,"ldc.i4",seed),ins(site,"callvirt",add.copy(),"6f7d06000a")))
    inv.append(ins(0x9453a,"ret"))
    game={proof.INVENTORIES_CTOR:row("0x02000410","PlayerInventories",parent),
          proof.INVENTORY_CTOR:row("0x02000411","PlayerInventory",inv)}
    game[0x060012c4]={"assembly":"Assembly-CSharp.dll","declaring_type_token":"0x02000491",
                     "type":"Level","name":"CreatePlayers"}
    return game


def fixture_proof():
    return {"layouts":{owner:{"payload_size":size,"fields":{t:(o,k) for t,_,_,o,k in proof.FIELDS[owner]
             if o is not None}} for owner,size in ((proof.INVENTORIES,12),(proof.INVENTORY,20))},
            "closed_list_ctors":{r[-1]:(r[4],r[0],r[5]) for r in proof.LISTS},
            "weapon_add_sites":(0x94525,0x94535),"weapon_initial_growth_capacity":4,
            "supports_general_runtime_list":False}


def emit(game, verified):
    fields, sizes={},{}
    refs={"0x020009d2":"AbstractPlayerController"}
    binding=dict(original_find_player_controllers_verified=True,call_offset=0,controller_type=0x020009d2)
    if verified is not None:
        proof.enroll_inventory_startup(verified,fields,refs,sizes)
        binding["inventory"]=verified
    return aot.emit_c(game,[proof.INVENTORIES_CTOR],factories=(proof.INVENTORIES_CTOR,),fields=fields,
                      ref_types=refs,object_sizes=sizes,arena_ref_writes=True,unity_registry=True,
                      player_find_proof=binding)


class PlayerInventoryAotTests(unittest.TestCase):
    def test_exact_admission_and_refusal(self):
        game=fixture_methods()
        source=emit(game,fixture_proof())
        self.assertIn("cup_u_new_playerdata_weapon_list();",source)
        self.assertIn("cup_u_new_playerdata_super_list();",source)
        self.assertIn("cup_u_new_playerdata_charm_list();",source)
        self.assertEqual(source.count("if (!cup_u_playerdata_weapon_list_add("),2)
        with self.assertRaises(aot.Unsupported):
            emit(game,None)
        for n,k,bad in ((6,"rid",0x687),(7,"rid",0x1806),(17,"rid",0x67c),
                        (17,"scope_public_key_token",""),(17,"owner_type_spec_hex",proof.LISTS[1][5])):
            game=fixture_methods()
            game[proof.INVENTORY_CTOR]["instructions"][n]["operand"][k]=bad
            with self.subTest(n=n,k=k),self.assertRaisesRegex(aot.Unsupported,"unverified"):
                emit(game,fixture_proof())
        bad_proof=fixture_proof()
        bad_proof["weapon_initial_growth_capacity"]=8
        with self.assertRaisesRegex(aot.Unsupported,"inventory closed list proof"):
            emit(fixture_methods(),bad_proof)

    def execute_arm(self, source, seeds):
        cc=shlex.split(os.environ["ARM11_CC"])
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); m=p/"main.c"; obj=p/"native.o"; elf=p/"fixture.elf"; ld=p/"entry.ld"
            aot.compile_object(source,obj,cc)
            m.write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_playerdata_list.h"
static _Alignas(8) unsigned char arena[1024];
extern unsigned char *cup_new_06000eee(void);
static uint32_t word(const unsigned char *p) {
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}
static const unsigned char *ref(const unsigned char *p) {
    return (const unsigned char *)(uintptr_t)word(p);
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *pair=cup_new_06000eee();
    if (!cup_rt_matches_payload(pair,0x02000410,12)) return 2;
    const unsigned char *one=ref(pair+4), *two=ref(pair+8);
    if (one==two || !cup_rt_matches_payload(one,0x02000411,20)
                 || !cup_rt_matches_payload(two,0x02000411,20)) return 3;
    CupPlayerDataListInitialState prior={0}, cur;
    const unsigned char *last_weapon=0, *last_items=0, *last_super=0, *last_charm=0;
    for (unsigned ix=0; ix<2; ++ix) {
        const unsigned char *actor=ix ? two : one;
        const unsigned char *w=ref(actor+8), *s=ref(actor+12), *c=ref(actor+16);
        if (w==last_weapon || s==last_super || c==last_charm || word(actor) || actor[4]
            || !cup_rt_matches_payload(w,CUP_PLAYERDATA_WEAPON_LIST_TAG,12)
            || !cup_u_read_initial_playerdata_list(CUP_PLAYERDATA_LIST_SUPER,s,&cur)
            || (ix && cur.items!=prior.items))
            return 4;
        prior=cur;
        if (!cup_u_read_initial_playerdata_list(CUP_PLAYERDATA_LIST_CHARM,c,&cur)
            || cur.items==prior.items || word(w+4)!=2 || word(w+8)!=2) return 5;
        const unsigned char *items=ref(w);
        if (items==last_items || !cup_rt_matches_payload(items,CUP_PLAYERDATA_WEAPON_ARRAY_TAG,24)
            || word(items)!=4 || word(items+4)!=4 || word(items+8)!=SEEDA
            || word(items+12)!=SEEDB || word(items+16) || word(items+20)) return 6;
        last_weapon=w; last_items=items; last_super=s; last_charm=c;
    }
    return 0;
}
""".replace("SEEDA",hex(seeds[0]&0xffffffff)+"u").replace("SEEDB",hex(seeds[1]&0xffffffff)+"u"),encoding="ascii")
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                 "-ffreestanding","-nostdlib","-O2",f"-I{native}",f"-Wl,-e,main,-T,{ld}",
                 str(m),str(obj),str(native/"cuphead_object_arena.c"),str(native/"cuphead_playerdata_list.c"),
                 "-o",str(elf)],check=True,capture_output=True)
            arm.FixedTimeTests.run_elf(self,elf)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"set ARM11_CC")
    def test_execute_inventory_constructor_fixture_arm11(self):
        self.execute_arm(emit(fixture_methods(),fixture_proof()),(0x44552211,-1))

    @unittest.skipUnless(all(os.getenv(k) for k in ("ARM11_CC","CUPHEAD_PRIVATE_AUDIT","CUPHEAD_ORIGINAL_GAME_ASSEMBLY")),
                         "needs untouched linked original assemblies and ARM11 compiler")
    def test_execute_exact_original_inventory_constructors_arm11(self):
        audit=Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        md=None
        try:
            md=Metadata(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]))
            game=aot.read_methods(audit,"Assembly-CSharp.dll")
            report=proof.prove_inventory_startup(md,game,aot.read_methods(audit,proof.CLR))
            seeds=tuple(game[proof.INVENTORY_CTOR]["instructions"][p]["operand"] for p in (16,20))
            self.execute_arm(emit(game,report),seeds)
        except Exception:
            self.fail("linked original inventory constructor execution unverified")
        finally:
            if md is not None:
                md.close()
