"""Original synthetic fixtures for the typed graph factory and CIL lowering."""
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest
import cuphead_arm11_aot as aot

A="0x02000001"
B="0x02000002"
STRING="0x01000001"
REFS={A:"Example.Root",B:"Example.Child",STRING:"System.String"}
NATIVE=Path(__file__).resolve().parent/"native"

def clone_operand(**patch):
    op={"kind":"metadata_token","table":"MethodSpec","declaring_symbol":"UnityEngine.Object::Instantiate",
        "scope_assembly":"UnityEngine.CoreModule","signature_hex":"1001011e001e00",
        "instantiation_hex":"0a011204"}
    op.update(patch)
    return op

def generated(bound=None, operand=None, wrong_arg=False):
    resource={"kind":"metadata_token","table":"MethodSpec","declaring_symbol":"UnityEngine.Resources::Load",
              "scope_assembly":"UnityEngine.CoreModule","signature_hex":"1001011e000e",
              "instantiation_hex":"0a011204"}
    def record(sig,ops):
        return {"signature_hex":sig,"body_status":"decoded","exception_handlers":[],
                "instructions":[{"offset":i,"opcode":op,"operand":arg} for i,(op,arg) in enumerate(ops)]}
    clone=operand or clone_operand()
    methods={
        0x06000801:record("00011204"+("1208" if wrong_arg else "1204"),
                          [("ldarg.0",None),("call",clone),("ret",None)]),
        0x06000802:record("000112040e",[("ldarg.0",None),("call",resource),("call",clone),("ret",None)])
    }
    return aot.emit_c(methods,list(methods),ref_types=REFS,external_types={STRING:"System.String"},
                      unity_registry=True,resource_types={A},instantiate_types={A} if bound is None else bound)

HARNESS=r"""
#include "cuphead_object_arena.h"
typedef unsigned char byte;
#define A UINT32_C(0x02000001)
#define B UINT32_C(0x02000002)
_Alignas(8) static byte storage[256];
static byte key, path, wrong;
static const byte scalar[8]={42,0,0,0,0,0,0,0};
static const CupRtGraphNode nodes[]={{A,8,scalar},{B,8,0}};
static const CupRtGraphRef refs[]={{0,4,1},{1,0,0}};
static const CupRtGraph graph={nodes,2,refs,2,0};
static const CupRtPrototype entry={A,&key,&graph};
unsigned char *cup_aot_06000801(unsigned char *);
unsigned char *cup_aot_06000802(unsigned char *);
unsigned char *cup_rt_resource_load(uint32_t tag, unsigned char *p) {
    return (tag==A && p==&path) ? &key : 0;
}
static uint32_t bits(const byte *p) {
    return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
}
static byte *link_at(const byte *p) { return (byte *)(uintptr_t)bits(p); }
int run(void) {
    if (!cup_rt_bind_arena(storage,sizeof storage) || !cup_rt_bind_prototypes(&entry,1)) return 1;
    if (cup_rt_instantiate(A,&wrong) || cup_rt_instantiate(B,&key) || cup_rt_instantiate(A,0)) return 2;
    byte *a=cup_aot_06000801(&key), *b=cup_aot_06000802(&path);
    if (!a || !b || a==b || bits(a)!=42 || bits(b)!=42) return 3;
    byte *ac=link_at(a+4), *bc=link_at(b+4);
    if (!ac || !bc || ac==bc || cup_rt_typeof(ac)!=B || cup_rt_typeof(bc)!=B ||
        link_at(ac)!=a || link_at(bc)!=b) return 4;
    a[0]=9; ac[4]=7;
    if (bits(b)!=42 || bc[4] || scalar[0]!=42) return 5;
    CupRtGraphRef duplicate[]={{0,4,1},{0,4,0}};
    CupRtGraph invalid={nodes,2,duplicate,2,0};
    CupRtPrototype bad={A,&wrong,&invalid};
    if (cup_rt_clone_graph(&invalid) || cup_rt_bind_prototypes(&bad,1)) return 6;
    /* Failed registration must not replace a working provider. */
    if (!cup_rt_instantiate(A,&key)) return 7;
    if (!cup_rt_bind_arena(storage,48)) return 8;
    if (cup_rt_instantiate(A,&key)) return 9; /* stale provider */
    if (!cup_rt_bind_prototypes(&entry,1) || !cup_rt_instantiate(A,&key)) return 10;
    if (cup_rt_instantiate(A,&key)) return 11; /* only 16 bytes remain, graph needs 32 */
    if (cup_rt_new(A,8)!=storage+40) return 12; /* OOM left arena intact */
    if (cup_rt_new(A,8)) return 13;
    if (!cup_rt_bind_arena(storage,sizeof storage)) return 14;
    CupRtGraphRef unaligned={0,1,1}, off_end={0,8,1}, missing={0,4,2};
    invalid.refs=&unaligned; invalid.ref_count=1;
    if (cup_rt_clone_graph(&invalid)) return 15;
    invalid.refs=&off_end;
    if (cup_rt_clone_graph(&invalid)) return 16;
    invalid.refs=&missing;
    if (cup_rt_clone_graph(&invalid)) return 17;
    CupRtGraphRef occupied={0,0,1};
    invalid.refs=&occupied;
    if (cup_rt_clone_graph(&invalid)) return 18; /* cannot reinterpret scalar as ref */
    if (cup_rt_new(A,8)!=storage+8) return 19;
    return 0;
}
"""

