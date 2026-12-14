from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder.cuphead_opening_uniform_source import emit_uniform_source


def field(lane=3):
    return dict(buffer_slot=2, vector=9, lane=lane, byte_offset=144+4*lane,
                variable_offset=4, buffer_name='Cb', variable='Color')


class OpeningNamedSource(unittest.TestCase):
    def test_requires_each_exact_live_lane_once(self):
        live = {(2, 9, 3)}
        for routes in (None, [], [field(2)], [field(), field()]):
            with self.assertRaisesRegex(ValueError, "^opening_uniform_routes$"):
                emit_uniform_source([([(2,9)], live, routes)]*3)

    @unittest.skipUnless(shutil.which("cc"), "needs host C")
    def test_transaction_preserves_bits_fails_without_writing_on_stale_or_missing(self):
        native = Path(__file__).parent / "native"
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d/"generated.c").write_bytes(emit_uniform_source(
                [([(2,9)], {(2,9,3)}, [field()]), ([],set(),[]), ([],set(),[])]))
            (d/"check.c").write_text(r'''
#include "cuphead_opening_uniform_source.h"
#include <assert.h>
#include <string.h>

static uint32_t now = 7;
static unsigned calls, mode;
static uint32_t epoch(void *ctx) { (void)ctx; return now; }
static int lookup(void *ctx, uint32_t pass, const char *b, const char *v,
                  uint32_t off, uint32_t *bits) {
    uint32_t nested[4];
    assert(pass == 0 && !strcmp(b,"Cb") && !strcmp(v,"Color") && off == 4);
    assert(!cup_opening_named_read(ctx,0,2,9,nested));
    calls++;
    if (mode==1) return 0;
    if (mode==2) now++;
    *bits = mode==3 ? 0x7f800000u : 0x80000000u;
    return 1;
}

int main(void) {
    CupOpeningNamedSource src = {&src,epoch,lookup,7,0};
    uint32_t out[4] = {1,2,3,4};
    assert(cup_opening_named_read(&src,0,2,9,out));
    assert(calls==1 && !out[0] && !out[1] && !out[2] && out[3]==0x80000000u);
    out[3]=99;
    assert(!cup_opening_named_read(&src,0,2,8,out));
    assert(!cup_opening_named_read(&src,1,2,9,out));
    for (mode=1;mode<=3;mode++) {
        now=7;
        assert(!cup_opening_named_read(&src,0,2,9,out) && out[3]==99);
    }
    assert(calls==4);
    return 0;
}
''')
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror",
                            "-fsanitize=undefined", "-I", str(native),
                            str(native/"cuphead_opening_uniform_source.c"),
                            str(d/"generated.c"), str(d/"check.c"), "-o", str(d/"check")], check=True)
            subprocess.run([str(d/"check")], check=True)
