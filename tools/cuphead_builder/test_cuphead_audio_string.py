"""Exact UTF-16 access and bounded original lowercase audio-name path."""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

try:
    from . import test_cuphead_settings_hot as warm_test
    from .cuphead_arm11_aot import Unsupported, compile_object, emit_c, read_methods, scoped_string_accessor
except ImportError:
    import test_cuphead_settings_hot as warm_test
    from cuphead_arm11_aot import Unsupported, compile_object, emit_c, read_methods, scoped_string_accessor

ASM = "Assembly-CSharp.dll"
KEY = "b77a5c561934e089"


def operand(name, sig):
    return dict(kind="metadata_token",table="MemberRef",scope_assembly="mscorlib",scope_public_key_token=KEY,
                symbol="System.String::" + name,signature_hex=sig)


def accessor(sig, ops):
    return dict(type="Fixture",signature_hex=sig,body_status="decoded",exception_handlers=[],
                instructions=[dict(offset=i,opcode=op[0],operand=op[1] if len(op)>1 else None)
                              for i,op in enumerate(ops)])


class AudioStringTests(unittest.TestCase):
    def test_scope_signature_and_exact_receiver(self):
        length = operand("get_Length","200008")
        chars = operand("get_Chars","20010308")
        self.assertEqual(scoped_string_accessor(length),"System.String::get_Length")
        self.assertEqual(scoped_string_accessor(chars),"System.String::get_Chars")
        self.assertIsNone(scoped_string_accessor(dict(chars,scope_public_key_token="")))
        self.assertIsNone(scoped_string_accessor(dict(length,signature_hex="000008")))
        t=0x06000001
        wrong=accessor("00010808",[("ldarg.0",),("callvirt",length),("ret",)])
        with self.assertRaisesRegex(Unsupported,"exact typed string"):
            emit_c({t:wrong},[t],managed_strings=True)
        with self.assertRaisesRegex(Unsupported,"requires the checked native string ABI"):
            emit_c({t:wrong},[t],managed_ascii_casing=True)

    def test_exact_original_audio_string_helper_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        source,index = folder/"methods.jsonl",folder/"types.json"
        methods=read_methods(source,ASM)
        root=next(t for t,m in methods.items() if m["type"]=="StringExtensions" and m["name"]=="ToLowerIfNecessary")
        jump=next(m for m in methods.values() if m["type"]=="LevelPlayerMotor" and m["name"]=="HandleJumping")
        text=next(i["operand"]["value"] for i in jump["instructions"] if i["opcode"]=="ldstr")
        self.assertTrue(text and text.isascii() and text == text.lower())
        original_units=",".join(hex(ord(c)) for c in text)
        chars=accessor("0002080e08",[("ldarg.0",),("ldarg.1",),("callvirt",operand("get_Chars","20010308")),("ret",)])
        length=accessor("0001080e",[("ldarg.0",),("callvirt",operand("get_Length","200008")),("ret",)])
        cli=Path(__file__).resolve().parents[1]/"builder_cli.py"
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            (work/"layout.json").write_text(json.dumps(dict(assembly=ASM,fields={},managed_strings=True,
                                                            managed_ascii_casing=True)))
            subprocess.run([sys.executable,str(cli),"cuphead","arm11-aot",str(source),"--type-index",str(index),
                            "--layout",str(work/"layout.json"),"--output",str(work/"game.o"),"--cc",cc,
                            "--method",hex(root)],check=True)
            compiler=shlex.split(cc)
            compile_object(emit_c({0x06000001:chars,0x06000002:length},[0x06000001,0x06000002],
                                  managed_strings=True),work/"accessors.o",compiler)
            (work/"test.ld").write_text("SECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            (work/"main.c").write_text(f"""
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
extern unsigned char *cup_aot_{root:08x}(unsigned char *);
extern uint32_t cup_aot_06000001(unsigned char *,uint32_t);
extern uint32_t cup_aot_06000002(unsigned char *);
#define CHECK(p) do{{if(!(p))return __LINE__;}}while(0)
int main(unsigned scenario) {{
    _Alignas(8) unsigned char storage[1024];
    CHECK(cup_rt_bind_arena(storage,sizeof storage));
    static const uint16_t key[]={{{original_units}}};
    static const uint16_t ascii[]={{0x6a,0,0x32,0x5f,0x70}};
    static const uint16_t upper[]={{0x41}};
    static const uint16_t pair[]={{0xd83d,0xde80}};
    unsigned char *input=cup_rt_intern_string(key,sizeof key/sizeof key[0]);
    unsigned char *units=cup_rt_intern_string(pair,2);
    CHECK(input&&units);
    if(scenario==1) input=cup_rt_intern_string(upper,1);
    if(scenario==2) input=units;
    if(scenario==3) input=0;
    if(scenario==4) {{(void)cup_aot_06000001(units,2);return 99;}}
    if(scenario) {{(void)cup_aot_{root:08x}(input);return 99;}}
    unsigned char *mixed=cup_rt_intern_string(ascii,5);
    unsigned char *empty=cup_rt_intern_string(0,0);
    CHECK(mixed&&empty);
    CHECK(cup_aot_{root:08x}(input)==input&&cup_aot_{root:08x}(mixed)==mixed&&cup_aot_{root:08x}(empty)==empty);
    CHECK(cup_aot_06000002(units)==2&&cup_aot_06000001(units,0)==0xd83du&&cup_aot_06000001(units,1)==0xde80u);
    CHECK(cup_aot_06000002(mixed)==5&&cup_aot_06000001(mixed,1)==0);
    return 0;
}}
""")
            n=Path(__file__).resolve().with_name("native")
            subprocess.run([*compiler,"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                            "-ffreestanding","-fno-sanitize=all","-O2","-nostdlib",
                            f"-Wl,-e,main,-T,{work/'test.ld'}","-I",str(n),
                            *(str(work/x) for x in ("game.o","accessors.o","main.c")),
                            str(n/"cuphead_object_arena.c"),str(n/"cuphead_managed_string.c"),
                            "-o",str(work/"test.elf")],check=True)
            from unicorn import UcError,UC_ERR_INSN_INVALID,UC_ERR_EXCEPTION
            from unicorn.arm_const import UC_ARM_REG_PC,UC_ARM_REG_R0
            for case in range(5):
                with self.subTest(case=case):
                    u,start,end=warm_test.SettingsHotTests.prepare(self,work/"test.elf",case)
                    if case:
                        with self.assertRaises(UcError) as e:
                            u.emu_start(start,end,count=80000)
                        self.assertIn(e.exception.errno,(UC_ERR_INSN_INVALID,UC_ERR_EXCEPTION))
                    else:
                        u.emu_start(start,end,count=80000)
                        self.assertEqual(u.reg_read(UC_ARM_REG_PC),end)
                        self.assertEqual(u.reg_read(UC_ARM_REG_R0),0)


if __name__=="__main__":
    unittest.main()
