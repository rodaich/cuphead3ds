"""Original jump-button buffering and vertical enable/disable fixtures on ARM11."""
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
    from .cuphead_arm11_aot import (REWIRED_PLAYER_TAG, Unsupported, check_prefixes, class_token_at,
                                  compile_object, emit_c, enums_from_type_index, read_methods, rewired_button_query)
except ImportError:
    import test_cuphead_fixed_time as fixed_test
    from cuphead_arm11_aot import (REWIRED_PLAYER_TAG, Unsupported, check_prefixes, class_token_at,
                                 compile_object, emit_c, enums_from_type_index, read_methods, rewired_button_query)

ASM, CORE = "Assembly-CSharp.dll", "UnityEngine.CoreModule.dll"


def plan(index, methods, core):
    classes = {r["metadata_token"]:r for r in index["classes"] if r["assembly"] == ASM}

    def cls(name):
        rows = [r for r in classes.values() if r["full_name"] == name]
        assert len(rows) == 1
        return rows[0]

    def field(owner, name):
        return next(f for f in owner["field_metadata"] if f["name"] == name)

    def typ(field, external=False):
        sig = bytes.fromhex(field["signature_hex"])
        tok, end = class_token_at(sig, 2, allow_external=external)
        assert end == len(sig)
        return tok

    layout, refs, values = {}, {}, {}
    def bind(owner, name, offset, size, is_value=False):
        field_meta = field(owner, name)
        token = owner["metadata_token"]
        layout[field_meta["metadata_token"]] = dict(owner=owner["full_name"], owner_token=token,
            signature_hex=field_meta["signature_hex"], symbol=f"{owner['full_name']}::{name}",
            offset=offset, object_size=size)
        (values if is_value else refs)[token] = size if is_value else owner["full_name"]
        return field_meta

    motor, base, parent = (cls(n) for n in ("LevelPlayerMotor", "AbstractLevelPlayerComponent", "AbstractPlayerController"))
    player_controller = classes[typ(bind(base,"<player>k__BackingField",0,4))]
    registered_input = classes[typ(bind(parent,"_input",0,4))]
    dash = classes[typ(bind(motor,"dashManager",12,32))]
    velocity = classes[typ(bind(motor,"velocityManager",16,32))]
    trilean2 = classes[typ(bind(motor,"<MoveDirection>k__BackingField",20,32))]
    trilean = classes[typ(bind(trilean2,"x",0,8,True))]
    bind(trilean2,"y",4,8,True)
    bind(trilean,"value",0,4,True)
    bind(motor,"bufferedInput",4,32)
    bind(motor,"timeSinceInputBuffered",8,32)
    bind(motor,"allowFalling",28,32)
    bind(dash,"state",0,4)
    bind(velocity,"_y",0,4)
    ext = {typ(bind(registered_input,"<actions>k__BackingField",0,4),True):"Rewired.Player"}
    refs.update(ext)
    refs[player_controller["metadata_token"]] = player_controller["full_name"]
    prefixes = {motor["metadata_token"]:base["metadata_token"],
                player_controller["metadata_token"]:parent["metadata_token"]}
    check_prefixes(prefixes,index,ASM,refs)
    kwargs=dict(fields=layout,enum32=enums_from_type_index(index,ASM),ref_types=refs,external_types=ext,
                value_types=values,base_prefixes=prefixes,unity_registry=True,arena_ref_writes=True)

    names = ("BufferInputs","DisableGravity","EnableGravity")
    roots = {n:next(t for t,r in methods.items() if r["declaring_type_token"]==motor["metadata_token"] and r["name"]==n)
             for n in names}
    game=methods.copy()
    getter_token = next(t for t,r in methods.items() if r["declaring_type_token"] == parent["metadata_token"] and r["name"] == "get_input")
    getter = copy.deepcopy(game[getter_token])
    lookup = next(i["operand"] for i in getter["instructions"] if isinstance(i.get("operand"),dict)
                  and i["operand"].get("table")=="MethodSpec")
    extra = dict(declaring_symbol="UnityEngine.Component::GetComponent",scope_assembly="UnityEngine.CoreModule",
                 signature_hex="3001001e00",instantiation_hex="0a01"+field(parent,"_input")["signature_hex"][2:])
    legacy = not all(lookup.get(k)==v for k,v in extra.items())
    if legacy:
        # Old audit omits this MethodSpec link. Only fill explicitly in this
        # test fixture; do not weaken compiler provenance requirements.
        assert all(k not in lookup or lookup[k]==v for k,v in extra.items())
        lookup.update(extra)
        game[getter_token]=getter

    # As in the fresh-DLL motion smoke, relocate the exact original pure
    # CoreModule Clamp body, not an approximation. Here input is the
    # private audit (no original files or settings are modified).
    setter = next(t for t,r in methods.items() if r["declaring_type_token"]==velocity["metadata_token"] and r["name"]=="set_y")
    selected=copy.deepcopy(game[setter])
    call=next(i for i in selected["instructions"] if i["opcode"]=="call")
    op=call["operand"]
    assert (op["symbol"],op["signature_hex"],op["scope_assembly"],op["scope_public_key_token"])==(
        "UnityEngine.Mathf::Clamp","00030c0c0c0c","UnityEngine.CoreModule","")
    clamp=next(r for r in core.values() if r["type"]=="UnityEngine.Mathf" and r["name"]=="Clamp"
               and r["signature_hex"]=="00030c0c0c0c")
    dest=0x06e20001
    assert dest not in game and clamp["exception_handlers"]==[]
    call["operand"]=dict(kind="metadata_token",table="MethodDef",rid=dest & 0xffffff,symbol=op["symbol"])
    game.update({setter:selected,dest:clamp})
    tags={n:r["metadata_token"] for n,r in dict(motor=motor,controller=player_controller,input=registered_input,
                                                dash=dash,velocity=velocity).items()}
    return roots,kwargs,game,tags


