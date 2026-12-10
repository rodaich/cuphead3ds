"""Exercise the original character-specific jump reset on ARM11."""
import copy
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as fixed_test
    from .cuphead_arm11_aot import check_prefixes, class_token_at, compile_object, emit_c, read_methods
except ImportError:
    import test_cuphead_fixed_time as fixed_test
    from cuphead_arm11_aot import check_prefixes, class_token_at, compile_object, emit_c, read_methods

ASM = "Assembly-CSharp.dll"


def plan(index, methods):
    classes = {r["metadata_token"]: r for r in index["classes"] if r["assembly"] == ASM}

    def named(name):
        found = [r for r in classes.values() if r["full_name"] == name]
        assert len(found) == 1
        return found[0]

    def field(owner, name):
        return next(f for f in owner["field_metadata"] if f["name"] == name)

    fields, refs = {}, {}
    def add(owner, name, offset, payload_size):
        f = field(owner, name)
        key = owner["metadata_token"]
        refs[key] = owner["full_name"]
        fields[f["metadata_token"]] = dict(owner=owner["full_name"], owner_token=key,
            symbol=f"{owner['full_name']}::{name}", signature_hex=f["signature_hex"],
            offset=offset, object_size=payload_size)
        return f

    def child(f):
        sig = bytes.fromhex(f["signature_hex"])
        assert sig[:2] == b"\x06\x12"
        target, end = class_token_at(sig, 2)
        assert end == len(sig)
        return classes[target]

    motor, base, controller_base = (named(n) for n in ("LevelPlayerMotor", "AbstractLevelPlayerComponent", "AbstractPlayerController"))
    controller = child(add(base, "<player>k__BackingField", 0, 4))
    jump = child(add(motor, "jumpManager", 4, 12))
    dash = child(add(motor, "dashManager", 8, 12))
    cache = add(controller_base, "_stats", 0, 4)
    stats = child(cache)
    assert add(jump, "doubleJumped", 0, 4)["signature_hex"] == "0602"
    assert add(dash, "chaliceParryCoolDown", 0, 8)["signature_hex"] == "0602"
    assert add(dash, "chaliceParryCoolDownTimer", 4, 8)["signature_hex"] == "060c"
    assert add(stats, "isChalice", 0, 4)["signature_hex"] == "0602"
    refs[controller["metadata_token"]] = controller["full_name"]
    prefixes = {motor["metadata_token"]: base["metadata_token"], controller["metadata_token"]: controller_base["metadata_token"]}
    check_prefixes(prefixes, index, ASM, refs)

    mid, getter = next((t,m) for t,m in methods.items() if
        m["declaring_type_token"] == controller_base["metadata_token"] and m["name"] == "get_stats")
    getter = copy.deepcopy(getter)
    operand = next(i["operand"] for i in getter["instructions"] if
                   isinstance(i.get("operand"), dict) and i["operand"].get("table") == "MethodSpec")
    assert operand.get("symbol") == "GetComponent"
    expected = dict(declaring_symbol="UnityEngine.Component::GetComponent", scope_assembly="UnityEngine.CoreModule",
        signature_hex="3001001e00", instantiation_hex="0a01" + cache["signature_hex"][2:])
    assert all(key not in operand or operand[key] == val for key,val in expected.items())
    # The old private test audit lacks scoped generic metadata. Supplement
    # this test copy only; production AOT has no same-name fallback.
    operand.update(expected)
    root = next(t for t,m in methods.items() if m["declaring_type_token"] == motor["metadata_token"]
                and m["name"] == "ResetChaliceDoubleJump")
    src = emit_c(methods | {mid:getter}, [root], fields=fields,
                 ref_types=refs, base_prefixes=prefixes, unity_registry=True, arena_ref_writes=True)
    return root, src, {k:r["metadata_token"] for k,r in dict(motor=motor, controller=controller,
                                                             stats=stats, jump=jump, dash=dash).items()}


class ChaliceJumpTests(unittest.TestCase):
    def test_original_reset_chalice_paths_on_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        path, compiler = Path(audit), shlex.split(cc)
        root, source, tags = plan(json.loads((path/"types.json").read_text()), read_methods(path/"methods.jsonl",ASM))
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            compile_object(source, work/"game.o", compiler)
            (work/"test.ld").write_text("SECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            (work/"main.c").write_text(f"""
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
extern void cup_aot_{root:08x}(unsigned char *);
static void put(unsigned char *p,uint32_t x){{for(unsigned i=0;i<4;++i)p[i]=(unsigned char)(x>>(i*8));}}
static uint32_t get(unsigned char *p){{uint32_t x=0;for(unsigned i=0;i<4;++i)x|=(uint32_t)p[i]<<(i*8);return x;}}
#define CHECK(p) do{{if(!(p))return __LINE__;}}while(0)
int main(void){{
    _Alignas(8) unsigned char storage[256];
    CHECK(cup_rt_bind_arena(storage,sizeof storage));
    unsigned char *scene=cup_rt_new(0x02000001u,4),*motor=cup_rt_new({tags["motor"]}u,12);
    unsigned char *controller=cup_rt_new({tags["controller"]}u,4),*stats=cup_rt_new({tags["stats"]}u,4);
    unsigned char *jump=cup_rt_new({tags["jump"]}u,4),*dash=cup_rt_new({tags["dash"]}u,8);
    CHECK(scene&&motor&&controller&&stats&&jump&&dash);
    CHECK(cup_u_register(scene,scene)&&cup_u_register(controller,scene)&&cup_u_register(stats,scene));
    CHECK(cup_rt_store_ref(motor,controller,{tags["controller"]}u));
    CHECK(cup_rt_store_ref(motor+4,jump,{tags["jump"]}u)&&cup_rt_store_ref(motor+8,dash,{tags["dash"]}u));
    CHECK(!get(controller)); /* exercise original lazy lookup */
    jump[0]=1;jump[1]=0x92;dash[0]=1;dash[1]=0x73;put(dash+4,0x3e000000u);
    cup_aot_{root:08x}(motor); /* non-Chalice fixture */
    CHECK(!jump[0]&&jump[1]==0x92&&dash[0]==1&&dash[1]==0x73&&get(dash+4)==0x3e000000u);
    CHECK(get(controller)==(uint32_t)stats);
    jump[0]=1;stats[0]=1;
    cup_aot_{root:08x}(motor); /* Chalice fixture */
    CHECK(!jump[0]&&jump[1]==0x92&&!dash[0]&&dash[1]==0x73&&!get(dash+4));
    return 0;
}}
""")
            native = Path(__file__).resolve().with_name("native")
            subprocess.run([*compiler,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-fno-sanitize=all","-O2","-nostdlib",
                            f"-Wl,-e,main,-T,{work/'test.ld'}","-I",str(native),str(work/"game.o"),
                            str(work/"main.c"),str(native/"cuphead_object_arena.c"),
                            str(native/"cuphead_unity_objects.c"),"-o",str(work/"test.elf")],check=True)
            fixed_test.FixedTimeTests.run_elf(self,work/"test.elf")


if __name__ == "__main__":
    unittest.main()
