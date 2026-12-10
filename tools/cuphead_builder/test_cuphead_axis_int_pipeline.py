"""Run original GetAxisInt with real managed helpers and explicit fixture inputs."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as fixed_test
    from .cuphead_arm11_aot import (REWIRED_PLAYER_TAG, audit_settings_hot_path, class_token_at, compile_object,
                                  core_euler_source, core_quaternion_source, emit_c, read_methods)
except ImportError:
    import test_cuphead_fixed_time as fixed_test
    from cuphead_arm11_aot import (REWIRED_PLAYER_TAG, audit_settings_hot_path, class_token_at, compile_object,
                                 core_euler_source, core_quaternion_source, emit_c, read_methods)

ASM, CORE = "Assembly-CSharp.dll", "UnityEngine.CoreModule.dll"
N2, N3, NQ = "UnityEngine.Vector2", "UnityEngine.Vector3", "UnityEngine.Quaternion"


class OriginalAxisIntPipeline(unittest.TestCase):
    def test_original_axis_int_on_arm11_with_labelled_replay(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        index = json.loads((folder / "types.json").read_text())
        methods = read_methods(folder / "methods.jsonl", ASM)
        core = read_methods(folder / "methods.jsonl", CORE)
        cls = {r["full_name"]:r for r in index["classes"] if r["assembly"] == ASM}
        player, settings = cls["PlayerInput"], cls["SettingsData"]
        owner, settings_owner = player["metadata_token"], settings["metadata_token"]
        root = next(t for t, m in methods.items() if m["declaring_type_token"] == owner and m["name"] == "GetAxisInt")
        blob = bytes.fromhex(methods[root]["signature_hex"])
        self.assertEqual(blob[:4], b"\x20\x03\x08\x11")
        enum, after = class_token_at(blob, 4)
        self.assertEqual(blob[after:], b"\x02\x02")
        enum_record = next(r for r in index["classes"] if r["assembly"] == ASM and r["metadata_token"] == enum)
        self.assertEqual(next(f for f in enum_record["field_metadata"] if f["name"] == "value__")["signature_hex"], "0608")
        layout = {}
        tref = {}
        for row, name, offset, size, external in [
            (player, "<actions>k__BackingField", 0, 12, "Rewired.Player"),
            (player, "canRotateInput", 4, 12, None),
            (player, "cameraTransform", 8, 12, "UnityEngine.Transform"),
            (settings, "rotateControlsWithCamera", 0, 4, None),
        ]:
            f = next(f for f in row["field_metadata"] if f["name"] == name)
            sig = f["signature_hex"]
            layout[f["metadata_token"]] = dict(owner=row["full_name"], owner_token=row["metadata_token"],
                                              symbol=f"{row['full_name']}::{name}", signature_hex=sig,
                                              offset=offset, object_size=size)
            if external:
                t, end = class_token_at(bytes.fromhex(sig), 2, True)
                self.assertEqual(end, len(bytes.fromhex(sig)))
                tref[t] = external

        # Original local signature: Vector2, Quaternion, Vector3, then three singles.
        locals_blob = bytes.fromhex(methods[root]["local_signature_hex"])
        self.assertEqual(locals_blob[:2], b"\x07\x06")
        pos, values, camera, vec2 = 2, {}, {}, None
        for name, size in [(N2, 8), (NQ, 16), (N3, 12)]:
            self.assertEqual(locals_blob[pos], 0x11)
            t, pos = class_token_at(locals_blob, pos+1, True)
            if name == N2:
                vec2 = t
            else:
                camera[name] = t
            tref[t], values[t] = name, size
        self.assertEqual(locals_blob[pos:], b"\x0c\x0c\x0c")

        # This legacy fixture does not assert production Mono object widths
        # or invent game settings or native Euler engine behavior.
        game_source = emit_c(methods, [root], fields=layout, enum32={enum:"08"},
            ref_types={owner:"PlayerInput",settings_owner:"SettingsData", **{t:n for t,n in tref.items() if t not in values}},
            external_types=tref, value_types=values, vector2_math=vec2, camera_values=camera, unity_registry=True,
            settings_hot=audit_settings_hot_path(index, ASM))
        core_rows = [c for c in index["classes"] if c["assembly"] == CORE and c["full_name"] in (N3, NQ)]
        core_fixture = {"classes": [r if "layout_kind" in r else dict(r, layout_kind="sequential") for r in core_rows]}

        with tempfile.TemporaryDirectory() as temp:
            work, compiler = Path(temp), shlex.split(cc)
            compile_object(game_source, work/"game.o", compiler)
            compile_object(core_quaternion_source(core, core_fixture), work/"rotation.o", compiler)
            compile_object(core_euler_source(core, core_fixture), work/"euler.o", compiler)
            (work/"main.c").write_text(f"""
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_rewired_axes.h"
extern uint32_t cup_aot_{root:08x}(unsigned char *, uint32_t, uint32_t, uint32_t);
static unsigned char *settings;
static uint32_t epoch, tick;
static CupReplayAxes *active;
static unsigned euler_calls, settings_calls;
int cup_rt_try_read_initialized_settings(unsigned char **out, uint32_t *gen) {{
    ++settings_calls;
    if (!settings) return 0;
    *out=settings; *gen=epoch; return 1;
}}
int cup_rt_rewired_get_axis(const unsigned char *receiver, uint32_t axis, uint32_t *out) {{
    return cup_replay_axes_get(active, receiver, tick, axis, out);
}}
/* Explicit radians fixture keyed to exact published Quaternion bits.
 * This is not an implementation or recorded trace of Unity's native call. */
