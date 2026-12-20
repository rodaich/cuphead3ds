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


def fixture_c(vs_plans,ps_plans,stages,links,*,blur=False,pass0_arm=False):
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
    programs=list(zip(vs_plans,ps_plans,stages,links,strict=True))
    if pass0_arm:
        if not blur or len(programs)!=4:
            raise ValueError("opening_blur_native_fixture")
        programs=programs[:1]
    for n,(vs,ps,stage,link) in enumerate(programs+(programs[:2] if blur else [])):
        pass_index=n%len(programs)
        black=n>=len(programs)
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
            result=((0.0,0.0,0.0,1.0) if black else
                    (0.25+u*0.125,0.5+v*0.0625,0.75 if blur else (tex+sampler)/32.0,1.0))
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
        const CupOpeningFragmentPass *v=&cup_original_opening_cpu_vertices[{pass_index}];
        const CupOpeningFragmentPass *p=&cup_original_opening_fragments[{pass_index}];
        uint32_t dst[{len(v_expected)}],rgba[4];
        Reads sample={{sample_{n},{len(samples)}u,0}};
        if(v->varying_count!={len(vi_words)} || v->constant_count!={len(vc_words)} ||
           p->varying_count!={len(v_expected)-4} || p->constant_count!={len(pc_words)}) return {1+n};
        if(!v->eval(vi_{n},vc_{n},0,0,dst) || !words(dst,vw_{n},{len(v_expected)}u)) return {10+n};
        if(!p->eval(dst+4,pc_{n},sampling,&sample,rgba) || sample.at!=sample.count ||
           !{("approx" if blur and pass_index else "words")}(rgba,po_{n},4)) return {20+n};
    }}""")
    c.extend(["int main(void) {",*cases,"    return 0;","}"])
    source="\n".join(c)+"\n"
    if blur:
        source=source.replace('cuphead_opening_quad_vertices.h','cuphead_opening_blur_kernels.h')
        source=source.replace('cup_original_opening_cpu_vertices','cup_original_opening_blur_cpu_vertices')
        source=source.replace('cup_original_opening_fragments','cup_original_opening_blur_fragments')
    if blur and not pass0_arm:
        source=source.replace("int main(void)", """/* Only final log2/exp2 passes allow a tight FP32 rounding tolerance. */
static int approx(const uint32_t *a,const uint32_t *b,unsigned n)
{
    for (unsigned k=0;k<n;++k) {
        if ((a[k]>>31)!=(b[k]>>31)) return 0;
        const uint32_t delta=a[k]>b[k]?a[k]-b[k]:b[k]-a[k];
        if (delta>2) return 0;
    }
    return 1;
}
int main(void)""")
    return source


def verify(vs,ps,stages,links,compiler):
    from .cuphead_player_template_native import run_private_arm11
    with TemporaryDirectory(prefix="cuphead-opening-arm11-") as tmp:
        v,p=[Path(tmp)/("private_"+name+".c") for name in ("vs","ps")]
        v.write_bytes(emit_cpu_vertices(vs,ps,stages,links))
        p.write_bytes(emit_fragment_pack(ps))
        run_private_arm11(fixture_c(vs,ps,stages,links),
                          [*shlex.split(compiler),"-fno-fast-math","-ffp-contract=off"],
                          extra_sources=(v,p))


def verify_blur(vs,ps,stages,links,arm11=None):
    import subprocess
    from .cuphead_opening_blur_kernels import emit
    with TemporaryDirectory(prefix="cuphead-opening-blur-") as tmp:
        w=Path(tmp)
        v,p,fixture=(w/n for n in ("blur_vertex.c","blur_fragment.c","blur_fixture.c"))
        vertex,fragment=emit(vs,ps,stages,links)
        v.write_bytes(vertex)
        p.write_bytes(fragment)
        fixture.write_text(fixture_c(vs,ps,stages,links,blur=True),encoding="ascii")
        flags=["-std=c11","-O2","-Wall","-Wextra","-Werror","-ffp-contract=off","-fno-fast-math",
               "-I",str(Path(__file__).with_name("native"))]
        exe=w/"blur-check"
        subprocess.run(["cc",*flags,"-fsanitize=undefined","-fno-sanitize-recover=undefined",
                        v,p,fixture,"-lm","-o",exe],check=True,capture_output=True)
        subprocess.run([exe],check=True,capture_output=True)
        if arm11:
            from .cuphead_player_template_native import run_private_arm11
            # Bare CPU test has no libm. Prove pass 0's actual ARM kernels;
            # trapping symbols let the linker bind passes 1..3 without
            # simulating any log or exp operation in the ARM fixture.
            plain_arm=fixture_c(vs,ps,stages,links,blur=True,pass0_arm=True)+r"""
float log2f(float x) { (void)x; __builtin_trap(); }
float exp2f(float x) { (void)x; __builtin_trap(); }
"""
            run_private_arm11(plain_arm,[*shlex.split(arm11),"-ffp-contract=off","-fno-fast-math"],
                              extra_sources=(v,p))
            for part in (v,p):
                subprocess.run([*shlex.split(arm11),*flags,"-march=armv6k","-marm","-mfloat-abi=hard",
                                "-mfpu=vfp","-c",part,"-o",part.with_suffix(".o")],check=True,capture_output=True)
