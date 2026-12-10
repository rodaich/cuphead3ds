"""Validate a verified serialized Transform plan through the actual ARM11 registry."""
from pathlib import Path
import shlex
import subprocess
import tempfile

try:
    from .cuphead_parent_boot import ParentBootError, require
except ImportError:
    from cuphead_parent_boot import ParentBootError, require


def check_parent_boot(rows, compiler, active_self=None):
    from elftools.elf.elffile import ELFFile
    from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
    from unicorn.arm_const import UC_CPU_ARM_11MPCORE, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_R0, UC_ARM_REG_SP

    require(isinstance(rows, list) and 0 < len(rows) <= 128, "native_parent_fixture_capacity")
    verified = []
    seen_transform, seen_owner = set(), set()
    for index, row in enumerate(rows):
        parent = row["parent_index"]
        owner, transform = row["owner_path_id"], row["transform_path_id"]
        require(type(owner) is int and type(transform) is int and owner and transform and
                owner not in seen_owner and transform not in seen_transform, "native_parent_fixture_duplicate_identity")
        require(parent is None or (type(parent) is int and 0 <= parent < index), "native_parent_fixture_invalid_order")
        seen_transform.add(transform)
        seen_owner.add(owner)
        verified.append("UINT32_MAX" if parent is None else f"{parent}u")
    states = []
    if active_self is not None:
        require(type(active_self) is list and len(active_self) == len(rows) and
                all(type(flag) is int and flag in (0, 1) for flag in active_self),
                "native_parent_fixture_invalid_active_flags")
        for row, flag in zip(rows, active_self):
            parent = row["parent_index"]
            states.append(flag if parent is None else flag & states[parent])
    native = Path(__file__).with_name("native")
    harness = r"""
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#define TRANSFORM 0x02fffffeu
static _Alignas(8) unsigned char storage[4096];
static const uint32_t parents[] = { PARENT_VALUES };
static CupTransformBoot plan[sizeof(parents)/sizeof(parents[0])];
#if ACTIVE_FLAGS_ENABLED
static const uint32_t self_flags[] = { SELF_VALUES };
static const uint32_t effective_flags[] = { EFFECTIVE_VALUES };
#endif
int main(void) {
    uint32_t n = sizeof(parents)/sizeof(parents[0]);
    if (!cup_rt_bind_arena(storage, sizeof storage)) return 1;
    for (uint32_t i = 0; i < n; ++i) {
        unsigned char *owner = cup_rt_new(0x02000001u,4);
        unsigned char *t = cup_rt_new(TRANSFORM,4);
        if (!owner || !t || !cup_u_register(owner,owner) || !cup_u_register(t,owner)) return 2;
#if ACTIVE_FLAGS_ENABLED
        if (!cup_u_publish_gameobject_active_self(owner,self_flags[i])) return 5;
        uint32_t active;
        if (!cup_u_read_gameobject_active_self(owner,&active) || active != self_flags[i]) return 6;
#endif
        // plan_parents admitted only exact serialized Unity Transform objects.
        if (!cup_u_publish_transform_kind(t,CUP_U_TRANSFORM_PLAIN) ||
            !cup_u_transform_is_plain(t)) return 8;
        plan[i].transform = t;
        plan[i].parent_index = parents[i];
    }
    if (!cup_u_publish_transform_hierarchy(plan,n,TRANSFORM)) return 3;
    for (uint32_t i = 0; i < n; ++i) {
        const unsigned char *expected = parents[i] == UINT32_MAX ? 0 : plan[parents[i]].transform;
        if (cup_u_get_transform_parent(plan[i].transform,TRANSFORM) != expected) return 4;
#if ACTIVE_FLAGS_ENABLED
        uint32_t effective;
        if (!cup_u_read_transform_owner_active_in_hierarchy(plan[i].transform,TRANSFORM,&effective) ||
            effective != effective_flags[i]) return 7;
#endif
    }
    return 0;
}
""".replace("PARENT_VALUES", ", ".join(verified))
    harness = (harness.replace("ACTIVE_FLAGS_ENABLED", str(int(active_self is not None)))
               .replace("SELF_VALUES", ", ".join(map(str, active_self or ())))
               .replace("EFFECTIVE_VALUES", ", ".join(map(str, states))))
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        (work/"main.c").write_text(harness, encoding="ascii")
        script = work/"entry.ld"
        script.write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
        elf = work/"proof.elf"
        subprocess.run([*shlex.split(compiler), "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                        "-ffreestanding", "-nostdlib", "-O2", "-Wall", "-Wextra", "-Werror",
                        f"-Wl,-e,main,-T,{script}", "-I", str(native), str(work/"main.c"),
                        str(native/"cuphead_unity_objects.c"), str(native/"cuphead_object_arena.c"),
                        "-o", str(elf)], check=True)
        uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        uc.ctl_set_cpu_model(UC_CPU_ARM_11MPCORE)
        with elf.open("rb") as stream:
            image = ELFFile(stream)
            require(image.header.e_machine == "EM_ARM" and image.little_endian, "native_parent_fixture_invalid_elf")
            segments = list(image.iter_segments(type="PT_LOAD"))
            lo = min(s["p_vaddr"] for s in segments) & ~4095
            hi = (max(s["p_vaddr"] + s["p_memsz"] for s in segments) + 4095) & ~4095
            uc.mem_map(lo, hi - lo)
            for segment in segments:
                if segment["p_filesz"]:
                    uc.mem_write(segment["p_vaddr"], segment.data())
            entry = image.header.e_entry
        stop = 0x400000
        uc.mem_map(stop, 0x8000)
        uc.reg_write(UC_ARM_REG_LR, stop)
        uc.reg_write(UC_ARM_REG_SP, stop + 0x8000)
        uc.emu_start(entry, stop, count=5000000)
        result = uc.reg_read(UC_ARM_REG_R0)
        if uc.reg_read(UC_ARM_REG_PC) != stop or result != 0:
            raise ParentBootError("arm11_parent_registry_test_failed")
    result = {"verified_native_parent_rows": len(rows), "verified_native_plain_transforms": len(rows),
              "covers_runtime_instantiation": False}
    if active_self is not None:
        result["verified_native_activity_rows"] = len(states)
        result["covers_setactive_lifecycle"] = False
    return result
