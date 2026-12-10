"""Send exact original or synthetic TagManager strings through ARM11 lookup."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import unittest

try:
    from .cuphead_tagmanager_boot import (StageIndexError, emit_tagmanager_initializer,
                                         read_tagmanager_initializer, table_words)
    from . import test_cuphead_fixed_time as arm
except ImportError:
    from cuphead_tagmanager_boot import (StageIndexError, emit_tagmanager_initializer,
                                        read_tagmanager_initializer, table_words)
    import test_cuphead_fixed_time as arm


def fixture():
    names = [""] * 32
    names[20] = "Bounds_Ground"
    names[31] = "xé🙂 "
    return {"layers": names, "tags": ["Ground", "xé🙂 ", "ground"]}


class TagManagerBootTests(unittest.TestCase):
    def test_exact_utf16_slots_and_order(self):
        layers, tags = table_words(fixture())
        self.assertEqual(layers[31], (0x78, 0xe9, 0xd83d, 0xde42, 0x20))
        self.assertEqual(layers[31], tags[1])
        self.assertEqual(layers[0], ())
        self.assertNotEqual(tags[0], tags[2])
        self.assertIn("cup_u_publish_project_tags(0, 0u)", emit_tagmanager_initializer(dict(fixture(), tags=[])))

    def test_rejects_missing_duplicate_or_corrupt_names(self):
        cases = [dict(fixture(), tags=value) for value in (None, [""], ["x", "x"], ["\udcff"], [str(i) for i in range(1025)])]
        cases += [dict(fixture(), layers=value) for value in ([""]*31, [""]*30 + ["x", "x"])]
        for tree in cases:
            with self.assertRaises(StageIndexError):
                table_words(tree)

    def test_generated_fixture_on_arm11(self):
        self.check_arm11(emit_tagmanager_initializer(fixture()), check_non_ascii=1)

    def test_original_install_tagmanager_on_arm11(self):
        install = os.getenv("CUPHEAD_ORIGINAL_TAGMANAGER_INSTALL")
        if not install:
            self.skipTest("original installation not configured")
        self.check_arm11(read_tagmanager_initializer(Path(install)), check_non_ascii=0)

    def check_arm11(self, bootstrap, check_non_ascii):
        cc = os.getenv("ARM11_CC")
        if not cc:
            self.skipTest("set ARM11_CC")
        native = Path(__file__).with_name("native")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"tagmanager.c").write_text(bootstrap, encoding="ascii")
            (root/"entry.ld").write_text("ENTRY(main)\nSECTIONS { . = 0x10000; .text : { *(.text*) } }\n")
            (root/"main.c").write_text("""
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_layers.h"
#include "cuphead_object_arena.h"
#include "cuphead_managed_string.h"
int cup_install_publish_tagmanager(void);
static _Alignas(8) unsigned char storage[1048576];
#define CHECK(p) do {if(!(p)) return __LINE__;} while(0)
int main(void) {
    CHECK(cup_rt_bind_arena(storage,sizeof storage));
    CHECK(cup_install_publish_tagmanager());
    CHECK(cup_install_publish_tagmanager());
    const uint16_t ground_layer[]={'B','o','u','n','d','s','_','G','r','o','u','n','d'};
    const uint16_t ground_tag[]={'G','r','o','u','n','d'};
    unsigned char *layer=cup_rt_intern_string(ground_layer,13);
    unsigned char *tag=cup_rt_intern_string(ground_tag,6);
    unsigned char *owner=cup_u_create_named_gameobject(tag);
    uint32_t index=~0u;
    const unsigned char *read_tag=0;
    CHECK(layer && tag && owner);
    CHECK(cup_u_name_to_layer(layer,&index) && index==20);
    CHECK(cup_u_set_gameobject_tag(owner,tag));
    CHECK(cup_u_read_gameobject_tag(owner,&read_tag) && read_tag==tag);
#if CHECK_NON_ASCII
    const uint16_t international[]={0x78,0xe9,0xd83d,0xde42,0x20};
    unsigned char *exact=cup_rt_intern_string(international,5);
    unsigned char *shorter=cup_rt_intern_string(international,4);
    CHECK(cup_u_name_to_layer(exact,&index) && index==31);
    CHECK(cup_u_name_to_layer(shorter,&index) && index==~0u);
    CHECK(cup_u_set_gameobject_tag(owner,exact));
    CHECK(!cup_u_set_gameobject_tag(owner,shorter));
#endif
    return 0;
}
""", encoding="ascii")
            elf = root/"fixture.elf"
            sources = ("cuphead_object_arena.c", "cuphead_unity_objects.c", "cuphead_unity_create.c",
                       "cuphead_managed_string.c", "cuphead_unity_layers.c")
            compile_run = subprocess.run([*shlex.split(cc), "-march=armv6k", "-marm", "-mfloat-abi=hard",
                                          "-mfpu=vfp", "-ffreestanding", "-nostdlib", "-O2",
                                          "-Wall", "-Wextra", "-Werror", f"-DCHECK_NON_ASCII={check_non_ascii}",
                                          f"-Wl,-e,main,-T,{root/'entry.ld'}", "-I", str(native),
                                          str(root/"main.c"), str(root/"tagmanager.c"),
                                          *(str(native/name) for name in sources), "-o", str(elf)],
                                         capture_output=True)
            self.assertEqual(compile_run.returncode, 0, "could not compile private TagManager CPU fixture")
            arm.FixedTimeTests.run_elf(self, elf, instruction_budget=5_000_000)
