import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from tools.cuphead_builder import cuphead_opening_pica_vertex as p
from tools.cuphead_builder.test_cuphead_opening_pica_vertex import fixture


DRIVER = r"""
#include "cuphead_opening_vertex_pack.h"
#include <assert.h>
#include <string.h>

typedef struct { uint32_t epoch, fail; } State;
static uint32_t current(void *x) { return ((State *)x)->epoch; }
static int uniform(void *x, uint32_t pass, uint32_t buffer, uint32_t vector, uint32_t out[4]) {
    State *s = x;
    assert(pass < 3 && buffer == 2 && vector == 8);
    out[0]=0x80000000u; out[1]=0x3f800000u; out[2]=0; out[3]=0x40000000u;
    if (s->fail == 1) s->epoch++;
    if (s->fail == 2) out[3]=0x7f800000u;
    return s->fail != 3;
}
int main(void) {
    CupOpeningVertexDraw out = {0}, saved;
    State s = {4,0};
    assert(cup_opening_vertex_stage(2,4,current,uniform,&s,&out));
    assert(out.epoch == 4 && out.pass == 2 && out.spec->num_uniforms == 1);
    assert(out.uniform_words[0][0] == 0x80000000u && out.uniform_words[0][3] == 0x40000000u);
    memcpy(&saved,&out,sizeof out);
    for (uint32_t fail=1; fail<4; fail++) {
        s.epoch=4; s.fail=fail;
        assert(!cup_opening_vertex_stage(1,4,current,uniform,&s,&out));
        assert(memcmp(&saved,&out,sizeof out)==0);
    }
    assert(!cup_opening_vertex_stage(3,4,current,uniform,&s,&out));
    assert(!cup_opening_vertex_stage(0,3,current,uniform,&s,&out));
    return 0;
}
"""


class VertexPack(unittest.TestCase):
    def test_requires_all_passes(self):
        with self.assertRaisesRegex(ValueError, "^opening_pica_pack$"):
            p.emit_private_pack([])

    @unittest.skipUnless(os.environ.get("CUPHEAD_PICASSO") and shutil.which("cc"),
                         "Picasso or C compiler unavailable")
    def test_real_assembler_and_native_uniform_transaction(self):
        native = Path(__file__).with_name("native")
        source, uniforms = p.emit_vertex(*fixture())
        bin = p.assemble(source, os.environ["CUPHEAD_PICASSO"])
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            payload = root / "pack.c"
            payload.write_bytes(p.emit_private_pack([(bin, uniforms)] * 3))
            driver = root / "driver.c"
            driver.write_text(DRIVER)
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-fsanitize=undefined",
                            "-I", str(native), str(native / "cuphead_opening_vertex_pack.c"),
                            str(payload), str(driver), "-o", str(root / "run")], check=True)
            subprocess.run([str(root / "run")], check=True)