class PrototypeTests(unittest.TestCase):
    def test_rejects_unbound_factory_and_wrong_signature(self):
        for args in ({"bound":set()},{"bound":{"0x02000003"}},{"wrong_arg":True},
                     {"operand":clone_operand(scope_assembly="Other")},
                     {"operand":clone_operand(signature_hex="1001011e000e")},
                     {"operand":clone_operand(instantiation_hex="0a01120400")},
                     {"operand":clone_operand(instantiation_hex="0a011208")}):
            with self.subTest(args=args), self.assertRaises(aot.Unsupported):
                generated(**args)
    def write_sources(self, root):
        (root/"generated.c").write_text(generated())
        (root/"harness.c").write_text(HARNESS)
    def test_host_factory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.write_sources(root)
            # The runtime stores 32-bit pointers; a non-PIE host fixture models
            # the target address width without modifying arena semantics.
            (root/"main.c").write_text("int run(void); int main(void){return run();}")
            # PE64 needs an explicit low image base, and MinGW CI has no libubsan.
            flags = (["-Wl,--disable-dynamicbase,--image-base,0x400000"]
                     if os.name == "nt" else ["-fno-pie","-no-pie","-fsanitize=undefined"])
            exe = root / ("run.exe" if os.name == "nt" else "run")
            subprocess.run(["cc","-std=c11","-O2","-Wall","-Wextra","-Werror",*flags,
                "-I",str(NATIVE),str(root/"generated.c"),str(root/"harness.c"),
                str(NATIVE/"cuphead_object_arena.c"),str(root/"main.c"),"-o",str(exe)],check=True)
            self.assertEqual(subprocess.run([str(exe)]).returncode,0)
    def test_arm1176_factory(self):
        cc=shlex.split(os.environ.get("ARM_CC","arm-none-eabi-gcc"))
        qemu=os.environ.get("ARM_QEMU","qemu-arm")
        if not cc or not shutil.which(cc[0]) or not shutil.which(qemu):
            if "ARM_QEMU" in os.environ: self.fail("Explicit ARM tools unavailable")
            self.skipTest("ARM cross-compiler or QEMU unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); self.write_sources(root)
            flags=["-march=armv6k","-mtune=mpcore","-marm","-mfloat-abi=hard","-mfpu=vfp"]
            objects=[]
            for source in (root/"generated.c",root/"harness.c",NATIVE/"cuphead_object_arena.c"):
                obj=root/(source.stem+".o"); objects.append(str(obj))
                subprocess.run([*cc,*flags,"-std=c11","-O2","-ffreestanding","-Wall","-Wextra","-Werror",
                                "-fno-unwind-tables","-fno-asynchronous-unwind-tables",
                                "-I",str(NATIVE),"-c",str(source),"-o",str(obj)],check=True)
            start=root/"start.S"
            start.write_text(".text\n.arm\n.global _start\n.type _start,%function\n"
                             "_start:\n bl run\n mov r7,#1\n svc #0\n b .\n"
                             '.section .note.GNU-stack,"",%progbits\n')
            exe=root/"run.elf"
            subprocess.run([*cc,*flags,"-nostdlib","-static","-Wl,-Ttext=0x10000",
                            "-Wl,-e,_start",str(start),*objects,"-lgcc","-o",str(exe)],check=True)
            self.assertEqual(subprocess.run([qemu,"-cpu","arm1176",str(exe)],timeout=30).returncode,0)
            print("ARM1176 typed graph factory and resource-to-clone path passed")