class JumpAdjacentTests(unittest.TestCase):
    def test_exact_button_scope_signature_and_semantic_modes(self):
        base=dict(kind="metadata_token",table="MemberRef",signature_hex="20010208",scope_assembly="Rewired_Core",
                  scope_public_key_token="")
        for mode,name in enumerate(("GetButton","GetButtonDown","GetButtonUp")):
            op=dict(base,symbol=f"Rewired.Player::{name}")
            self.assertEqual(rewired_button_query(op),mode)
            self.assertIsNone(rewired_button_query(dict(op,scope_assembly="Other")))
            self.assertIsNone(rewired_button_query(dict(op,signature_hex="20010c08")))

    def test_original_button_buffer_and_gravity_on_arm11(self):
        audit,cc=os.getenv("CUPHEAD_PRIVATE_AUDIT"),os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        p,compiler=Path(audit),shlex.split(cc)
        methods=read_methods(p/"methods.jsonl",ASM)
        core=read_methods(p/"methods.jsonl",CORE)
        roots,kwargs,bound,tags=plan(json.loads((p/"types.json").read_text()),methods,core)
        source=emit_c(bound,list(roots.values()),**kwargs)
        names={name:f"cup_aot_{t:08x}" for name,t in roots.items()}
        with tempfile.TemporaryDirectory() as temp:
            work=Path(temp)
            compile_object(source,work/"game.o",compiler)
            (work/"test.ld").write_text("SECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            (work/"main.c").write_text(f"""
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#include "cuphead_rewired_axes.h"
extern void {names["BufferInputs"]}(unsigned char *);
extern void {names["DisableGravity"]}(unsigned char *);
extern void {names["EnableGravity"]}(unsigned char *);
static CupReplayAxes *context;
static const CupFixedInput *sample;
static uint32_t tick;
static unsigned char *dash;
int cup_rt_rewired_get_button(const unsigned char *p,uint32_t action,uint32_t query,uint32_t *out){{
    uint32_t ignored;
    if(!sample||!out||action>=32||query>=3||!cup_replay_axes_get(context,p,tick,0,&ignored))return 0;
    uint32_t mask=query==0?sample->held:query==1?sample->down:sample->up;
    *out=(mask>>action)&1u;return 1;
}}
static void put(unsigned char *p,uint32_t x){{for(unsigned i=0;i<4;++i)p[i]=(unsigned char)(x>>(i*8));}}
static uint32_t get(const unsigned char *p){{uint32_t x=0;for(unsigned i=0;i<4;++i)x|=(uint32_t)p[i]<<(i*8);return x;}}
static const struct {{uint32_t held,down,up,dash,expected,timer;}} cases[]={{
    {{0,(1u<<2)|(1u<<7)|(1u<<4),0,0,0,0}}, /* jump wins */
    {{0,1u<<7,0,0,1,0}},                   /* dash available */
    {{0,(1u<<7)|(1u<<4),0,2,2,0}},          /* dashing blocks dash, permits super */
    {{1u<<2,0,0,0,2,0x3e000000u}},          /* held not interpreted as pressed */
    {{0,0,1u<<2,0,2,0x3e000000u}},          /* release isn't a new jump */
    {{0,1u<<4,0,0,2,0}},                   /* super independently buffered */
}};
static int step(void *owner,CupReplayAxes *active,uint32_t frame,uint32_t fixed,const CupFixedInput *in){{
    if(fixed!=0x3c800000u)return 0;
    unsigned i=frame-14;unsigned char *motor=owner;
    put(dash,cases[i].dash);put(motor+8,0x3e000000u);
    context=active;sample=in;tick=frame;
    {names["BufferInputs"]}(motor);
    sample=0;context=0;
    return get(motor+4)==cases[i].expected&&get(motor+8)==cases[i].timer;
}}
#define CHECK(p) do{{if(!(p))return __LINE__;}}while(0)
int main(void){{
    _Alignas(8) unsigned char storage[512];
    CupReplayAxes axes={{0}};CupFixedReplay replay;
    CHECK(cup_rt_bind_arena(storage,sizeof storage));
    unsigned char *scene=cup_rt_new(0x02000001u,4);
    unsigned char *motor=cup_rt_new({tags["motor"]}u,32),*pc=cup_rt_new({tags["controller"]}u,4);
    unsigned char *input=cup_rt_new({tags["input"]}u,4),*velocity=cup_rt_new({tags["velocity"]}u,4);
    unsigned char *r=cup_rt_new(0x{REWIRED_PLAYER_TAG:08x}u,4);
    dash=cup_rt_new({tags["dash"]}u,4);
    CHECK(scene&&motor&&pc&&input&&velocity&&r&&dash);
    CHECK(cup_u_register(scene,scene)&&cup_u_register(pc,scene)&&cup_u_register(input,scene));
    CHECK(cup_rt_store_ref(motor,pc,{tags["controller"]}u)&&cup_rt_store_ref(motor+12,dash,{tags["dash"]}u));
    CHECK(cup_rt_store_ref(motor+16,velocity,{tags["velocity"]}u)&&cup_rt_store_ref(input,r,0x{REWIRED_PLAYER_TAG:08x}u));
    CHECK(cup_replay_axes_bind(&axes,r,0x{REWIRED_PLAYER_TAG:08x}u));
    CHECK(cup_fixed_replay_init(&replay,14,sizeof cases/sizeof cases[0],0x3c800000u));
    for(unsigned i=0;i<sizeof cases/sizeof cases[0];++i){{
        CupFixedInput frame={{.held=cases[i].held,.down=cases[i].down,.up=cases[i].up}};
        if(!cup_replay_axes_step(&axes,&replay,14+i,&frame,step,motor))return 100+i;
    }}
    CHECK(cup_fixed_replay_finish(&replay)&&get(pc)==(uint32_t)input);
    motor[28]=1;put(motor+20,0xffffffffu);put(motor+24,1);put(velocity,0x3f800000u);
    {names["DisableGravity"]}(motor);
    CHECK(!motor[28]&&get(motor+20)==0xffffffffu&&!get(motor+24)&&!get(velocity));
    put(motor+24,0xffffffffu);put(velocity,0xbf800000u);
    {names["EnableGravity"]}(motor);
    CHECK(motor[28]==1&&get(motor+20)==0xffffffffu&&get(motor+24)==0xffffffffu&&!get(velocity));
    return 0;
}}
""")
            native=Path(__file__).resolve().with_name("native")
            subprocess.run([*compiler,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-fno-sanitize=all","-O2","-nostdlib",
                            f"-Wl,-e,main,-T,{work/'test.ld'}","-I",str(native),
                            str(work/"game.o"),str(work/"main.c"),
                            *(str(native/x) for x in ("cuphead_object_arena.c","cuphead_unity_objects.c",
                                                      "cuphead_rewired_axes.c","cuphead_fixed_replay.c")),
                            "-o",str(work/"test.elf")],check=True)
            fixed_test.FixedTimeTests.run_elf(self,work/"test.elf")


if __name__=="__main__":
    unittest.main()
