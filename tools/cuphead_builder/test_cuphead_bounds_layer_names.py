"""Audit raw enum constants and exercise the original four enum-name slices."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

try:
    from . import test_cuphead_fixed_time as arm
    from . import cuphead_arm11_aot as aot
except ImportError:
    import test_cuphead_fixed_time as arm
    import cuphead_arm11_aot as aot


GAME = "Assembly-CSharp.dll"
NATIVE = Path(__file__).resolve().with_name("native")
PROBE = {18: "Test_Walls", 19: "Test_Ceil", 20: "Test_Ground"}


def idx(table, row):
    return NS(table=NS(name=table), row=row)


def fixture_tables(values):
    clr = NS(Name="mscorlib", PublicKey=NS(value=bytes.fromhex("b77a5c561934e089")))
    base = NS(TypeName="Enum", TypeNamespace="System", ResolutionScope=idx("AssemblyRef",clr))
    instance = NS(Name="value__", Flags=NS(fdStatic=False, fdLiteral=False, fdRTSpecialName=True),
                  Signature=NS(value=b"\x06\x08"))
    literals = [NS(Name=name, Flags=NS(fdStatic=True, fdLiteral=True, fdHasDefault=True),
                   Signature=NS(value=aot.LAYER_ENUM_FIELD_SIGNATURE)) for value,name in values]
    layer_type = NS(TypeName="Layers",TypeNamespace="",Extends=idx("TypeRef",base),
                    FieldList=[idx("Field",f) for f in [instance,*literals]])
    constants = [NS(Parent=idx("Field",field), Type=8, Padding=0,
                    Value=NS(value=value.to_bytes(4,"little",signed=True)))
                 for field,(value,name) in zip(literals,values)]
    types = [NS(TypeName="Other")] * 0x2f6 + [layer_type]
    return NS(TypeDef=NS(rows=types), Constant=NS(rows=constants))


def original_fragment(record):
    """Retain every instruction within each real enum lookup, isolating other Unity calls."""
    original_ops = record["instructions"]
    sites = aot.setup_layer_sites(record)
    probe = dict(record, instructions=[], local_signature_hex="0709"+"08"*5+"118bdc"*4)
    out = probe["instructions"]
    def append(opcode,operand=None):
        out.append(dict(opcode=opcode,operand=operand,offset=len(out)))
    append("ldarg.1")
    append("switch",[])
    append("br")
    ends = [2]
    for site_index, _ in sites.values():
        out[1]["operand"].append(len(out))
        for ins in original_ops[site_index-2:site_index+4]:
            append(ins["opcode"],ins.get("operand"))
        append("pop")
        ends.append(len(out))
        append("br")
    for i in ends:
        out[i]["operand"] = len(out)
    append("ldnull")
    append("ret")
    return probe


class BoundsLayerTests(unittest.TestCase):
    def test_raw_literal_types_identity_and_aliases(self):
        good = fixture_tables(list(PROBE.items()))
        self.assertEqual(aot._layers_constant_map(good),PROBE)
        with self.assertRaisesRegex(aot.Unsupported,"aliased"):
            aot._layers_constant_map(fixture_tables([(18,"A"),(18,"B")]))
        good.Constant.rows[1].Type = 9
        with self.assertRaisesRegex(aot.Unsupported,"signed int32"):
            aot._layers_constant_map(good)
        good.Constant.rows.pop()
        good.Constant.rows[1].Type = 8
        with self.assertRaisesRegex(aot.Unsupported,"missing unique"):
            aot._layers_constant_map(good)

    def test_original_enum_lookup_slices_on_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        original = aot.read_methods(folder/"methods.jsonl",GAME)[aot.SETUP_COLLIDER]
        self.assertEqual([v for _,v in aot.setup_layer_sites(original).values()],[18,18,19,20])
        record = original_fragment(original)
        bad = dict(record,instructions=[dict(i) for i in record["instructions"]])
        next(i for i in bad["instructions"] if i["opcode"]=="constrained.")["operand"] = dict(
            next(i for i in bad["instructions"] if i["opcode"]=="constrained.")["operand"],rid=0x2f8)
        with self.assertRaisesRegex(aot.Unsupported,"unverified constrained"):
            aot.setup_layer_sites(bad)
        original_index = json.loads((folder/"types.json").read_text())
        enum_rows = [r for r in original_index["classes"] if r["assembly"]==GAME
                     and r["metadata_token"] in ("0x02000495",aot.LAYER_ENUM)]
        self.assertEqual(len(enum_rows),2)
        transform = "0x01000003"
        index = dict(classes=enum_rows,type_references=[dict(assembly=GAME,metadata_token=transform,
                           full_name="UnityEngine.Transform",scope_assembly="UnityEngine.CoreModule")])
        layout = dict(assembly=GAME,fields={},unity_registry=True,managed_strings=True,
                      ref_types={transform:"UnityEngine.Transform"},external_types={transform:"UnityEngine.Transform"})
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work/"methods.jsonl").write_text(json.dumps(record)+"\n")
            (work/"types.json").write_text(json.dumps(index))
            (work/"layout.json").write_text(json.dumps(layout))
            # The external proof step needs the game's original DLL, not
            # retained locally. This fixture substitutes a raw-table projection
            # solely for exercising the normal builder/lowering/link entry point.
            with patch.object(aot,"prove_setup_layer_names",
                              return_value=aot._layers_constant_map(fixture_tables(list(PROBE.items())))):
                aot.main([str(work/"methods.jsonl"),"--type-index",str(work/"types.json"),
                          "--layout",str(work/"layout.json"),"--original-game-assembly",str(work/"fixture.dll"),
                          "--method",hex(aot.SETUP_COLLIDER),"--cc",cc,"--output",str(work/"game.o")])
            (work/"main.c").write_text("""
#include <stdint.h>
#include "cuphead_managed_string.h"
#include "cuphead_object_arena.h"
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
static _Alignas(8) unsigned char arena[2048];
static unsigned calls, which;
static const char *titles[] = {"Test_Walls", "Test_Walls", "Test_Ceil", "Test_Ground"};
extern unsigned char *cup_aot_060012cc(unsigned char *,uint32_t);
int cup_u_name_to_layer(const unsigned char *name, uint32_t *out) {
    uint32_t n; uint16_t unit;
    if (!cup_rt_string_length(name,&n) || which>=4) return 0;
    const char *expected = titles[which];
    for (unsigned i=0;i<n;++i)
        if (!expected[i] || !cup_rt_string_char_at(name,i,&unit) || unit!=(uint16_t)expected[i]) return 0;
    if (expected[n]) return 0;
    ++calls; *out = 7; /* Explicit observation fixture, not an original layer index. */
    return 1;
}
int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *level = cup_rt_new(0x02000491u,4);
    CHECK(level);
    for (which=0;which<4;++which) CHECK(cup_aot_060012cc(level,which)==0 && calls==which+1);
    CHECK(cup_aot_060012cc(level,4)==0 && calls==4);
    return 0;
}
""")
            (work/"test.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            subprocess.run([*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-fno-sanitize=all","-nostdlib","-O2",f"-I{NATIVE}",
                            f"-Wl,-e,main,-T,{work/'test.ld'}",str(work/"game.o"),str(work/"main.c"),
                            *[str(NATIVE/n) for n in ("cuphead_object_arena.c","cuphead_managed_string.c")],
                            "-o",str(work/"test.elf")],check=True)
            arm.FixedTimeTests.run_elf(self,work/"test.elf")
