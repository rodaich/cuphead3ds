"""Compare ARM11 compiled opening vertex results to the same-draw IR replay."""
from argparse import ArgumentParser
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from .cuphead_opening_fragment_c import emit_fragment_pack
from .cuphead_opening_trace import REPORT_MAX, need
from .cuphead_opening_trace_ia_words import load
from .cuphead_opening_trace_replay import fullscreen_quad, replay, restore_plan
from .cuphead_opening_vertex_cpu import emit_cpu_vertices
from .cuphead_opening_vertex_ir import from_bits
from .cuphead_player_template_native import PlayerTemplateNativeError, run_private_arm11


def fixture_source(result):
    rows,outputs,triangles=(result[k] for k in ("vertices","outputs","triangles"))
    p=result["shader_pass"]
    need(fullscreen_quad(outputs,triangles))
    corners={}
    masks=[0,0]
    for i,j in enumerate(triangles):
        row=outputs[j]
        x,y,z,w=map(from_bits,row[:4])
        corner=int(x==w)|int(y==-w)<<1
        corners[corner]=row[4:]
        masks[i//3]|=1<<corner
    diagonal=int(sorted(masks)==[11,13])
    def array(name,data):
        return ("static const uint32_t "+name+"[]={"+
                ",".join(f"0x{x:08x}u" for x in data or [0])+"};")
    code=['#include "cuphead_opening_quad_vertices.h"']
    code.extend(array(f"input_{i}",row) for i,row in enumerate(rows))
    code.extend(array(f"output_{i}",row) for i,row in enumerate(outputs))
    code.extend(array(f"corner_{k}",corners[k]) for k in range(4))
    code.append(array("constants",result["vs_words"]))
    n=len(rows)
    ninput=len(rows[0])
    vcount=len(outputs[0])-4
    ccount=len(result["vs_words"])
    pc=len(result["ps_words"])
    code.append(f"""
/* Freestanding fixture only: aggregate copies/zeroing inserted by Clang. */
void __aeabi_memclr8(void *out,__SIZE_TYPE__ n) {{
    volatile unsigned char *p=out;
    for (__SIZE_TYPE__ i=0;i<n;++i) p[i]=0;
}}
void __aeabi_memcpy4(void *out,const void *in,__SIZE_TYPE__ n) {{
    volatile unsigned char *p=out;
    const unsigned char *q=in;
    for (__SIZE_TYPE__ i=0;i<n;++i) p[i]=q[i];
}}
static int equal(const uint32_t *a,const uint32_t *b,unsigned n) {{
    for (unsigned i=0;i<n;++i) if (a[i]!=b[i]) return 0;
    return 1;
}}
int main(void) {{
    const CupOpeningFragmentPass *v=&cup_original_opening_cpu_vertices[{p}];
    const CupOpeningFragmentPass *f=&cup_original_opening_fragments[{p}];
    const uint32_t *const expected[]={{{",".join(f"output_{i}" for i in range(n))}}};
    const uint32_t *const corners[]={{corner_0,corner_1,corner_2,corner_3}};
    const CupOpeningBlitTopology ia={{
        .vertices={{{",".join(f"input_{i}" for i in range(n))}}},
        .vertex_count={n}u,.input_count={ninput}u,
        .triangles={{{",".join(str(i)+"u" for i in triangles)}}},
    }};
    CupOpeningRasterGeometry geometry;
    uint32_t out[{4+vcount}];
    if (!v->eval || !f->eval || v->varying_count!={ninput}u || v->constant_count!={ccount}u ||
        f->varying_count!={vcount}u || f->constant_count!={pc}u) return 11;
    for (unsigned i=0;i<{n}u;++i)
        if (!v->eval(ia.vertices[i],constants,0,0,out) ||
            !equal(out,expected[i],{4+vcount}u)) return 12;
    if (!cup_opening_eval_blit_ia({p}u,&ia,constants,{ccount}u,&geometry) ||
        geometry.diagonal!={diagonal}u || geometry.varyings.count!={vcount}u) return 13;
    for (unsigned i=0;i<4u;++i)
        if (!equal(geometry.varyings.corners[i],corners[i],{vcount}u)) return 14;
    return 0;
}}
""")
    return "\n".join(code)


def verify(index,result,compiler=None):
    vs=[restore_plan(row["plan"]) for (row,) in index["vertex_plans"]]
    ps=[restore_plan(row["plan"]) for (row,) in index["pixel_plans"]]
    stages=[row for stage in index["passes"] for (row,) in [stage["progVertex"]]]
    links=index["io_links"]
    arch="-march=armv6k" if compiler else "-mcpu=mpcore"
    compiler=compiler or [sys.executable,"-m","ziglang","cc","-target","arm-freestanding-eabihf"]
    with TemporaryDirectory(prefix="cuphead-private-live-vertex-") as tmp:
        v,p=[Path(tmp)/("private_"+kind+".c") for kind in ("vs","ps")]
        v.write_bytes(emit_cpu_vertices(vs,ps,stages,links))
        p.write_bytes(emit_fragment_pack(ps))
        run_private_arm11(fixture_source(result),[*compiler,"-fno-fast-math","-ffp-contract=off","-Wno-error=unused-function"],
                          architecture=arch,extra_sources=(v,p,"cuphead_opening_quad_vertices.c"))


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("index",type=Path)
    args=parser.parse_args()
    phase="inputs"
    try:
        root=args.root.resolve(strict=True)
        index=load(args.index,REPORT_MAX)
        result=replay(index,load(root/"opening-draw-binding.private.json",4096),
                      load(root/"opening-ia-words.private.json",65536),
                      load(root/"opening-constant-buffers-private"/"constants.private.json",65536))
        phase="fullscreen_reference"
        need(fullscreen_quad(result["outputs"],result["triangles"]))
        phase="native"
        verify(index,result)
    except PlayerTemplateNativeError as error:
        phase={"private_player_arm11_compile_unavailable":"toolchain",
               "private_player_arm11_compile_failed":"compile",
               "private_player_arm11_invalid_elf":"elf"}.get(str(error),"execution")
        phase={11:"packed_abi",12:"vertex_words",13:"geometry",14:"corner_words"}.get(
            getattr(error,"fixture_exit",None),phase)
    except (OSError,ValueError,TypeError,IndexError,KeyError,ImportError):
        pass
    else:
        print(f"Original Windows DXGI opening ARM11 replay: phase=verified rows={len(result['vertices'])} "
              "arm11=true geometry=true gpu_comparison=false azahar=false")
        return 0
    print(f"Original Windows DXGI opening ARM11 replay: phase={phase}_unverified arm11=false azahar=false")
    return 1


if __name__=="__main__":
    raise SystemExit(main())