int cup_u_quaternion_to_euler_rad(const uint32_t *q, uint32_t *out) {{
    ++euler_calls;
    if (q[0] || q[1]) return 0;
    out[0]=out[1]=0;
    if (q[2]==0x3f800000u && !q[3]) out[2]=0x40490fdbu; /* pi */
    else if (q[2]==0x3f3504f3u && q[3]==0x3f3504f3u) out[2]=0x3fc90fdbu; /* pi/2 */
    else return 0;
    return 1;
}}
static uint32_t bits(float f) {{ union {{float f;uint32_t u;}} v={{.f=f}};return v.u; }}
static const struct {{
    float x,y; unsigned axis,strict,negative,rotate,preference,quarter,euler,settings;
    int expect;
}} cases[] = {{
    {{-.75f,0,0,0,0,0,0,0,0,0,-1}},
    {{ .75f,0,0,0,0,0,0,0,0,0, 1}},
    {{    0,0,0,0,0,0,0,0,0,0, 0}},
    {{ .25f,0,0,0,0,0,0,0,0,0, 0}}, /* below .375 */
    {{.375f,0,0,0,0,0,0,0,0,0, 1}}, /* exact magnitude boundary */
    {{  .5f,.875f,0,0,0,0,0,0,0,0,1}},
    {{  .5f,.875f,0,1,0,0,0,0,0,0,0}}, /* stricter positive threshold */
    {{ -.5f,.875f,0,0,0,0,0,0,0,0,-1}},
    {{ -.5f,.875f,0,0,1,0,0,0,0,0,0}}, /* stricter negative threshold */
    {{  .75f,0,0,0,0,1,1,0,0,1,-1}}, /* camera preference true: rotate 180 */
    {{  .75f,0,0,0,0,1,0,0,1,1,-1}}, /* preference false + 180 special case */
    {{  .75f,0,0,0,0,1,0,1,1,1, 1}}, /* preference false + 90: do not rotate */
    {{  .75f,0,1,0,0,1,1,1,0,1, 1}}, /* preference true + 90: vertical */
}};
static int game(void *owner, CupReplayAxes *axes, uint32_t frame, uint32_t fixed,
                const CupFixedInput *input) {{
    (void)input;
    if (fixed!=0x3c800000u) return 0;
    unsigned i=frame-17, e=euler_calls, s=settings_calls;
    active=axes; tick=frame;
    uint32_t out=cup_aot_{root:08x}(owner,cases[i].axis,cases[i].strict,cases[i].negative);
    active=0;
    return out==(uint32_t)cases[i].expect && euler_calls-e==cases[i].euler && settings_calls-s==cases[i].settings;
}}
#define CHECK(p) do {{ if (!(p)) return __LINE__; }} while(0)
int main(void) {{
    const uint32_t transform_tag=0x02fffffeu, rewired_tag=0x{REWIRED_PLAYER_TAG:08x}u;
    _Alignas(8) unsigned char storage[256];
    CupReplayAxes axes={{0}}; CupFixedReplay replay;
    CHECK(cup_rt_bind_arena(storage,sizeof storage));
    unsigned char *receiver=cup_rt_new(rewired_tag,4),*owner=cup_rt_new({owner}u,12);
    unsigned char *scene=cup_rt_new(0x02000001u,4),*transform=cup_rt_new(transform_tag,4);
    settings=cup_rt_new({settings_owner}u,4); epoch=cup_rt_generation();
    CHECK(receiver && owner && scene && transform && settings);
    CHECK(cup_u_register(scene,scene) && cup_u_register(transform,scene));
    CHECK(cup_rt_store_ref(owner,receiver,rewired_tag) && cup_rt_store_ref(owner+8,transform,transform_tag));
    CHECK(cup_replay_axes_bind(&axes,receiver,rewired_tag));
    CHECK(cup_fixed_replay_init(&replay,17,sizeof cases/sizeof cases[0],0x3c800000u));
    for (unsigned i=0;i<sizeof cases/sizeof cases[0];++i) {{
        uint32_t rotation[4]={{0,0,0x3f800000u,0}};
        if (cases[i].quarter) rotation[2]=rotation[3]=0x3f3504f3u;
        CHECK(cup_u_publish_transform_rotation(transform,transform_tag,rotation));
        owner[4]=cases[i].rotate; settings[0]=cases[i].preference;
        CupFixedInput input={{.horizontal_bits=bits(cases[i].x),.vertical_bits=bits(cases[i].y)}};
        if (!cup_replay_axes_step(&axes,&replay,17+i,&input,game,owner)) return 100+i;
    }}
    CHECK(cup_fixed_replay_finish(&replay));
    return 0;
}}
""")
            native=Path(__file__).resolve().with_name("native")
            (work/"test.ld").write_text("SECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*compiler,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-fno-sanitize=all","-O2","-nostdlib",
                            f"-Wl,-e,main,-T,{work/'test.ld'}","-I",str(native),
                            *(str(work/p) for p in ("game.o","rotation.o","euler.o","main.c")),
                            *(str(native/p) for p in ("cuphead_object_arena.c","cuphead_unity_objects.c",
                                                      "cuphead_rewired_axes.c","cuphead_fixed_replay.c")),
                            "-o",str(work/"test.elf")],check=True)
            fixed_test.FixedTimeTests.run_elf(self,work/"test.elf")


if __name__=="__main__":
    unittest.main()
