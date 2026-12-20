"""Privately lower the original four BlurGamma Blit programs, distinct from grain."""
from .cuphead_opening_dxbc import variant_map
from .cuphead_opening_blur_loop import expand
from .cuphead_opening_fragment_c import emit_kernel_pack, output_indices, live_indices
from .cuphead_opening_pixel_ir import lower_pixel
from .cuphead_opening_shader_io import opening_links
from .cuphead_opening_shader_registers import opening_registers
from .cuphead_opening_texture_routes import opening_texture_routes
from .cuphead_opening_vertex_cpu import vertex_roots
from .cuphead_opening_vertex_ir import lower_vertex,reference_fixture


def lower(tree,decompress):
    passes=variant_map(tree,decompress,pass_count=4)
    registers=opening_registers(passes)
    routes=opening_texture_routes(tree,passes,registers,pass_count=4)
    return lower_bound(passes,routes)


def lower_bound(passes,routes):
    if not len(passes)==len(routes)==4:
        raise ValueError("opening_blur_kernel_pass_count")
    links=opening_links(passes)
    vertices=[p["progVertex"][0] for p in passes]
    fragments=[p["progFragment"][0] for p in passes]
    vertex_plans=[lower_vertex(s) for s in vertices]
    fragment_plans=[gamma_domains(lower_pixel(*expand(s,r["progFragment"][0])))
                    for s,r in zip(fragments,routes,strict=True)]
    for n,(v,p) in enumerate(zip(vertex_plans,fragment_plans,strict=True)):
        reference_fixture(v)
        live=live_indices(p,output_indices(p))
        reference_fixture(p,lambda tex,sampler,u,v: (0.25,0.5,0.75,1.0),live=live)
        # The two color-matrix passes can produce negative log inputs for
        # fixture black; do not claim NaN render-target conversion support.
        if n<2:
            reference_fixture(p,lambda tex,sampler,u,v: (0.0,0.0,0.0,1.0),live=live)
    return passes,routes,vertex_plans,fragment_plans,vertices,links


def gamma_domains(plan):
    # Resolve only the original log2 -> multiplication -> exp2 idiom.
    # The scoped inline node still rounds all three operations independently,
    # and handles exact zero with a positive exponent without leaking -Inf.
    # SM4 LOG/EXP zero and infinity semantics: Microsoft Learn
    # /windows/win32/direct3dhlsl/log--sm4---asm- and exp--sm4---asm-.
    nodes=list(plan["nodes"])
    def unwrap(i):
        while nodes[i][0]=="mov":
            i=nodes[i][1]
        return nodes[i]
    for i,(op,*args) in enumerate(nodes):
        if op!="exp2":
            continue
        prod=unwrap(args[0])
        if prod[0]!="mul":
            raise ValueError("opening_blur_gamma_chain")
        a,b=prod[1:]
        aa,bb=unwrap(a),unwrap(b)
        if aa[0]=="log2" and bb[0]!="log2":
            nodes[i]=("gamma",aa[1],b)
        elif bb[0]=="log2" and aa[0]!="log2":
            nodes[i]=("gamma",bb[1],a)
        else:
            raise ValueError("opening_blur_gamma_chain")
    bound={**plan,"nodes":nodes}
    if any(nodes[i][0] in ("exp2","log2") for i in live_indices(bound,output_indices(bound))):
        raise ValueError("opening_blur_gamma_escape")
    return bound


def emit(vs,ps,stages,links):
    if not len(vs)==len(ps)==len(stages)==len(links)==4:
        raise ValueError("opening_blur_kernel_pass_count")
    vert=emit_kernel_pack(vs,[vertex_roots(v,p,s,l) for v,p,s,l in zip(vs,ps,stages,links,strict=True)],
        "cup_original_opening_blur_cpu_vertices", shader_digests=[s["shader_sha256"] for s in stages])
    frag=emit_kernel_pack(ps,[output_indices(p) for p in ps],
        "cup_original_opening_blur_fragments", shader_digests=[l["pixel_sha256"] for l in links])
    return vert,frag
