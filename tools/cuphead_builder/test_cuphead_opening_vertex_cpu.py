import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from tools.cuphead_builder.cuphead_opening_fragment_c import emit_fragment_pack
from tools.cuphead_builder.cuphead_opening_vertex_cpu import emit_cpu_vertices,vertex_roots
from tools.cuphead_builder.cuphead_opening_pixel_ir import lower_pixel
from tools.cuphead_builder.test_cuphead_opening_pixel_ir import fixture


def drawing():
    vs=dict(nodes=[("input",2,0),("input",2,1),("literal",0),("input",2,3),
                   ("input",5,0),("input",5,1)],
            sample_sites=[],outputs={7:dict(lanes=dict(enumerate((0,1,2,3)))),
                                     9:dict(lanes={0:4,1:5})})
    ps=lower_pixel(*fixture())
    stage=dict(shader_sha256="vs",signatures=dict(outputs=[
        dict(name="SV_POSITION",index=0,system=1,kind=3,used=15,register=7)]))
    links=dict(vertex_sha256="vs",links=[dict(vertex_register=9,pixel_register=0,
               mask=3,component_type=3,rasterized=False)])
    return vs,ps,stage,links


class OpeningCpuVertices(unittest.TestCase):
    def test_links_live_fragment_lanes_and_rejects_centroid(self):
        vs,ps,stage,links=drawing()
        self.assertEqual(vertex_roots(vs,ps,stage,links),[0,1,2,3,4,5])
        ps["input_modes"][0]=3
        with self.assertRaisesRegex(ValueError,"opening_vertex_cpu_interpolation"):
            vertex_roots(vs,ps,stage,links)

    @unittest.skipUnless(shutil.which("cc"),"C compiler unavailable")
    def test_native_generated_vs_extracts_quad_without_w_or_uv_substitution(self):
        vs,ps,stage,links=drawing()
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            (d/"vs.c").write_bytes(emit_cpu_vertices([vs]*3,[ps]*3,[stage]*3,[links]*3))
            (d/"ps.c").write_bytes(emit_fragment_pack([ps]*3))
            (d/"test.c").write_text(r'''
#include "cuphead_opening_quad_vertices.h"
#include <assert.h>
int main(void) {
    const uint32_t w=0x40000000, neg=0xc0000000, one=0x3f800000;
    uint32_t x[4][5]={{neg,w,w,0,0},{w,w,w,one,0},{neg,neg,w,0,one},{w,neg,w,one,one}};
    CupOpeningBlitVertexInputs i={{x[0],x[1],x[2],x[3]},0,5,0};
    CupOpeningBlitVaryings b;
    assert(cup_opening_eval_blit_vertices(0,&i,&b) && b.count==2);
    assert(b.corners[1][0]==one && !b.corners[1][1]);
    assert(b.corners[2][1]==one && !b.corners[2][0]);
    x[2][2]=one;b.count=99;
    assert(!cup_opening_eval_blit_vertices(0,&i,&b) && b.count==99);
    x[2][2]=w;x[1][0]=one;
    assert(!cup_opening_eval_blit_vertices(0,&i,&b) && b.count==99);
    return 0;
}
''')
            native=Path(__file__).with_name("native")
            subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror","-O2","-ffp-contract=off",
                            *([] if os.name=="nt" else ["-fsanitize=undefined"]),"-I",str(native),str(native/"cuphead_opening_quad_vertices.c"),
                            str(d/"vs.c"),str(d/"ps.c"),str(d/"test.c"),"-o",str(d/("test.exe" if os.name=="nt" else "test"))],check=True)
            subprocess.run([str(d/("test.exe" if os.name=="nt" else "test"))],check=True)

    @unittest.skipUnless(shutil.which("cc"),"C compiler unavailable")
    def test_private_differential_fixture_runs_two_stages(self):
        from tools.cuphead_builder.cuphead_opening_native_execution import fixture_c
        vs,ps,stage,links=drawing()
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            (d/"vs.c").write_bytes(emit_cpu_vertices([vs]*3,[ps]*3,[stage]*3,[links]*3))
            (d/"ps.c").write_bytes(emit_fragment_pack([ps]*3))
            (d/"fixture.c").write_text(fixture_c([vs]*3,[ps]*3,[stage]*3,[links]*3))
            native=Path(__file__).with_name("native")
            subprocess.run(["cc","-std=c11","-O2","-Wall","-Wextra","-Werror",
                            "-ffp-contract=off",*([] if os.name=="nt" else ["-fsanitize=undefined"]),
                            "-I",str(native),*(str(d/name) for name in ("vs.c","ps.c","fixture.c")),
                            "-o",str(d/("test.exe" if os.name=="nt" else "test"))],check=True)
            subprocess.run([str(d/("test.exe" if os.name=="nt" else "test"))],check=True)
