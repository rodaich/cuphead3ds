"""Original HandleWalking CIL with registered fixture components and replay input."""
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
    from .cuphead_arm11_aot import (REWIRED_PLAYER_TAG, Unsupported, audit_settings_hot_path,
                                  check_prefixes, class_token_at, compile_object, core_euler_source,
                                  core_quaternion_source, emit_c, read_methods)
except ImportError:
    import test_cuphead_fixed_time as fixed_test
    from cuphead_arm11_aot import (REWIRED_PLAYER_TAG, Unsupported, audit_settings_hot_path,
                                 check_prefixes, class_token_at, compile_object, core_euler_source,
                                 core_quaternion_source, emit_c, read_methods)

ASM, CORE = "Assembly-CSharp.dll", "UnityEngine.CoreModule.dll"
V2, V3, Q = "UnityEngine.Vector2", "UnityEngine.Vector3", "UnityEngine.Quaternion"


def plan(index, methods):
    rows = [r for r in index["classes"] if r["assembly"] == ASM]
    by_tok = {r["metadata_token"]:r for r in rows}

    def cls(name):
        found = [r for r in rows if r["full_name"] == name]
        if len(found) != 1:
            raise AssertionError(f"ambiguous class {name}")
        return found[0]

    def field(owner, name):
        return next(f for f in owner["field_metadata"] if f["name"] == name)

    def bind(owner, name, offset, size):
        f = field(owner, name)
        field_layout[f["metadata_token"]] = dict(owner=owner["full_name"], owner_token=owner["metadata_token"],
            symbol=f"{owner['full_name']}::{name}", offset=offset, object_size=size, signature_hex=f["signature_hex"])
        return f

    def value_token(sig):
        blob = bytes.fromhex(sig)
        target, end = class_token_at(blob, 2, allow_external=True)
        assert end == len(blob)
        return target

    def follow(owner, name):
        return by_tok[value_token(field(owner, name)["signature_hex"])]

    motor, base, controller_base, settings = (cls(n) for n in
        ("LevelPlayerMotor", "AbstractLevelPlayerComponent", "AbstractPlayerController", "SettingsData"))
    controller = follow(base, "<player>k__BackingField")
    player, stats = (follow(controller_base, n) for n in ("_input", "_stats"))
    properties, velocity = (follow(motor, n) for n in ("properties", "velocityManager"))
    trilean2 = follow(motor, "<LookDirection>k__BackingField")
    trilean = follow(trilean2, "y")
    field_layout = {}
    bind(base, "<player>k__BackingField", 0, 4)
    bind(motor, "<LookDirection>k__BackingField", 4, 24)
    bind(motor, "<Locked>k__BackingField", 12, 24)
    bind(motor, "<Grounded>k__BackingField", 13, 24)
    bind(motor, "properties", 16, 24)
    bind(motor, "velocityManager", 20, 24)
    bind(controller_base, "_input", 0, 8)
    bind(controller_base, "_stats", 4, 8)
    bind(stats, "<ReverseTime>k__BackingField", 0, 4)
    bind(trilean2, "y", 4, 8)
    bind(trilean, "value", 0, 4)
    bind(properties, "moveSpeed", 0, 4)
    bind(velocity, "move", 0, 4)
    actions = bind(player, "<actions>k__BackingField", 0, 12)
    bind(player, "canRotateInput", 4, 12)
    transform = bind(player, "cameraTransform", 8, 12)
    bind(settings, "rotateControlsWithCamera", 0, 4)
    ext = {value_token(actions["signature_hex"]): "Rewired.Player",
           value_token(transform["signature_hex"]): "UnityEngine.Transform"}
    types = {r["metadata_token"]:r["full_name"] for r in
             (motor, base, controller_base, settings, controller, player, stats, properties, velocity)}
    types.update(ext)
    prefixes = {motor["metadata_token"]:base["metadata_token"],
                controller["metadata_token"]:controller_base["metadata_token"]}
    check_prefixes(prefixes, index, ASM, types)
    axis = next(m for m in methods.values() if m["type"] == player["full_name"] and m["name"] == "GetAxisInt")
    axis_sig = bytes.fromhex(axis["signature_hex"])
    assert axis_sig[:4] == b"\x20\x03\x08\x11"
    enum, _ = class_token_at(axis_sig, 4)
    assert next(f for f in by_tok[enum]["field_metadata"] if f["name"] == "value__")["signature_hex"] == "0608"
    val = {trilean["metadata_token"]:4, trilean2["metadata_token"]:8}
    blob = bytes.fromhex(axis["local_signature_hex"])
    assert blob[:2] == b"\x07\x06"
    pos, names = 2, {}
    for name, size in ((V2,8),(Q,16),(V3,12)):
        assert blob[pos] == 0x11
        token, pos = class_token_at(blob,pos+1,True)
        val[token], ext[token], names[name] = size, name, token
    kwargs = dict(fields=field_layout, enum32={enum:"08"}, ref_types=types, external_types=ext,
                  value_types=val, vector2_math=names[V2], camera_values={V3:names[V3], Q:names[Q]},
                  base_prefixes=prefixes, unity_registry=True, arena_ref_writes=True,
                  settings_hot=audit_settings_hot_path(index, ASM))
    root = next(t for t,m in methods.items() if m["type"] == motor["full_name"] and m["name"] == "HandleWalking")
    legacy = {}
    for name, f in (("get_input",field(controller_base,"_input")),("get_stats",field(controller_base,"_stats"))):
        t,row = next((t,m) for t,m in methods.items() if m["declaring_type_token"] == controller_base["metadata_token"]
                     and m["name"] == name)
        positions = [i for i,ins in enumerate(row["instructions"]) if isinstance(ins.get("operand"),dict)
                     and ins["operand"].get("table") == "MethodSpec"]
        assert len(positions)==1
        i=positions[0]; original=row["instructions"][i]["operand"]
        assert original.get("symbol") == "GetComponent"
        # Supplemental grant for legacy fixture only. This is not inferred
        # or accepted by production AOT, which must verify real MethodSpec
        # source metadata from a fresh input assembly.
        metadata = dict(declaring_symbol="UnityEngine.Component::GetComponent", scope_assembly="UnityEngine.CoreModule",
                        signature_hex="3001001e00", instantiation_hex="0a01"+f["signature_hex"][2:])
        if all(original.get(k)==v for k,v in metadata.items()):
            continue
        assert all(k not in original or original[k]==v for k,v in metadata.items())
        replacement=copy.deepcopy(row)
        replacement["instructions"][i]["operand"].update(metadata)
        legacy[t]=replacement
    tags = {k:r["metadata_token"] for k,r in dict(motor=motor,controller=controller,player=player,stats=stats,
                                                 settings=settings,properties=properties,velocity=velocity).items()}
    return root,kwargs,legacy,tags


