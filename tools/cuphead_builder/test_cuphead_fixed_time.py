"""Verify the fixed-time binding and optionally execute real audited bodies."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

try:
    from .cuphead_arm11_aot import Unsupported, audit_fixed_time, unity_fixed_delta_time
except ImportError:
    from cuphead_arm11_aot import Unsupported, audit_fixed_time, unity_fixed_delta_time

ASM = "Assembly-CSharp.dll"


def runtime_slice(index, methods):
    """Small synthetic receiver graph layout using real field signatures."""
    classes = {row["metadata_token"]: row for row in index["classes"] if row["assembly"] == ASM}
    by_name = {n: [r for r in methods if r["type"] == t and r["name"] == n]
               for t, n in (("CupheadTime", "get_FixedDelta"), ("LevelPlayerMotor", "ChaliceDashCooldownCheck"))}
    if any(len(rows) != 1 for rows in by_name.values()):
        raise AssertionError("original time/cooldown roots missing or ambiguous")

    def target(signature_hex):
        try:
            from .cuphead_arm11_aot import class_token_at
        except ImportError:
            from cuphead_arm11_aot import class_token_at
        blob = bytes.fromhex(signature_hex)
        if blob[:2] != b"\x06\x12":
            raise AssertionError("expected an original reference-backed field")
        tok, end = class_token_at(blob, 2)
        if end != len(blob):
            raise AssertionError("reference signature is not closed")
        return tok

    def field(owner, name):
        return next(f for f in classes[owner]["field_metadata"] if f["name"] == name)

    motor = by_name["ChaliceDashCooldownCheck"][0]["declaring_type_token"]
    dash = target(field(motor, "dashManager")["signature_hex"])
    props = target(field(motor, "properties")["signature_hex"])
    mappings = [(motor, "dashManager", 0, 8), (motor, "properties", 4, 8),
                (dash, "chaliceParryCoolDown", 0, 8), (dash, "chaliceParryCoolDownTimer", 4, 8),
                (props, "dashParryCooldownTime", 0, 4)]
    fields = {}
    for owner, name, offset, size in mappings:
        f = field(owner, name)
        cls = classes[owner]["full_name"]
        fields[f["metadata_token"]] = dict(owner=cls, owner_token=owner, symbol=cls + "::" + name,
                                          signature_hex=f["signature_hex"], offset=offset, object_size=size)
    return [rows[0]["metadata_token"] for rows in by_name.values()], {
        "assembly": ASM, "fields": fields, "unity_fixed_time": True,
        "ref_types": {tok: classes[tok]["full_name"] for tok in (motor, dash, props)},
    }


class FixedTimeTests(unittest.TestCase):
    def test_scope_and_static_field(self):
        candidate = dict(kind="metadata_token", table="MemberRef", scope_assembly="UnityEngine.CoreModule",
                         scope_public_key_token="", symbol="UnityEngine.Time::get_fixedDeltaTime",
                         signature_hex="00000c")
        self.assertTrue(unity_fixed_delta_time(candidate))
        for key, value in [("scope_assembly", "UnityEngine.Physics2DModule"),
                           ("scope_public_key_token", None), ("signature_hex", "20000c")]:
            self.assertFalse(unity_fixed_delta_time(dict(candidate, **{key: value})))
        field = dict(name="globalSpeed", static=True, signature_hex="060c", metadata_token="0x04000003")
        row = dict(assembly=ASM, full_name="CupheadTime", metadata_token="0x02000004", field_metadata=[field])
        self.assertEqual(audit_fixed_time({"classes": [row]}, ASM), ("0x02000004", "0x04000003"))
        field["static"] = False
        with self.assertRaisesRegex(Unsupported, "audited static float32"):
            audit_fixed_time({"classes": [row]}, ASM)

    def test_original_private_cli_and_arm11(self):
        audit = os.getenv("CUPHEAD_PRIVATE_AUDIT")
        cc = os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC for original ARM11 verification")
        path = Path(audit)
        index_path = path / "types.json"
        source = path / "CUPHEAD-MANAGED-METHODS.jsonl"
        if not source.is_file():
            source = path / "methods.jsonl"
        index = json.loads(index_path.read_text())
        with source.open() as stream:
            methods = [json.loads(line) for line in stream
                       if '"type": "CupheadTime"' in line or '"type": "LevelPlayerMotor"' in line]
        roots, layout = runtime_slice(index, [m for m in methods if m["assembly"] == ASM])
        cli = Path(__file__).resolve().parents[1] / "builder_cli.py"
        compiler = shlex.split(cc)
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work / "layout.json").write_text(json.dumps(layout))
            subprocess.run([sys.executable, str(cli), "cuphead", "arm11-aot", str(source),
                            "--type-index", str(index_path), "--layout", str(work / "layout.json"),
                            "--output", str(work / "game.o"), "--cc", cc,
                            "--method", roots[0], "--method", roots[1]], check=True)
            fixed, dash = [f"cup_aot_{int(x, 16):08x}" for x in roots]
            (work / "main.c").write_text(f"""
