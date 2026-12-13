"""Exercise a private verified player plan on ARM11, without Unity Instantiate."""
from pathlib import Path
import shlex
import subprocess
import tempfile


class PlayerTemplateNativeError(ValueError):
    """Do not include source IDs or private values in errors."""


def need(ok, reason):
    if not ok:
        raise PlayerTemplateNativeError(reason)


def fixture_tables(plan):
    need(plan.get("status") == "verified_original_player_template_structure"
         and plan.get("covers_runtime_instantiation") is False, "unverified_player_template")
    rows = plan.get("owners")
    need(isinstance(rows, list) and 0 < len(rows) <= 128, "native_player_template_owner_limit")
    parents, activity, kinds, layers, poses, components = [], [], [], [], [], []
    lookup, owners, ids = {}, set(), set()
    for i, row in enumerate(rows):
        owner, t, p = row["owner"], row["transform"], row["parent_transform"]
        need(owner[2] == "GameObject" and t[2] in ("Transform", "RectTransform")
             and owner not in owners and t not in lookup, "native_player_template_identity")
        need((i == 0 and p is None) or (i > 0 and p is not None and p in lookup),
             "native_player_template_parent_order")
        parents.append(0xffffffff if p is None else lookup[p])
        lookup[t] = i
        owners.add(owner)
        active = row["active_self"]
        need(type(active) is int and active in (0, 1), "native_player_template_activity")
        activity.append(active)
        layer = row.get("layer")
        need(type(layer) is int and 0 <= layer < 32, "native_player_template_layer")
        layers.append(layer)
        kinds.append(1 if t[2]=="Transform" else 2)
        values = row["local_pose_words"]
        fields = tuple(values[k] for k in ("m_LocalPosition","m_LocalRotation","m_LocalScale"))
        need(tuple(len(x) for x in fields) == (3,4,3)
             and all(type(x) is int and 0 <= x <= 0xffffffff and
                     x & 0x7f800000 != 0x7f800000 for xs in fields for x in xs)
             and any(x & 0x7fffffff for x in fields[1]), "native_player_template_pose")
        poses.append(fields)
        transform_count = 0
        for j, component in enumerate(row["components"]):
            cid = component["identity"]
            need(component["ordinal"] == j and cid not in ids and cid[2] != "GameObject",
                 "native_player_template_component_order")
            is_transform = cid[2] in ("Transform", "RectTransform")
            need(not is_transform or cid == t, "native_player_template_component_transform")
            transform_count += is_transform
            # Unique fixture-only tags per component permit ordered-pair queries.
            tag = 0x02fffffe if is_transform else 0x020e1000 + len(components)
            components.append((i, tag))
            ids.add(cid)
        need(transform_count == 1, "native_player_template_component_transform")
    need(len(rows) + len(components) <= 256, "native_player_template_registry_limit")
    return parents, activity, kinds, layers, poses, components


_C = r"""
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
static _Alignas(8) unsigned char arena[8192];
static const uint32_t parents[] = { @parents@ }, selves[] = { @selves@ }, kinds[] = { @kinds@ }, layers[] = { @layers@ };
static const CupTransformPoseWords poses[] = { @poses@ };
typedef struct {uint32_t owner, tag;} Component;
static const Component src[] = { @components@ };
#define N (sizeof parents/sizeof parents[0])
#define M (sizeof src/sizeof src[0])
static CupPrefabOwnerBoot owners[N];
static CupPrefabComponentBoot components[M];
static uint32_t a,b,effective[N];
static int pair(uint32_t type) { return type == a || type == b; }
static int words(const uint32_t *a0, const uint32_t *b0, unsigned n) {
    for (unsigned i=0; i<n; ++i)
        if (a0[i]!=b0[i]) return 0;
    return 1;
}
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    for (unsigned i=0; i<N; ++i) {
        owners[i].owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
        owners[i].transform=cup_rt_new(CUP_NATIVE_TRANSFORM,4);
        owners[i].parent_owner_index=parents[i];
        owners[i].active_self=selves[i];
        owners[i].transform_kind=kinds[i];
        owners[i].layer=layers[i];
        owners[i].authored_local_pose=&poses[i];
        effective[i]=selves[i] && (parents[i]==UINT32_MAX || effective[parents[i]]);
    }
    for (unsigned i=0; i<M; ++i) {
        components[i].owner_index=src[i].owner;
        components[i].component=src[i].tag==CUP_NATIVE_TRANSFORM
            ? owners[src[i].owner].transform : cup_rt_new(src[i].tag,4);
    }
    if (!cup_u_register_prefab_structure(owners,N,components,M)) return 2;
    for (unsigned i=0; i<N; ++i) {
        const unsigned char *t=owners[i].transform;
        unsigned char *parent=0;
        uint32_t self=2,active=2,layer=32;
        if (!cup_u_read_transform_parent(t,CUP_NATIVE_TRANSFORM,&parent)
                || parent!=(parents[i]==UINT32_MAX ? 0 : owners[parents[i]].transform)) return 3;
        if (cup_u_get_transform(owners[i].owner,CUP_NATIVE_TRANSFORM)!=t
                || cup_u_transform_is_plain(t)!=(kinds[i]==CUP_U_TRANSFORM_PLAIN)) return 4;
        if (!cup_u_read_gameobject_active_self(owners[i].owner,&self) || self!=selves[i]
                || !cup_u_read_transform_owner_active_in_hierarchy(t,CUP_NATIVE_TRANSFORM,&active)
                || active!=effective[i] || !cup_u_read_gameobject_layer(owners[i].owner,&layer)
                || layer!=layers[i]) return 5;
        CupTransformPoseWords actual;
        if (!cup_u_read_verified_local_pose(t,&actual)
                || !words(actual.position,poses[i].position,3)
                || !words(actual.rotation,poses[i].rotation,4)
                || !words(actual.scale,poses[i].scale,3)
                || cup_u_read_complete_world_pose(t,&actual)) return 6;
    }
    for (unsigned i=0; i<M; ++i) {
        unsigned char *owner=0;
        if (!cup_u_read_component_gameobject(components[i].component,&owner)
                || owner!=owners[src[i].owner].owner
                || !cup_u_is_registered_component(components[i].component,src[i].tag)) return 7;
        a=src[i].tag;
        b=(i+1<M && src[i].owner==src[i+1].owner) ? src[i+1].tag : a;
        if (cup_u_get_component(owner,pair)!=components[i].component) return 8;
    }
    return 0;
}
"""


