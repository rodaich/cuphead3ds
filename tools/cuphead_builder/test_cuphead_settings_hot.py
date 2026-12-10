"""Verify the original SettingsData warm short circuit, never its cold path."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

try:
    from .cuphead_arm11_aot import Unsupported, audit_settings_hot_path, emit_c, read_methods
except ImportError:
    from cuphead_arm11_aot import Unsupported, audit_settings_hot_path, emit_c, read_methods

ASM, OWNER, FIELD = "Assembly-CSharp.dll", "0x02000002", "0x04000002"


def synthetic():
    index = {"classes": [dict(assembly=ASM, metadata_token=OWNER, full_name="SettingsData",
                              field_metadata=[dict(name="_data", static=True,
                                                   signature_hex="061208", metadata_token=FIELD)])]}
    offset = 10
    cache = dict(kind="metadata_token", table="Field", rid=2, symbol="SettingsData::_data",
                 declaring_type_token=OWNER)
    rows = [dict(offset=offset+j, opcode=op, operand=operand) for j, (op, operand) in enumerate([
        ("ldsfld", cache), ("brtrue", 14), ("cold-placeholder", None), ("cold-placeholder", None),
        ("ldsfld", dict(cache)), ("ret", None)])]
    method = dict(assembly=ASM, type="SettingsData", name="get_Data", declaring_type_token=OWNER,
                  is_static=True, signature_hex="00001208", body_status="decoded", instructions=rows,
                  exception_handlers=[dict(handler_type="0", try_start=2, try_end=3, handler_start=3, handler_end=4)])
    return index, method


class SettingsHotTests(unittest.TestCase):
    def test_opt_in_and_exact_cache_branch(self):
        index, method = synthetic()
        bind = audit_settings_hot_path(index, ASM)
        opts = dict(ref_types={OWNER: "SettingsData"})
        with self.assertRaisesRegex(Unsupported, "exception handlers"):
            emit_c({0x06000001: method}, [0x06000001], **opts)
        source = emit_c({0x06000001: method}, [0x06000001], **opts, settings_hot=bind)
        self.assertIn("cup_rt_try_read_initialized_settings(&cached, &generation)", source)
        self.assertIn("generation != cup_rt_generation()", source)
        self.assertNotIn("cold-placeholder", source)
        method["instructions"][1]["operand"] = 12
        with self.assertRaisesRegex(Unsupported, "non-null cache branch"):
            emit_c({0x06000001: method}, [0x06000001], **opts, settings_hot=bind)

    def test_rejects_wrong_field_and_handler_overlapping_warm_path(self):
        index, method = synthetic()
        bind = audit_settings_hot_path(index, ASM)
        opts = dict(ref_types={OWNER: "SettingsData"}, settings_hot=bind)
        method["instructions"][-2]["operand"]["rid"] = 3
        with self.assertRaisesRegex(Unsupported, "cache branch"):
            emit_c({0x06000001: method}, [0x06000001], **opts)
        _, method = synthetic()
        method["exception_handlers"][0]["handler_end"] = 5
        with self.assertRaisesRegex(Unsupported, "handlers overlap"):
            emit_c({0x06000001: method}, [0x06000001], **opts)
        index["classes"][0]["field_metadata"][0]["static"] = False
        with self.assertRaisesRegex(Unsupported, "audited static cache"):
            audit_settings_hot_path(index, ASM)

    def test_original_warm_cache_and_fail_closed_unicorn(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        audit = Path(audit)
        src, idx = audit / "methods.jsonl", audit / "types.json"
        owner,_ = audit_settings_hot_path(json.loads(idx.read_text()), ASM)
        methods = read_methods(src, ASM)
        token = next(t for t, row in methods.items() if row["declaring_type_token"] == owner and row["name"] == "get_Data")
        cli = Path(__file__).resolve().parents[1] / "builder_cli.py"
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work / "layout.json").write_text(json.dumps(dict(assembly=ASM, fields={},
                ref_types={owner: "SettingsData"}, settings_hot_path=True)))
            subprocess.run([sys.executable, str(cli), "cuphead", "arm11-aot", str(src), "--type-index",
                            str(idx), "--layout", str(work / "layout.json"), "--output", str(work / "game.o"),
                            "--cc", cc, "--method", hex(token)], check=True)
            (work / "main.c").write_text(f"""
