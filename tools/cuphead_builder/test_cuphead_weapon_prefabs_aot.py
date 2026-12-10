"""Original on-foot weapon dictionary AOT and explicit remaining locale boundary."""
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


class WeaponPrefabsAotTests(unittest.TestCase):
    @unittest.skipUnless(os.getenv("CUPHEAD_LOCAL_ARCHIVE") or os.getenv("CUPHEAD_PRIVATE_AUDIT"),
                         "requires authorized original audit")
    def test_original_getweapon_reads_canonical_dictionary_and_init_preserves_filter(self):
        local=os.getenv("CUPHEAD_LOCAL_ARCHIVE")
        log=Path(local)/"methods.jsonl" if local else Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl"
        game=aot.read_methods(log,"Assembly-CSharp.dll")
        init,get,setter=0x06003e93,0x06003e94,0x06003e95
        m={init:game[init],get:game[get],setter:game[setter],0x060012c4:{}}
        owner="0x02000a40"
        fields={f"0x0400{rid:04x}":dict(owner="WeaponPrefabs",owner_token=owner,offset=offset,object_size=12,
            signature_hex=sig,symbol="WeaponPrefabs::"+name) for rid,name,sig,offset in (
            (0x45a8,"weapons","0615122502118d5c12a974",0),(0x45a9,"weaponManager","0612a8e4",4),
            (0x45aa,"root","06120d",8))}
        # The fixture uses ordered ABI slots without claiming the scene layout.
        for index,field in ((2,"weaponManager"),(5,"root")):
            rid=game[init]["instructions"][index]["operand"]["rid"]
            for k,v in list(fields.items()):
                if v["symbol"]=="WeaponPrefabs::"+field:
                    fields[f"0x0400{rid:04x}"]=fields.pop(k)
                    break
        enum=dict(method=init,owner=0x02000a40,local_signature="0703118d5c1d118d5c08",enum=0x02000357,
            array_site=0x223bb9,array_local=1,array_brand="Weapon[]",enum_storage="signed_int32",enum_order="unsigned_word_order",
            enum_count=24,enum_wrapper=0x06000aff,enum_methodspec=0x2b00029b,array_element_site=0x223bc8,
            array_length_site=0x223bfd,covers_culture_sensitive_filter=False)
        d=dict(owner=0x02000a40,field=0x040045a8,field_signature="0615122502118d5c12a974",
          closed_signature="15122502118d5c12a974",key_type=0x02000357,value_type=0x02000a5d,serial_owner_ctor=0x06003e92,
          alloc=(init,0x223baf,0x0a000ae3,0x06000c6f),publish=(init,0x223bb4),get=(get,0x223c0d,0x0a000ae4,0x06000c8d),
          set=(setter,0x223d8b,0x0a000ae5,0x06000c8e),direct_uses={
            init:((0x223bb4,"stfld"),),get:((0x223c07,"ldfld"),),setter:((0x223d84,"ldfld"),)},covers_dictionary_runtime=False)
        proof=dict(original_find_player_controllers_verified=True,controller_type=0x020009d2,call_offset=1,
                   weapon_prefabs_enum=enum,weapon_prefabs_dictionary=d)
        cfg=dict(player_find_proof=proof,fields=fields,enum32={"0x02000357":"08"},unity_registry=True,arena_ref_writes=True,
                 external_types={"0x01000003":"UnityEngine.Transform"},ref_types={owner:"WeaponPrefabs",
                 "0x020009d2":"AbstractPlayerController","0x02000a39":"LevelPlayerWeaponManager",
                 "0x02000a5d":"AbstractLevelWeapon","0x02000a60":"FixtureWeapon","0x01000003":"UnityEngine.Transform"},
                 base_prefixes={"0x02000a60":"0x02000a5d"})
        source=aot.emit_c(m,[get],**cfg)
        self.assertIn("cup_u_weapon_dictionary_get(",source)
        self.assertIn("if (!cup_rt_matches_payload(self,0x02000a40u,12u)) { __builtin_trap(); }",source)
        with self.assertRaisesRegex(aot.Unsupported,"IL_223bca ldloca.s"):
            aot.emit_c(m,[init],**cfg)
        if not os.getenv("ARM11_CC"):
            return
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            obj,ld,elf,main=(root/name for name in ("get_weapon.o","entry.ld","check.elf","main.c"))
            cc=shlex.split(os.environ["ARM11_CC"])
            aot.compile_object(source,obj,cc)
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            main.write_text("""
#include "cuphead_object_arena.h"
#include "cuphead_weapon_dictionary.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
extern unsigned char *cup_aot_06003e94(unsigned char *,uint32_t);
static _Alignas(8) unsigned char arena[1024];
static int allowed(uint32_t t) { return t==0x02000a60u; }
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    unsigned char *prefabs=cup_rt_new(0x02000a40,12),*dict=cup_u_new_weapon_dictionary();
    unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4),*weapon=cup_rt_new(0x02000a60,4);
    if (!prefabs || !dict || !owner || !weapon || !cup_u_register(owner,owner) ||
        !cup_u_register(weapon,owner) || !cup_rt_store_ref(prefabs,dict,CUP_WEAPON_DICTIONARY_TAG) ||
        !cup_u_weapon_dictionary_set(dict,0x80000001u,allowed,weapon)) return 2;
    if (cup_aot_06003e94(prefabs,0x80000001u)!=weapon) return 3;
    return 0;
}
""")
            native=Path(__file__).with_name("native")
            subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding","-nostdlib",
              "-std=c11","-O2","-Wall","-Wextra","-Werror",f"-Wl,-e,main,-T,{ld}",f"-I{native}",str(main),
              *[str(native/(name+".c")) for name in ("cuphead_object_arena","cuphead_weapon_dictionary","cuphead_unity_objects")],
              str(obj),"-o",str(elf)],check=True)
            arm.FixedTimeTests.run_elf(self,elf)
