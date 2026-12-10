"""Scoped original Transform.parent property with a checked ARM11 provider fixture."""
import copy
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

try:
    from . import test_cuphead_fixed_time as arm
    from . import cuphead_arm11_aot as aot
except ImportError:
    import test_cuphead_fixed_time as arm
    import cuphead_arm11_aot as aot

GAME, CORE = "Assembly-CSharp.dll", "UnityEngine.CoreModule.dll"
TRANSFORM = "0x01000003"
NATIVE = Path(__file__).resolve().with_name("native")
PARENT_SET = dict(kind="metadata_token",table="MemberRef",rid=0x279,symbol="UnityEngine.Transform::set_parent",
                  signature_hex="200101120d",scope_assembly="UnityEngine.CoreModule",scope_public_key_token="")


class TransformParentSetterTests(unittest.TestCase):
    def test_requires_exact_property_not_setparent_or_other_module(self):
        ext = {TRANSFORM:"UnityEngine.Transform"}
        self.assertEqual(aot.unity_transform_parent_setter(PARENT_SET,ext),TRANSFORM)
        for patch in (dict(rid=0x27a),dict(symbol="UnityEngine.Transform::SetParent"),
                      dict(signature_hex="200201120d02"),dict(scope_assembly="Similar")):
            self.assertIsNone(aot.unity_transform_parent_setter(dict(PARENT_SET,**patch),ext))

    def test_original_managed_property_branch_and_fixture_on_arm11(self):
        audit, cc = os.getenv("CUPHEAD_PRIVATE_AUDIT"), os.getenv("ARM11_CC")
        if not audit or not cc:
            self.skipTest("set CUPHEAD_PRIVATE_AUDIT and ARM11_CC")
        folder = Path(audit)
        log = folder/"CUPHEAD-MANAGED-METHODS.jsonl"
        canonical = log.is_file()
        if not canonical:
            log = folder/"methods.jsonl"
        game = aot.read_methods(log,GAME)
        core = aot.read_methods(log,CORE)
        types_path = folder/("CUPHEAD-MANAGED-TYPE-INDEX.json" if canonical else "types.json")
        index = json.loads(types_path.read_text())
        classes = [r for r in index["classes"] if (r["assembly"],r["full_name"]) in (
            (GAME,"Level"),(CORE,"UnityEngine.Transform"),(CORE,"UnityEngine.RectTransform"))]
        ext = {TRANSFORM:"UnityEngine.Transform"}
        if canonical or "type_references" in index:
            refs = [r for r in index["type_references"] if r["assembly"]==GAME and r["metadata_token"]==TRANSFORM]
        else:
            refs = [dict(assembly=GAME,metadata_token=TRANSFORM,scope_assembly="UnityEngine.CoreModule",
                         full_name="UnityEngine.Transform")]
        index = dict(classes=classes,type_references=refs)
        original = {t:core[t] for t in (0x0600115d,0x0600115f)}
        self.assertTrue(aot.audit_transform_parent_property(index,original))
        broken = copy.deepcopy(original)
        broken[0x0600115d]["instructions"][3]["operand"] += 1
        with self.assertRaisesRegex(aot.Unsupported,"warning or non-Rect"):
            aot.audit_transform_parent_property(index,broken)
        create = game[0x060012cb]
        operand = next(i["operand"] for i in create["instructions"]
                       if isinstance(i.get("operand"),dict) and i["operand"].get("symbol")==PARENT_SET["symbol"])
        self.assertEqual({k:operand.get(k) for k in PARENT_SET},PARENT_SET)
        # Exercise the exact original call in isolation; two synthetic typed
        # owner fields replace the original object construction solely here.
        fields = {}
        fieldspecs = [(0x1c06,"collidersRoot"),(0x1c07,"fixtureParent")]
        instructions = []
        for offset,(rid,name) in enumerate(fieldspecs):
            fields[f"0x04{rid:06x}"] = dict(owner="Level",owner_token="0x02000491",symbol="Level::"+name,
                                          offset=offset*4,object_size=8,signature_hex="06120d")
            instructions += [("ldarg.0",None),("ldfld",dict(kind="metadata_token",table="Field",rid=rid,
                             symbol="Level::"+name,declaring_type_token="0x02000491"))]
        instructions += [("callvirt",operand),("ret",None)]
        fixture = dict(create,instructions=[dict(opcode=op,operand=arg,offset=i)
                                            for i,(op,arg) in enumerate(instructions)])
        layout = dict(assembly=GAME,fields=fields,unity_registry=True,transform_parent_property=True,
                      ref_types={"0x02000491":"Level",**ext},external_types=ext)
        with tempfile.TemporaryDirectory() as temp:
            work = Path(temp)
            (work/"types.json").write_text(json.dumps(index))
            (work/"layout.json").write_text(json.dumps(layout))
            (work/"methods.jsonl").write_text("".join(json.dumps(r)+"\n" for r in [fixture,*original.values()]))
            subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/"builder_cli.py"),"cuphead","arm11-aot",
                            str(work/"methods.jsonl"),"--layout",str(work/"layout.json"),"--type-index",str(work/"types.json"),
                            "--method","0x060012cb","--cc",cc,"--output",str(work/"parent.o")],check=True)
            (work/"main.c").write_text("""
#include <stdint.h>
#include "cuphead_object_arena.h"
#include "cuphead_unity_objects.h"
#define CHECK(p) do {if (!(p)) return __LINE__;} while (0)
#define TRANSFORM 0x02fffffeu
static _Alignas(8) unsigned char arena[512];
static unsigned char *child, *parent, *rect;
static unsigned calls;
extern void cup_aot_060012cb(unsigned char *);
int cup_u_set_transform_parent_world(unsigned char *tr,unsigned char *p,uint32_t keep_world) {
    /* Observe exact ABI only. Do not publish a fake reparent or invent Unity TRS. */
    if (tr!=child || p!=(calls?0:parent) || keep_world!=1u) return 0;
    ++calls;
    return 1;
}
int main(void) {
    CHECK(cup_rt_bind_arena(arena,sizeof arena));
    unsigned char *level=cup_rt_new(0x02000491u,8);
    unsigned char *go1=cup_rt_new(0x02ffffffu,4), *go2=cup_rt_new(0x02ffffffu,4), *go3=cup_rt_new(0x02ffffffu,4);
    child=cup_rt_new(TRANSFORM,4); parent=cup_rt_new(TRANSFORM,4); rect=cup_rt_new(TRANSFORM,4);
    CHECK(level && child && parent && rect && cup_u_register(go1,go1) && cup_u_register(go2,go2)
          && cup_u_register(go3,go3) && cup_u_register(child,go1) && cup_u_register(parent,go2)
          && cup_u_register(rect,go3));
    CHECK(!cup_u_transform_is_plain(child) && !cup_u_transform_is_plain(parent) && !cup_u_transform_is_plain(rect));
    CHECK(cup_u_publish_transform_kind(child,CUP_U_TRANSFORM_PLAIN));
    CHECK(cup_u_publish_transform_kind(parent,CUP_U_TRANSFORM_PLAIN));
    CHECK(cup_u_publish_transform_kind(rect,CUP_U_TRANSFORM_RECT));
    CHECK(!cup_u_publish_transform_kind(rect,CUP_U_TRANSFORM_PLAIN));
    CHECK(!cup_u_publish_transform_kind(child,CUP_U_TRANSFORM_RECT));
    CHECK(!cup_u_publish_transform_kind(go3,CUP_U_TRANSFORM_PLAIN));
    CHECK(cup_u_transform_is_plain(child) && cup_u_transform_is_plain(parent) && !cup_u_transform_is_plain(rect));
    CHECK(cup_rt_store_ref(level,child,TRANSFORM) && cup_rt_store_ref(level+4,parent,TRANSFORM));
    cup_aot_060012cb(level);
    CHECK(calls==1 && cup_rt_store_ref(level+4,0,TRANSFORM));
    cup_aot_060012cb(level);
    CHECK(calls==2);
#if REJECT
    /* Unknown/RectTransform even with live generic native Transform tag. */
    CHECK(cup_rt_store_ref(level,rect,TRANSFORM));
    cup_aot_060012cb(level);
    return 99; /* Must trap before crossing provider boundary. */
#endif
    return 0;
}
""")
            (work/"test.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            command = [*shlex.split(cc),"-march=armv6k","-marm","-mfloat-abi=hard","-mfpu=vfp",
                       "-ffreestanding","-fno-sanitize=all","-nostdlib","-O2",f"-I{NATIVE}",
                       f"-Wl,-e,main,-T,{work/'test.ld'}",str(work/"parent.o"),str(work/"main.c"),
                       *[str(NATIVE/n) for n in ("cuphead_object_arena.c","cuphead_unity_objects.c")]]
            from unicorn import UcError, UC_ERR_INSN_INVALID
            for reject in (0,1):
                exe = work/f"test{reject}.elf"
                subprocess.run([*command,f"-DREJECT={reject}","-o",str(exe)],check=True)
                if reject:
                    with self.assertRaises(UcError) as trapped:
                        arm.FixedTimeTests.run_elf(self,exe)
                    self.assertEqual(trapped.exception.errno,UC_ERR_INSN_INVALID)
                else:
                    arm.FixedTimeTests.run_elf(self,exe)
