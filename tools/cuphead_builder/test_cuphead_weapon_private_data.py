"""Private same-image enum metadata → generated C → two independent ARM11 arrays."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import cuphead_weapon_private_data as p
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import cuphead_weapon_private_data as p
    import test_cuphead_fixed_time as arm


class WeaponPrivateDataTests(unittest.TestCase):
    def compile_private(self,words):
        cc=shlex.split(os.environ["ARM11_CC"])
        native=Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            src,main,ld,elf=(root/n for n in ("private-weapon.c","private-test.c","entry.ld","check.elf"))
            p.exclusive_write(src,p.render_private_source(words))
            expected=", ".join(f"0x{w:08x}u" for w in words)
            p.exclusive_write(main,('''
#include "cuphead_object_arena.h"
#include "cuphead_weapon_values.h"
#include "cuphead_ue_weapon_metadata.h"
static _Alignas(8) unsigned char arena[4096];
static const uint32_t expected[]={'''+expected+'''};
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena) || cup_u_clone_weapon_values() ||
        !cup_u_install_original_weapon_values() || cup_u_install_original_weapon_values())
        return 1;
    unsigned char *a=cup_u_clone_weapon_values(),*b=cup_u_clone_weapon_values();
    uint32_t count=0;
    if (!a || !b || a==b || !cup_u_weapon_values_length(a,&count) || count!=24)
        return 2;
    for (uint32_t i=0;i<count;++i) {
        uint32_t lhs=0,rhs=0;
        if (!cup_u_weapon_values_element(a,i,&lhs) ||
            !cup_u_weapon_values_element(b,i,&rhs) || lhs!=expected[i] || rhs!=expected[i])
            return 3;
    }
    return 0;
}
''').encode("ascii"))
            ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",encoding="ascii")
            built=subprocess.run([*cc,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                "-nostdlib","-std=c11","-O2","-Wall","-Wextra","-Werror",f"-I{native}",f"-Wl,-e,main,-T,{ld}",
                str(src),str(main),str(native/"cuphead_weapon_values.c"),str(native/"cuphead_object_arena.c"),
                "-o",str(elf)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False)
            self.assertEqual(built.returncode,0,"private weapon metadata ARM11 link rejected")
            arm.FixedTimeTests.run_elf(self,elf,instruction_budget=350000)

    def test_invalid_unsigned_order_and_width_never_emit_private_unit(self):
        for bad in (tuple(range(23))+(0,),tuple(range(23))+(-1,),tuple(range(23)),tuple(range(23))+(True,)):
            with self.assertRaisesRegex(ValueError,"weapon_enum_unverified_unsigned_words"):
                p.render_private_source(bad)

    @unittest.skipUnless(os.getenv("ARM11_CC"),"requires ARM11_CC")
    def test_fixture_enrolls_independent_unsigned_arrays_on_arm11(self):
        self.compile_private(tuple(range(20))+(0x7fffffff,0x80000000,0x80000000,0xffffffff))

    @unittest.skipUnless(all(os.getenv(n) for n in ("ARM11_CC","CUPHEAD_PRIVATE_AUDIT","CUPHEAD_ORIGINAL_GAME_ASSEMBLY")),
                          "requires authorized linked original game and signed mscorlib")
    def test_private_original_enum_metadata_assembles_without_public_values(self):
        try:
            words=p.private_words(Path(os.environ["CUPHEAD_ORIGINAL_GAME_ASSEMBLY"]),
                                  Path(os.environ["CUPHEAD_PRIVATE_AUDIT"])/"CUPHEAD-MANAGED-METHODS.jsonl")
        except Exception:
            self.fail("private original Weapon enum source proof rejected")
        self.compile_private(words)