#include "cuphead_object_arena.h"
extern unsigned char *cup_aot_{token:08x}(void);
static unsigned char *verified;
static uint32_t epoch;
static int ready;
int cup_rt_try_read_initialized_settings(unsigned char **out, uint32_t *generation) {{
    if (!ready) return 0;
    *out = verified;
    *generation = epoch;
    return 1;
}}
int main(unsigned scenario) {{
    _Alignas(8) unsigned char storage[96];
    if (!cup_rt_bind_arena(storage, sizeof storage)) return 1;
    verified = cup_rt_new({owner}u, 8);
    if (!verified) return 2;
    epoch = cup_rt_generation();
    ready = scenario != 1;
    if (scenario == 2) verified = 0;
    if (scenario == 3) verified = cup_rt_new(0x02000001u, 8);
    if (scenario == 4) {{
        if (!cup_rt_bind_arena(storage, sizeof storage)
            || cup_rt_new({owner}u, 8) != verified) return 3;
    }}
    if (scenario == 0) {{
        verified[0] = 0x7f; verified[5] = 0x93;
        if (cup_aot_{token:08x}() != verified || verified[0] != 0x7f || verified[5] != 0x93) return 4;
        return 0;
    }}
    (void)cup_aot_{token:08x}();
    return 5; /* rejection must trap, not return */
}}
""")
            native = Path(__file__).resolve().with_name("native")
            (work / "test.ld").write_text("SECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*shlex.split(cc), "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                            "-ffreestanding", "-fno-sanitize=all", "-O2", "-nostdlib",
                            f"-Wl,-e,main,-T,{work / 'test.ld'}", "-I", str(native),
                            str(work / "game.o"), str(work / "main.c"), str(native / "cuphead_object_arena.c"),
                            "-o", str(work / "test.elf")], check=True)
            for case in range(5):
                with self.subTest(case=case):
                    u, start, stop = self.prepare(work / "test.elf", case)
                    from unicorn import UcError
                    from unicorn.arm_const import UC_ARM_REG_PC, UC_ARM_REG_R0
                    if case:
                        with self.assertRaises(UcError) as raised:
                            u.emu_start(start, stop, count=20000)
                        from unicorn import UC_ERR_INSN_INVALID, UC_ERR_EXCEPTION
                        self.assertIn(raised.exception.errno, (UC_ERR_INSN_INVALID, UC_ERR_EXCEPTION))
                    else:
                        u.emu_start(start, stop, count=20000)
                        self.assertEqual(u.reg_read(UC_ARM_REG_PC), stop)
                        self.assertEqual(u.reg_read(UC_ARM_REG_R0), 0)

    def prepare(self, path, case):
        from elftools.elf.elffile import ELFFile
        from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
        from unicorn.arm_const import UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_SP, UC_CPU_ARM_11MPCORE
        u = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        u.ctl_set_cpu_model(UC_CPU_ARM_11MPCORE)
        with path.open("rb") as elf:
            e = ELFFile(elf)
            segments = list(e.iter_segments(type="PT_LOAD"))
            lo = min(p["p_vaddr"] for p in segments) & ~4095
            hi = (max(p["p_vaddr"]+p["p_memsz"] for p in segments) + 4095) & ~4095
            u.mem_map(lo, hi-lo)
            for p in segments:
                if p["p_filesz"]:
                    u.mem_write(p["p_vaddr"], p.data())
            start = e.header["e_entry"]
        stop = 0x20fff0
        u.mem_map(0x200000, 0x10000)
        u.reg_write(UC_ARM_REG_LR, stop)
        u.reg_write(UC_ARM_REG_SP, 0x20ffe0)
        u.reg_write(UC_ARM_REG_R0, case)
        return u, start, stop


if __name__ == "__main__":
    unittest.main()
