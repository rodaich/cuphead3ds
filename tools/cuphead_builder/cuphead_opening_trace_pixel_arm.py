"""Prove original fragment arithmetic on ARM11 for captured draw inputs.

The sampler values are recorded from the calibrated reference evaluator;
this intentionally does not claim an ARM11 or PICA200 texture sampler proof.
"""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from .cuphead_opening_fragment_c import emit_fragment_pack
from .cuphead_opening_trace import need
from .cuphead_opening_trace_replay import restore_plan
from .cuphead_player_template_native import run_private_arm11


def fixture_source(p,constants,cases,exact):
    need(0<=p<3 and 0<len(cases)<=48 and 0<=exact<=len(cases) and len(constants)<=64)
    count=len(cases[0]["inputs"])
    samples=len(cases[0]["samples"])
    need(0<=count<=64 and 0<=samples<=32)
    def row(data):
        need(all(type(x) is int and 0<=x<=0xffffffff for x in data))
        return "{"+",".join(f"0x{x:08x}u" for x in data or [0])+"}"
    raw=[]
    for case in cases:
        need(len(case["inputs"])==count and len(case["samples"])==samples and len(case["words"])==4 and
             len(case["win"])==4 and case["prior_alpha"]==case["win"][3] and
             all(0<=x<=255 for x in case["win"]) and all(len(t)==9 for t in case["samples"]))
        samples_c="{"+",".join(row(r) for r in case["samples"] or [[0]])+"}"
        raw.append("{"+",".join([row(case["inputs"]),samples_c,row(case["words"]),
                                 row(case["win"]),str(case["prior_alpha"])+"u"])+"},")
    return f"""
#include "cuphead_opening_fragment.h"
typedef struct {{
    uint32_t input[{max(1,count)}], samples[{max(1,samples)}][9], result[4], reference[4], alpha;
}} Pixel;
static const Pixel pixels[]={{
{chr(10).join(raw)}
}};
static const uint32_t constants[]={row(constants)};
typedef struct {{ const Pixel *p; unsigned at; }} Input;
static uint32_t bits(float f) {{ union {{float f; uint32_t w;}} x={{.f=f}}; return x.w; }}
static unsigned code(uint32_t w) {{
    union {{float f; uint32_t w;}} x={{.w=w}};
    if (x.f<=0.f) return 0u;
    if (x.f>=1.f) return 255u;
    /* Float32 times an 8-bit integer is exact in double; ties go to even. */
    double scaled=(double)x.f*255.0;
    unsigned q=(unsigned)scaled;
    double frac=scaled-q;
    return q+(frac>0.5 || (frac==0.5 && (q&1u)));
}}
static int sample(void *ctx,uint32_t site,uint32_t tex,uint32_t sampler,float u,float v,uint32_t *out) {{
    Input *a=ctx;
    if (a->at=={samples}u) return 0;
    const uint32_t *r=a->p->samples[a->at++];
    if (r[0]!=site || r[1]!=tex || r[2]!=sampler || r[3]!=bits(u) || r[4]!=bits(v)) return 0;
    for (unsigned i=0;i<4;++i) out[i]=r[5+i];
    return 1;
}}
int main(void) {{
    const CupOpeningFragmentPass *f=&cup_original_opening_fragments[{p}];
    unsigned n_exact=0;
    if (!f->eval || f->varying_count!={count}u || f->constant_count!={len(constants)}u) return 1;
    for (unsigned i=0;i<sizeof pixels/sizeof pixels[0];++i) {{
        const Pixel *p=&pixels[i];
        uint32_t out[4];
        Input a={{p,0}};
        if (!f->eval(p->input,constants,sample,&a,out) || a.at!={samples}u) return 2;
        for (unsigned k=0;k<4;++k) if (out[k]!=p->result[k]) return 3;
        unsigned equal=1u;
        for (unsigned k=0;k<4;++k) {{
            unsigned v=k==3 ? p->alpha : code(out[k]), want=p->reference[k];
            if ((v>want ? v-want : want-v)>1u) return 4;
            if (v!=want) equal=0u;
        }}
        n_exact+=equal;
    }}
    return n_exact=={exact}u ? 0 : 5;
}}
"""


def verify(index,p,constants,cases,exact,compiler=None):
    plans=[restore_plan(row["plan"]) for (row,) in index["pixel_plans"]]
    arch="-march=armv6k" if compiler else "-mcpu=mpcore"
    compiler=compiler or [sys.executable,"-m","ziglang","cc","-target","arm-freestanding-eabihf"]
    with TemporaryDirectory(prefix="cuphead-private-live-fragment-") as tmp:
        source=Path(tmp)/"fragment.private.c"
        source.write_bytes(emit_fragment_pack(plans))
        run_private_arm11(fixture_source(p,constants,cases,exact),
                          [*compiler,"-fno-fast-math","-ffp-contract=off","-Wno-error=unused-function"],
                          architecture=arch,extra_sources=(source,))
