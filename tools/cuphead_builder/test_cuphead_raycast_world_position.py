"""Run original collider centering against the exact published world snapshot."""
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
EXT = {"0x01000003":"UnityEngine.Transform","0x0100000b":"UnityEngine.Vector2",
       "0x01000008":"UnityEngine.Vector3","0x0100003a":"UnityEngine.Quaternion"}
ROOT = 0x06003d4c


class RaycastWorldPositionTests(unittest.TestCase):
    def test_rejects_missing_original_world_pose_proof(self):
        with self.assertRaisesRegex(aot.Unsupported,"exact CoreModule Transform"):
            aot.audit_raycast_world_position({"classes":[]},{})

    def test_original_world_read_and_unavailable_pose_on_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        log = folder/"CUPHEAD-MANAGED-METHODS.jsonl"
        canonical = log.is_file()
        if not canonical:
            log = folder/"methods.jsonl"
        game, core = aot.read_methods(log,GAME), aot.read_methods(log,CORE)
        type_path = folder/("CUPHEAD-MANAGED-TYPE-INDEX.json" if canonical else "types.json")
        idx = json.loads(type_path.read_text())
        by_name = {c["full_name"]:c for c in idx["classes"] if c["assembly"]==GAME
                   and c["full_name"] not in ("ColliderProperties","ColliderPropertiesGroup")}
        by_tok = {c["metadata_token"]:c for c in idx["classes"] if c["assembly"]==GAME}
        refs = {"0x01000003":"UnityEngine.Transform"}
        prefixes = {}
        current = by_name["LevelPlayerColliderManager"]
        while current["full_name"] != "AbstractMonoBehaviour":
            parent = by_name[current["base_type"]]
            prefixes[current["metadata_token"]] = parent["metadata_token"]
            refs[current["metadata_token"]] = current["full_name"]
            current = parent
        refs[current["metadata_token"]] = current["full_name"]
        for t in ("0x02000a1b","0x02000a1c","0x02000a1d","0x02000a1f"):
            refs[t]=by_tok[t]["full_name"]
        classes = [by_tok[t] for t in refs if t.startswith("0x02")]
        core_classes = [c for c in idx["classes"] if c["assembly"]==CORE and c["full_name"] in EXT.values()]
        legacy = not canonical and "type_references" not in idx
        if legacy:
            for v in core_classes:
                if v["full_name"]!="UnityEngine.Transform":
                    v.setdefault("layout_kind","sequential")
        classes += core_classes
        references = ([dict(assembly=GAME,metadata_token=t,full_name=n,scope_assembly="UnityEngine.CoreModule")
                       for t,n in EXT.items()] if legacy else
                      [r for r in idx["type_references"] if r["assembly"]==GAME and r["metadata_token"] in EXT])
        index = dict(classes=classes,type_references=references)
        self.assertEqual(aot.audit_raycast_world_position(index,core),(0x0600113a,0x0600113c))
        bad = dict(core)
        bad[0x0600113a]=copy.deepcopy(core[0x0600113a])
        bad[0x0600113a]["instructions"][3]["operand"]["rid"] = 0x1140
        with self.assertRaisesRegex(aot.Unsupported,"unknown CoreModule world-position"):
            aot.audit_raycast_world_position(index,bad)
        fields = {}
        definitions = ((by_name["AbstractLevelPlayerComponent"],"<player>k__BackingField",0,16),
                       (by_name["AbstractMonoBehaviour"],"_transform",4,16),
                       (by_name["AbstractMonoBehaviour"],"_transformCached",8,16),
                       (by_name["LevelPlayerColliderManager"],"colliders",12,16),
                       (by_tok["0x02000a1c"],"default",0,4),
                       (by_tok["0x02000a1b"],"center",0,16),
                       (by_name["LevelPlayerController"],"_motor",0,4),
                       (by_name["LevelPlayerMotor"],"<GravityReversed>k__BackingField",0,4))
        for row,name,offset,size in definitions:
            f = next(m for m in row["field_metadata"] if m["name"]==name)
            fields[f["metadata_token"]] = dict(owner=row["full_name"],owner_token=row["metadata_token"],
                symbol=row["full_name"]+"::"+name,signature_hex=f["signature_hex"],offset=offset,object_size=size)
        game_tokens = [ROOT,0x06003d58,0x06003d8c,0x06003d86,0x06000956,0x06000955]
        game_tokens += [next(t for t,r in game.items() if r["type"]=="AbstractLevelPlayerComponent" and r["name"]=="get_player")]
        core_tokens = [0x0600113a,0x0600113c,0x060016ce,0x060016fc,0x060016ea,*[r[1] for r in aot.RAYCAST_DIRECTIONS.values()]]
        original = game[ROOT]
        motor_get = game[0x06003d58]
        binding = next(i["operand"] for i in motor_get["instructions"]
                       if isinstance(i.get("operand"),dict) and i["operand"].get("table")=="MethodSpec")
        full_closure = (aot.unity_component_type(binding,refs,EXT)=="0x02000a1f")
        if os.getenv("CUPHEAD_REQUIRE_FULL_DEFAULT_CENTER") == "1":
            self.assertTrue(full_closure, "fresh original DefaultCenter closure requires authorized exact get_motor MethodSpec")
        if full_closure:
            game_rows = [game[t] for t in game_tokens]
        else:
            # Legacy audit does not prove the closed get_motor MethodSpec.
            # Exercise only the four untouched original pose read/conversion
            # operations plus a fixture return. Do not fill in missing scope,
            # rewrite the gameplay method, or claim DefaultCenter execution.
            start = next(i for i,item in enumerate(original["instructions"])
                         if aot.nullable_world_position_member(item.get("operand"))=="get_position")
            rows = original["instructions"][start-2:start+2]
            self.assertEqual([i["opcode"] for i in rows],["ldarg.0","call","callvirt","call"])
            fixture = dict(original, instructions=[dict(i,offset=n) for n,i in enumerate(rows)]
                           +[dict(opcode="ret",operand=None,offset=len(rows))])
            game_rows = [fixture,game[0x06000956],game[0x06000955]]
        records = game_rows+[core[t] for t in core_tokens]
        layout = dict(assembly=GAME,fields=fields,ref_types=refs,external_types=EXT,
                      value_types={"0x0100000b":8,"0x01000008":12,"0x0100003a":16},base_prefixes=prefixes,
                      unity_registry=True,arena_ref_writes=True,unity_vector2_math=True,unity_camera_values=True,
                      raycast_geometry=True,raycast_world_position=True)
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work/"methods.jsonl").write_text("".join(json.dumps(r)+"\n" for r in records))
            (work/"types.json").write_text(json.dumps(index))
            (work/"layout.json").write_text(json.dumps(layout))
            subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/"builder_cli.py"),"cuphead","arm11-aot",
                            str(work/"methods.jsonl"),"--type-index",str(work/"types.json"),"--layout",str(work/"layout.json"),
                            "--method",hex(ROOT),"--cc",cc,"--output",str(work/"center.o")],check=True)
            (work/"main.c").write_text("""
#include <stdint.h>
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
#define T 0x02fffffeu
typedef struct {uint32_t x,y;} Vec;
extern Vec cup_aot_06003d4c(unsigned char *);
static _Alignas(8) unsigned char arena[1024];
int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *manager=cup_rt_new(0x02000a19u,16), *group=cup_rt_new(0x02000a1cu,4);
    unsigned char *props=cup_rt_new(0x02000a1bu,16);
    unsigned char *player=cup_rt_new(0x02000a1du,4), *motor=cup_rt_new(0x02000a1fu,4);
    unsigned char *owner=cup_rt_new(0x02fffff9u,4), *transform=cup_rt_new(T,4);
    CHECK(manager && group && props && player && motor && owner && transform);
    CHECK(cup_rt_store_ref(manager,player,0x02000a1du) && cup_rt_store_ref(player,motor,0x02000a1fu)
          && cup_rt_store_ref(manager+12,group,0x02000a1cu) && cup_rt_store_ref(group,props,0x02000a1bu));
    CHECK(cup_u_register(owner,owner) && cup_u_register(manager,owner) && cup_u_register(transform,owner)
          && cup_u_register(player,owner) && cup_u_register(motor,owner));
    uint32_t *center=(uint32_t *)props;
    center[0]=0x40400000u; center[1]=0x40000000u; /* Fixture authored offset (3,2). */
    const uint32_t world[3]={0xc0800000u,0x41a00000u,0x80000000u}; /* (-4,20,opaque Z). */
    if (REJECT!=1) CHECK(cup_u_publish_transform_world_position(transform,T,world));
    if (REJECT==2) CHECK(cup_u_finalize_destroy(transform));
    Vec a=cup_aot_06003d4c(manager);
    if (REJECT) return 99;
#if FULL_CLOSURE
    CHECK(a.x==0xbf800000u && a.y==0x41b00000u && manager[8]==1); /* (-1,22) + original Transform cache. */
    motor[0]=1;
    Vec b=cup_aot_06003d4c(manager);
    CHECK(b.x==0xbf800000u && b.y==0x41900000u); /* (-1,18) after actual gravity reversal. */
#else
    CHECK(a.x==world[0] && a.y==world[1] && manager[8]==1);  /* Exact pose read/conversion fragment only. */
#endif
    return 0;
}
""")
            (work/"test.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            cmd = [*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp","-ffreestanding",
                   "-fno-sanitize=all","-nostdlib","-O2",f"-I{NATIVE}",f"-Wl,-e,main,-T,{work/'test.ld'}",
                   str(work/"center.o"),str(work/"main.c"),
                   *[str(NATIVE/n) for n in ("cuphead_object_arena.c","cuphead_unity_objects.c")]]
            from unicorn import UcError, UC_ERR_INSN_INVALID
            for reject in (0,1,2):
                exe = work/f"test{reject}.elf"
                subprocess.run([*cmd,f"-DREJECT={reject}",f"-DFULL_CLOSURE={int(full_closure)}","-o",str(exe)],check=True)
                if reject:
                    with self.assertRaises(UcError) as trapped:
                        arm.FixedTimeTests.run_elf(self,exe)
                    self.assertEqual(trapped.exception.errno,UC_ERR_INSN_INVALID)
                else:
                    arm.FixedTimeTests.run_elf(self,exe)