def source_for(plan):
    parents, selves, kinds, layers, poses, components = fixture_tables(plan)

    def ints(words):
        return ", ".join(f"0x{x:08x}u" for x in words)

    replacements = {
        "parents": ints(parents), "selves": ints(selves), "kinds": ints(kinds), "layers": ints(layers),
        "poses": ", ".join("{" + ",".join("{"+ints(x)+"}" for x in fields) + "}" for fields in poses),
        "components": ", ".join("{"+ints(x)+"}" for x in components),
    }
    out = _C
    for key,value in replacements.items():
        out = out.replace("@"+key+"@",value)
    return out, {"verified_native_owner_rows": len(parents),
                 "verified_native_component_rows": len(components),
                 "verified_native_activity_pose_rows": len(poses),
                 "verified_native_layer_rows": len(layers),
                 "covers_runtime_instantiation": False,
                 "covers_reference_materialization": False}


def check_player_template_native(plan, compiler, native=None):
    source, counts = source_for(plan)
    run_private_arm11(source,compiler,native=native)
    return counts


def run_private_arm11(source, compiler, *, native=None, extra_sources=(), architecture="-march=armv6k", compile_env=None):
    """Compile and execute a local fixture without surfacing authored bytes."""
    from elftools.elf.elffile import ELFFile
    from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM
    from unicorn.arm_const import (UC_CPU_ARM_11MPCORE, UC_ARM_REG_FPEXC, UC_ARM_REG_LR, UC_ARM_REG_PC,
                                  UC_ARM_REG_R0, UC_ARM_REG_SP)

    native = Path(native) if native is not None else Path(__file__).with_name("native")
    with tempfile.TemporaryDirectory(prefix="cuphead-private-player-") as temp:
        work = Path(temp)
        code, ld, elf = (work/n for n in ("fixture.c", "entry.ld", "fixture.elf"))
        code.write_text(source, encoding="ascii")
        ld.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n",
                      encoding="ascii")
        try:
            compiler_args=shlex.split(compiler) if isinstance(compiler,str) else list(compiler)
            run = subprocess.run([*compiler_args, architecture, "-marm",
                "-mfloat-abi=hard", "-mfpu=vfp", "-ffreestanding", "-nostdlib",
                "-fno-builtin", "-O2", "-Wall", "-Wextra", "-Werror",
                f"-Wl,-e,main,-T,{ld}", "-I", str(native), str(code),
                str(native/"cuphead_unity_objects.c"), str(native/"cuphead_object_arena.c"),
                *(str(native/name) for name in extra_sources), "-o", str(elf)], cwd=work, capture_output=True, timeout=90, env=compile_env)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise PlayerTemplateNativeError("private_player_arm11_compile_unavailable") from None
        need(run.returncode == 0, "private_player_arm11_compile_failed")
        uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        uc.ctl_set_cpu_model(UC_CPU_ARM_11MPCORE)
        # The hard-float compiler can use VFP even to copy integer-only aggregates.
        uc.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
        try:
            with elf.open("rb") as stream:
                image = ELFFile(stream)
                need(image.header.e_machine == "EM_ARM" and image.little_endian,
                     "private_player_arm11_invalid_elf")
                segments = tuple(image.iter_segments(type="PT_LOAD"))
                lo = min(s["p_vaddr"] for s in segments) & ~4095
                hi = (max(s["p_vaddr"] + s["p_memsz"] for s in segments)+4095) & ~4095
                need(0 <= lo < hi <= 0x400000, "private_player_arm11_invalid_elf")
                uc.mem_map(lo, hi-lo)
                for s in segments:
                    if s["p_filesz"]:
                        uc.mem_write(s["p_vaddr"], s.data())
                entry = image.header.e_entry
            stop = 0x400000
            uc.mem_map(stop, 0x8000)
            uc.reg_write(UC_ARM_REG_LR, stop)
            uc.reg_write(UC_ARM_REG_SP, stop+0x8000)
            uc.emu_start(entry, stop, count=5000000)
            result = uc.reg_read(UC_ARM_REG_R0)
            completed=uc.reg_read(UC_ARM_REG_PC)==stop
            if not completed or result!=0:
                exc=PlayerTemplateNativeError("private_player_arm11_execution_failed")
                # Other consumers still see a fixed error string. Specific
                # fixtures may map their own small sentinel exits privately.
                exc.fixture_exit=result if completed and 0<result<=255 else None
                raise exc
        except UcError:
            raise PlayerTemplateNativeError("private_player_arm11_execution_failed") from None
