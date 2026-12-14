"""Private original VS→PS ARM11 execution with controlled, not live, inputs."""
from pathlib import Path
import shlex
from tempfile import TemporaryDirectory

from .cuphead_opening_fragment_c import emit_fragment_pack,live_indices,output_indices,varying_words
from .cuphead_opening_vertex_cpu import emit_cpu_vertices,vertex_roots
from .cuphead_opening_vertex_ir import evaluate_words,f32_bits,from_bits


def data_for(plan, live, inputs=None):
    layout=varying_words(plan,live)
    if inputs is None:
        inputs={}
        for s,_,l in layout:
            inputs.setdefault(s,{})[l]=(s+1)*(l+1)/8.0
    constants={}
    rows=sorted({tuple(a) for i,(op,*a) in enumerate(plan["nodes"]) if i in live and op=="constant"})
    for s,b,l in rows:
        constants.setdefault(s,{}).setdefault(b,{})[l]=((s+1)*(b+1)+l)/32.0
    return inputs,constants,[f32_bits(inputs[s][l]) for s,_,l in layout],[
        f32_bits(constants[s][b][l]) for s,b,l in rows]


def fixture_c(vs_plans,ps_plans,stages,links):
    c=[r'''
#include "cuphead_opening_quad_vertices.h"
typedef struct {uint32_t tex,sampler,u,v,rgba[4];} Sample;
typedef struct {const Sample *rows;uint32_t count,at;} Reads;
static uint32_t raw(float f) {union {float f;uint32_t w;} v={.f=f};return v.w;}
static int sampling(void *ctx,uint32_t site,uint32_t t,uint32_t s,
                    float u,float v,uint32_t rgba[4]) {
    Reads *r=ctx;
    (void)site;
    if (r->at>=r->count) return 0;
    const Sample *p=&r->rows[r->at++];
    if (p->tex!=t || p->sampler!=s || p->u!=raw(u) || p->v!=raw(v)) return 0;
    for (unsigned k=0;k<4;k++) rgba[k]=p->rgba[k];
    return 1;
}
static int words(const uint32_t *a,const uint32_t *b,unsigned n) {
    for (unsigned k=0;k<n;k++) if(a[k]!=b[k]) return 0;
    return 1;
}
''']
    cases=[]
    def array(name,data):
        c.append(f"static const uint32_t {name}[]={{"+
                 ",".join(f"0x{x:08x}u" for x in data or [0])+"};")
    for n,(vs,ps,stage,link) in enumerate(zip(vs_plans,ps_plans,stages,links,strict=True)):
        v_roots=vertex_roots(vs,ps,stage,link)
        v_live=live_indices(vs,v_roots)
        vi,vc,vi_words,vc_words=data_for(vs,v_live)
        values=evaluate_words(vs,vi,vc,live=v_live)
        v_expected=[values[i] for i in v_roots]
        roots=output_indices(ps)
        plive=live_indices(ps,roots)
        pi={}
        for i,(s,_,lane) in enumerate(varying_words(ps,plive)):
            pi.setdefault(s,{})[lane]=from_bits(v_expected[4+i])
        pi,pc,_,pc_words=data_for(ps,plive,pi)
        samples=[]
        def provider(tex,sampler,u,v):
            result=(0.25+u*0.125,0.5+v*0.0625,(tex+sampler)/32.0,1.0)
            samples.append((tex,sampler,f32_bits(u),f32_bits(v),tuple(map(f32_bits,result))))
            return result
        po=evaluate_words(ps,pi,pc,provider,plive)
        for name,data in (("vi",vi_words),("vc",vc_words),("vw",v_expected),
                          ("pc",pc_words),("po",[po[i] for i in roots])):
            array(f"{name}_{n}",data)
        c.append(f"static const Sample sample_{n}[]={{")
        if not samples:
            c.append("    {0},")
        for t,s,u,v,color in samples:
            c.append(f"    {{{t}u,{s}u,{u}u,{v}u,{{"+",".join(str(z)+"u" for z in color)+"}},")
        c.append("};")
        cases.append(f"""    {{
        const CupOpeningFragmentPass *v=&cup_original_opening_cpu_vertices[{n}];
        const CupOpeningFragmentPass *p=&cup_original_opening_fragments[{n}];
        uint32_t dst[{len(v_expected)}],rgba[4];
        Reads sample={{sample_{n},{len(samples)}u,0}};
        if(v->varying_count!={len(vi_words)} || v->constant_count!={len(vc_words)} ||
           p->varying_count!={len(v_expected)-4} || p->constant_count!={len(pc_words)}) return {1+n};
        if(!v->eval(vi_{n},vc_{n},0,0,dst) || !words(dst,vw_{n},{len(v_expected)}u)) return {10+n};
        if(!p->eval(dst+4,pc_{n},sampling,&sample,rgba) || sample.at!=sample.count ||
           !words(rgba,po_{n},4)) return {20+n};
    }}""")
    c.extend(["int main(void) {",*cases,"    return 0;","}"])
    return "\n".join(c)+"\n"


def verify(vs,ps,stages,links,compiler):
    from .cuphead_player_template_native import run_private_arm11
    with TemporaryDirectory(prefix="cuphead-opening-arm11-") as tmp:
        v,p=[Path(tmp)/("private_"+name+".c") for name in ("vs","ps")]
        v.write_bytes(emit_cpu_vertices(vs,ps,stages,links))
        p.write_bytes(emit_fragment_pack(ps))
        run_private_arm11(fixture_c(vs,ps,stages,links),
                          [*shlex.split(compiler),"-fno-fast-math","-ffp-contract=off"],
                          extra_sources=(v,p))