class OriginalWalking(unittest.TestCase):
    def test_original_walking_and_lazy_registered_components(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder, compiler = Path(audit), shlex.split(cc)
        index = json.loads((folder/"types.json").read_text())
        src = folder / "CUPHEAD-MANAGED-METHODS.jsonl"
        if not src.is_file():
            src = folder / "methods.jsonl"
        methods = read_methods(src, ASM)
        cm = read_methods(src, CORE)
        root,kwargs,legacy,tags = plan(index,methods)
        if legacy:
            # Confirm origin audit is not silently treated as richly scoped.
            with self.assertRaisesRegex(Unsupported,"GetComponent.*MethodSpec"):
                emit_c(methods,[root],**kwargs)
        game = emit_c(methods | legacy,[root],**kwargs)
        core_rows = [r for r in index["classes"] if r["assembly"] == CORE and r["full_name"] in (V3,Q)]
        # Legacy audit omits the layout flag. Explicit fixture dimensions do
        # not establish native layout of a particular game installation.
        core_types={"classes":[r if "layout_kind" in r else dict(r,layout_kind="sequential") for r in core_rows]}
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            compile_object(game,work/"game.o",compiler)
            compile_object(core_quaternion_source(cm,core_types),work/"rotate.o",compiler)
            compile_object(core_euler_source(cm,core_types),work/"euler.o",compiler)
            (work/"test.ld").write_text("SECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            (work/"main.c").write_text(f"""
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_rewired_axes.h"
extern void cup_aot_{root:08x}(unsigned char *);
static CupReplayAxes *axes_active;
static uint32_t tick;
static unsigned char *controller,*player,*stats,*velocity;
static void put(unsigned char *p,uint32_t x) {{
  for (unsigned i=0;i<4;++i) p[i]=(unsigned char)(x>>(i*8));
}}
static uint32_t get(unsigned char *p) {{
  uint32_t u=0;for(unsigned i=0;i<4;++i)u|=(uint32_t)p[i]<<(i*8);return u;
}}
static uint32_t bits(float f) {{union{{float f;uint32_t u;}} v={{.f=f}};return v.u;}}
int cup_rt_rewired_get_axis(const unsigned char *r,uint32_t a,uint32_t *o) {{
  return cup_replay_axes_get(axes_active,r,tick,a,o);
}}
/* Camera disabled for this walking fixture. The full GetAxisInt body is
 * still linked unchanged. Any accidental settings or Euler read traps. */
int cup_rt_try_read_initialized_settings(unsigned char **p,uint32_t *g) {{
  (void)p;(void)g;return 0;
}}
int cup_u_quaternion_to_euler_rad(const uint32_t *q,uint32_t *v) {{
  (void)q;(void)v;return 0;
}}
static const struct {{float h,reverse; unsigned locked,grounded,down; float expected;}} cases[]={{
  {{ .75f,0,0,0,0,3.f}},
  {{-.75f,0,0,0,0,-3.f}},
  {{0,0,0,0,0,0}},
  {{.25f,0,0,0,0,0}},
  {{.375f,0,0,0,0,3.f}},
  {{.75f,1.f,0,0,0,-3.f}},
  {{-.75f,1.f,0,0,0,3.f}},
  {{.75f,-1.f,0,0,0,3.f}},
  {{.75f,0,1,0,0,0}},
  {{.75f,0,0,1,1,0}},
  {{.75f,0,0,0,1,3.f}},
  {{.75f,0,0,1,0,3.f}},
}};
static int step(void *ctx,CupReplayAxes *active,uint32_t frame,uint32_t seconds,const CupFixedInput *in) {{
  (void)in;
  if(seconds!=0x3c800000u)return 0;
  unsigned i=frame-31;unsigned char *motor=ctx;
  motor[12]=cases[i].locked;motor[13]=cases[i].grounded;
  put(motor+8,cases[i].down?0xffffffffu:0u);
  put(stats,bits(cases[i].reverse));put(velocity,0x42ffffffu);
  axes_active=active;tick=frame;
  cup_aot_{root:08x}(motor);
  axes_active=0;
  if(get(velocity)!=bits(cases[i].expected))return 0;
  /* First movement must discover components via original GetComponent
   * code, not prepopulated field values. Later ticks reuse cache. */
  return get(controller)==(uint32_t)player && get(controller+4)==(uint32_t)stats;
}}
#define CHECK(p) do{{if(!(p))return __LINE__;}}while(0)
int main(void) {{
  _Alignas(8) unsigned char storage[512];
  CupReplayAxes axes={{0}};CupFixedReplay replay;
  CHECK(cup_rt_bind_arena(storage,sizeof storage));
  unsigned char *scene=cup_rt_new(0x02000001u,4);
  unsigned char *motor=cup_rt_new({tags["motor"]}u,24);
  controller=cup_rt_new({tags["controller"]}u,8);
  player=cup_rt_new({tags["player"]}u,12);
  stats=cup_rt_new({tags["stats"]}u,4);
  velocity=cup_rt_new({tags["velocity"]}u,4);
  unsigned char *p=cup_rt_new({tags["properties"]}u,4);
  unsigned char *r=cup_rt_new(0x{REWIRED_PLAYER_TAG:08x}u,4);
  CHECK(scene&&motor&&controller&&player&&stats&&velocity&&p&&r);
  CHECK(cup_u_register(scene,scene)&&cup_u_register(motor,scene)&&cup_u_register(controller,scene));
  CHECK(cup_u_register(player,scene)&&cup_u_register(stats,scene));
  CHECK(cup_rt_store_ref(motor,controller,{tags["controller"]}u));
  CHECK(cup_rt_store_ref(motor+16,p,{tags["properties"]}u));
  CHECK(cup_rt_store_ref(motor+20,velocity,{tags["velocity"]}u));
  CHECK(cup_rt_store_ref(player,r,0x{REWIRED_PLAYER_TAG:08x}u));
  CHECK(get(controller)==0 && get(controller+4)==0);
  put(p,bits(3.f)); /* fixture moveSpeed */
  CHECK(cup_replay_axes_bind(&axes,r,0x{REWIRED_PLAYER_TAG:08x}u));
  CHECK(cup_fixed_replay_init(&replay,31,sizeof cases/sizeof cases[0],0x3c800000u));
  for(unsigned i=0;i<sizeof cases/sizeof cases[0];++i) {{
    CupFixedInput input={{.horizontal_bits=bits(cases[i].h)}};
    if(!cup_replay_axes_step(&axes,&replay,31+i,&input,step,motor))return 100+i;
  }}
  CHECK(cup_fixed_replay_finish(&replay));
  return 0;
}}
""")
            native=Path(__file__).resolve().with_name("native")
            subprocess.run([*compiler,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-fno-sanitize=all","-O2","-nostdlib",
                            f"-Wl,-e,main,-T,{work/'test.ld'}","-I",str(native),
                            *(str(work/x) for x in ("game.o","rotate.o","euler.o","main.c")),
                            *(str(native/x) for x in ("cuphead_object_arena.c","cuphead_unity_objects.c",
                                                     "cuphead_rewired_axes.c","cuphead_fixed_replay.c")),
                            "-o",str(work/"test.elf")],check=True)
            fixed_test.FixedTimeTests.run_elf(self,work/"test.elf")


if __name__=="__main__":
    unittest.main()