typedef unsigned int u32;
typedef union {{float f; u32 bits;}} Bits;
extern float {fixed}(void);
extern void {dash}(unsigned char *);
static float step, speed;
float cup_u_read_fixed_delta_time(void) {{ return step; }}
float cup_rt_read_global_speed(void) {{ return speed; }}
static void set32(unsigned char *p, u32 v) {{
    for (unsigned i = 0; i < 4; ++i) p[i] = (unsigned char)(v >> (8*i));
}}
static u32 read32(const unsigned char *p) {{
    u32 v = 0;
    for (unsigned i = 0; i < 4; ++i) v |= (u32)p[i] << (8*i);
    return v;
}}
#define CHECK(v) do {{ if (!(v)) return __LINE__; }} while (0)
int main(void) {{
    unsigned char motor[8], dash[8], properties[4];
    set32(motor, (u32)dash);
    set32(motor+4, (u32)properties);
    set32(properties, 0x3e000000u); /* .125 */
    dash[0] = 0;
    set32(dash+4, 0x3d000000u); /* .03125 */
    /* Fixed step independently read from the original Unity TimeManager. */
    Bits original_step = {{.bits = 0x3c88888au}};
    step = original_step.f;
    speed = 1.f;
    CHECK(((Bits){{.f = {fixed}()}}).bits == 0x3c88888au);
    speed = .5f;
    CHECK(((Bits){{.f = {fixed}()}}).bits == 0x3c08888au);
    step = .125f;
    CHECK({fixed}() == .0625f);
    {dash}(motor);
    CHECK(dash[0] == 0 && read32(dash+4) == 0x3d000000u);
    dash[0] = 1;
    set32(dash+4, 0u);
    {dash}(motor);
    CHECK(dash[0] == 1 && read32(dash+4) == 0x3d800000u);
    speed = 0.f;
    CHECK({fixed}() == 0.f);
    {dash}(motor);
    CHECK(dash[0] == 1 && read32(dash+4) == 0x3d800000u);
    speed = .25f;
    step = .25f;
    CHECK({fixed}() == .0625f);
    {dash}(motor);
    CHECK(dash[0] == 0 && read32(dash+4) == 0u);
    dash[0] = 1;
    set32(dash+4, 0x7fc00001u); /* unordered cooldown comparison */
    {dash}(motor);
    CHECK(dash[0] == 1 && (read32(dash+4) & 0x7fffffffu) > 0x7f800000u);
    return 0;
}}
""")
            (work / "test.ld").write_text("SECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*compiler, "-march=armv6k", "-marm", "-mfloat-abi=hard", "-mfpu=vfp",
                            "-ffreestanding", "-fno-sanitize=all", "-O2", "-fno-fast-math", "-nostdlib",
                            f"-Wl,-e,main,-T,{work / 'test.ld'}",
                            str(work / "game.o"), str(work / "main.c"), "-o", str(work / "test.elf")], check=True)
            self.run_elf(work / "test.elf")

    def run_elf(self, path, instruction_budget=100000):
        from elftools.elf.elffile import ELFFile
        from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM
        from unicorn.arm_const import (UC_ARM_REG_FPEXC, UC_ARM_REG_LR, UC_ARM_REG_SP,
                                       UC_ARM_REG_PC, UC_ARM_REG_R0, UC_CPU_ARM_11MPCORE)
        uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        uc.ctl_set_cpu_model(UC_CPU_ARM_11MPCORE)
        uc.reg_write(UC_ARM_REG_FPEXC, 1 << 30)
        with path.open("rb") as stream:
            elf = ELFFile(stream)
            chunks = list(elf.iter_segments(type="PT_LOAD"))
            low = min(s["p_vaddr"] for s in chunks) & ~4095
            high = (max(s["p_vaddr"] + s["p_memsz"] for s in chunks) + 4095) & ~4095
            uc.mem_map(low, high-low)
            for s in chunks:
                if s["p_filesz"]:
                    uc.mem_write(s["p_vaddr"], s.data())
            start = elf.header["e_entry"]
        uc.mem_map(0x200000, 0x10000)
        uc.reg_write(UC_ARM_REG_LR, 0x20fff0)
        uc.reg_write(UC_ARM_REG_SP, 0x20ffe0)
        uc.emu_start(start, 0x20fff0, count=instruction_budget)
        self.assertEqual(uc.reg_read(UC_ARM_REG_PC), 0x20fff0)
        self.assertEqual(uc.reg_read(UC_ARM_REG_R0), 0)


if __name__ == "__main__":
    unittest.main()
