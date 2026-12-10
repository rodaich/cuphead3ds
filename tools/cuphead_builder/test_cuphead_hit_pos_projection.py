"""Run the original HandleRaycasts nested Hit.pos.y borrow without aliasing."""
import copy
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

try:
    from . import cuphead_arm11_aot as aot
    from . import test_cuphead_fixed_time as arm
except ImportError:
    import cuphead_arm11_aot as aot
    import test_cuphead_fixed_time as arm

GAME, CORE = "Assembly-CSharp.dll", "UnityEngine.CoreModule.dll"
NATIVE = Path(__file__).resolve().with_name("native")
VEC = "0x0100000b"
ROOT = 0x06003dae


class HitPosProjectionTests(unittest.TestCase):
    def test_original_raycasts_hit_y_field_shape_and_projection_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        log = folder/"CUPHEAD-MANAGED-METHODS.jsonl"
        canonical = log.is_file()
        if not canonical:
            log = folder/"methods.jsonl"
        game, core = aot.read_methods(log,GAME), aot.read_methods(log,CORE)
        original = game[ROOT]
        type_path = folder/("CUPHEAD-MANAGED-TYPE-INDEX.json" if canonical else "types.json")
        raw = json.loads(type_path.read_text())
        owners = {"0x02000a1f":"LevelPlayerMotor","0x02000a2d":"DirectionManager","0x02000a2e":"Hit"}
        classes = [r for r in raw["classes"] if r["assembly"]==GAME and r["metadata_token"] in owners]
        vec = [r for r in raw["classes"] if r["assembly"]==CORE and r["full_name"]=="UnityEngine.Vector2"]
        legacy = not canonical and "type_references" not in raw
        classes += [dict(r,layout_kind=r.get("layout_kind","sequential")) if legacy else r for r in vec]
        refs = ([dict(assembly=GAME,metadata_token=VEC,full_name="UnityEngine.Vector2",scope_assembly="UnityEngine.CoreModule")]
                if legacy else [r for r in raw["type_references"] if r["assembly"]==GAME and r["metadata_token"]==VEC])
        index = dict(classes=classes,type_references=refs)
        direction = aot.audit_raycast_directions(index,core,VEC)
        fields = {}
        for owner,name,offset,size in (("0x02000a1f","directionManager",0,8),("0x02000a2d","down",0,4),
                                       ("0x02000a2e","pos",4,16)):
            row = next(r for r in classes if r["metadata_token"]==owner and r["assembly"]==GAME)
            meta = next(f for f in row["field_metadata"] if f["name"]==name)
            fields[meta["metadata_token"]] = dict(owner=owners[owner],owner_token=owner,symbol=owners[owner]+"::"+name,
                                                 offset=offset,object_size=size,signature_hex=meta["signature_hex"])
        target = dict(kind="metadata_token",table="Field",rid=0xff00,symbol="LevelPlayerMotor::fixtureObservedY",
                      declaring_type_token="0x02000a1f")
        fields["0x0400ff00"] = dict(owner="LevelPlayerMotor",owner_token="0x02000a1f",symbol=target["symbol"],
                                    offset=4,object_size=8,signature_hex="060c")
        sites = [i for i,op in enumerate(original["instructions"]) if op.get("opcode")=="ldflda"
                 and isinstance(op.get("operand"),dict) and op["operand"].get("symbol")=="Hit::pos"]
        self.assertEqual(len(sites),3)
        self.assertTrue(all(original["instructions"][i+1]["operand"]["symbol"]=="UnityEngine.Vector2::y" for i in sites))
        # An explicit fragment reproduces the final original downward pose
        # field chain, and observes its result in a synthetic output field.
        capture = [dict(opcode="ldarg.0",operand=None)]
        capture += original["instructions"][sites[-1]-3:sites[-1]+2]
        capture += [dict(opcode="stfld",operand=target),dict(opcode="ret",operand=None)]
        fixture = dict(original,local_signature_hex="",instructions=[dict(i,offset=n) for n,i in enumerate(capture)])
        for patch,message in (
                (dict(declaring_type_token="0x020009ee"),"immediately read exact Hit.pos.y"),
                (dict(rid=0x4547), "immediately read exact Hit.pos.y")):
            bad = copy.deepcopy(fixture)
            bad["instructions"][4]["operand"].update(patch)
            with self.assertRaisesRegex(aot.Unsupported,message):
                aot.emit_c({ROOT:bad},[ROOT],fields=fields,ref_types=owners,external_types={VEC:"UnityEngine.Vector2"},
                           value_types={VEC:8},vector2_math=VEC,raycast_geometry=direction)
        layout = dict(assembly=GAME,fields=fields,ref_types=owners,external_types={VEC:"UnityEngine.Vector2"},
                      value_types={VEC:8},unity_vector2_math=True,raycast_geometry=True)
        core_tokens = (0x060016ce,0x060016fc,0x060016ea,*[v[1] for v in aot.RAYCAST_DIRECTIONS.values()])
        rows = [fixture]+[core[t] for t in core_tokens]
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work/"types.json").write_text(json.dumps(index))
            (work/"layout.json").write_text(json.dumps(layout))
            (work/"methods.jsonl").write_text("".join(json.dumps(r)+"\n" for r in rows))
            subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/"builder_cli.py"),"cuphead","arm11-aot",
                            str(work/"methods.jsonl"),"--layout",str(work/"layout.json"),"--type-index",str(work/"types.json"),
                            "--method",hex(ROOT),"--cc",cc,"--output",str(work/"hit.o")],check=True)
            (work/"main.c").write_text("""
#include <stdint.h>
#include "cuphead_object_arena.h"
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
static _Alignas(8) unsigned char arena[256];
extern void cup_aot_06003dae(unsigned char *);
int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *motor=cup_rt_new(0x02000a1fu,8), *direction=cup_rt_new(0x02000a2du,4);
    unsigned char *hit=cup_rt_new(0x02000a2eu,REJECT?8:16);
    CHECK(motor && direction && hit && cup_rt_store_ref(motor,direction,0x02000a2du)
          && cup_rt_store_ref(direction,hit,0x02000a2eu));
    if (!REJECT) {
        uint32_t *words=(uint32_t *)hit;
        words[1]=0x7fc12345u; words[2]=0x80000000u;
    }
    cup_aot_06003dae(motor);
    if (REJECT) return 99;
    uint32_t *words=(uint32_t *)hit;
    CHECK(((uint32_t *)motor)[1]==0x80000000u && words[1]==0x7fc12345u);
    words[1]=0; words[2]=0xffc12345u;
    cup_aot_06003dae(motor);
    CHECK(((uint32_t *)motor)[1]==0xffc12345u && words[2]==0xffc12345u);
    return 0;
}
""")
            (work/"test.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            cmd = [*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                   "-fno-sanitize=all","-nostdlib","-O2",f"-I{NATIVE}",f"-Wl,-e,main,-T,{work/'test.ld'}",
                   str(work/"hit.o"),str(work/"main.c"),str(NATIVE/"cuphead_object_arena.c")]
            from unicorn import UcError, UC_ERR_INSN_INVALID
            for reject in (0,1):
                exe = work/f"test{reject}.elf"
                subprocess.run([*cmd,f"-DREJECT={reject}","-o",str(exe)],check=True)
                if reject:
                    with self.assertRaises(UcError) as trapped:
                        arm.FixedTimeTests.run_elf(self,exe)
                    self.assertEqual(trapped.exception.errno,UC_ERR_INSN_INVALID)
                else:
                    arm.FixedTimeTests.run_elf(self,exe)
