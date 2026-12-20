"""Compile original fragment scalar IR to bounded ARM11-compatible native C."""
import re


def output_indices(plan):
    outputs=plan["outputs"]
    if set(outputs)!={0} or set(outputs[0]["lanes"])!={0,1,2,3}:
        raise ValueError("opening_fragment_native_shape")
    return [outputs[0]["lanes"][k] for k in range(4)]


def live_indices(plan, roots):
    need=set(roots)
    nodes=plan["nodes"]
    sites=plan["sample_sites"]
    for i in range(len(nodes)-1,-1,-1):
        if i not in need:
            continue
        op,*args=nodes[i]
        if op in ("input","constant","literal"):
            continue
        operands=sites[args[0]]["coordinates"] if op=="sample_channel" else args
        if not all(type(n) is int and 0<=n<i for n in operands):
            raise ValueError("opening_fragment_native_shape")
        need.update(operands)
    if not all(type(n) is int and 0<=n<len(nodes) for n in need):
        raise ValueError("opening_fragment_native_shape")
    return need


def varying_words(plan,live):
    return sorted({(a[0],0,a[1]) for i,(op,*a) in enumerate(plan["nodes"])
                   if i in live and op=="input"})


def emit_fragment_pack(plans, *, shader_digests=None):
    return emit_kernel_pack(plans,[output_indices(p) for p in plans] if all(plans) else (),
                            "cup_original_opening_fragments",shader_digests=shader_digests)


def emit_kernel_pack(plans, roots, symbol, *, shader_digests=None):
    def need(ok):
        if not ok:
            raise ValueError("opening_fragment_native_shape")
    size={"cup_original_opening_fragments":3,"cup_original_opening_cpu_vertices":3,
          "cup_original_opening_blur_fragments":4,"cup_original_opening_blur_cpu_vertices":4}.get(symbol)
    need(len(plans)==len(roots)==size and all(p is not None for p in plans))
    if shader_digests is not None:
        need(len(shader_digests)==size and
             all(isinstance(h,str) and re.fullmatch(r"[0-9a-f]{64}",h) and int(h,16)
                 for h in shader_digests))
    source = [r'''
#include "cuphead_opening_fragment.h"
#include <float.h>
#include <math.h>
_Static_assert(FLT_RADIX==2 && FLT_MANT_DIG==24 && sizeof(float)==4,"binary32 required");
typedef union {uint32_t w; float f;} Word;
static inline float fl(uint32_t n) { Word v={.w=n}; return v.f; }
static inline int normal(uint32_t n) {
    const uint32_t e=n&0x7f800000u;
    return e!=0x7f800000u && (e || !(n&0x007fffffu));
}
static inline int assign(uint32_t *o,float f) {
    Word v={.f=f};
    *o=v.w;
    return normal(v.w);
}
''']
    specs=[]
    for p,plan in enumerate(plans):
        nodes=plan["nodes"]
        sites=plan["sample_sites"]
        indices=roots[p]
        need(0<len(nodes)<=1024 and len(sites)<=32 and 4<=len(indices)<=68)
        live=live_indices(plan,indices)
        inputs=varying_words(plan,live)
        constants=sorted({tuple(args) for i,(op,*args) in enumerate(nodes)
                          if i in live and op=="constant"})
        uses_samples=any(nodes[i][0]=="sample_channel" for i in live)
        for label,keys in (("varyings",inputs),("constants",constants)):
            if keys:
                fields=",".join("{%du,%du,%du}"%key for key in keys)
                source.append(f"static const CupOpeningFragmentWord {label}_{p}[]={{{fields}}};")
        identity="0"
        if shader_digests is not None:
            identity=f"source_sha_{p}"
            values=",".join(f"0x{b:02x}" for b in bytes.fromhex(shader_digests[p]))
            source.append(f"static const uint8_t {identity}[32]={{{values}}};")
        specs.append(f"{{{'varyings_'+str(p) if inputs else '0'},"
                     f"{'constants_'+str(p) if constants else '0'},{len(inputs)},{len(constants)},p{p},{identity}}}")
        source.append(f"static int p{p}(const uint32_t *v,const uint32_t *c,"
                      "CupOpeningFragmentSample sample,void *ctx,uint32_t *rgba) {")
        source.append(f"    uint32_t n[{len(nodes)}];")
        source.append("    (void)v;(void)c;(void)sample;(void)ctx;")
        cond=["!rgba"]+["!"+name for name,active in (("v",inputs),("c",constants),("sample",uses_samples)) if active]
        source.append(f"    if ({' || '.join(cond)}) return 0;")
        sampled=set()
        for i,(op,*a) in enumerate(nodes):
            if i not in live:
                continue
            out=f"n[{i}]"
            if op in ("input","constant"):
                key=(a[0],0,a[1]) if op=="input" else tuple(a)
                data=inputs if op=="input" else constants
                table="v" if op=="input" else "c"
                source.append(f"    {out}={table}[{data.index(key)}];")
                source.append(f"    if (!normal({out})) return 0;")
                continue
            if op=="literal":
                source.append(f"    {out}=0x{a[0]:08x}u;")
                continue
            if op=="sample_channel":
                sid,ch=a
                s=sites[sid]
                u,v=s["coordinates"]
                need(0<=u<i and 0<=v<i and 0<=ch<4)
                if sid not in sampled:
                    sampled.add(sid)
                    source.append(f"    uint32_t t{sid}[4];")
                    source.append(f"    if (!normal(n[{u}]) || !normal(n[{v}]) || "
                                  f"!sample(ctx,{sid}u,{s['texture']}u,{s['sampler']}u,"
                                  f"fl(n[{u}]),fl(n[{v}]),t{sid})) return 0;")
                source.append(f"    {out}=t{sid}[{ch}];")
                source.append(f"    if (!normal({out})) return 0;")
                continue
            need(all(0<=x<i for x in a))
            raw=[f"n[{x}]" for x in a]
            if op in ("mov","movc","neg","abs"):
                expr = {"mov":lambda:raw[0], "movc":lambda:f"{raw[0]} ? {raw[1]} : {raw[2]}",
                        "neg":lambda:f"{raw[0]}^0x80000000u",
                        "abs":lambda:f"{raw[0]}&0x7fffffffu"}[op]()
                source.append(f"    {out}={expr};")
                continue
            args=[f"fl({x})" for x in raw]
            source.append(f"    if (!({' && '.join('normal('+x+')' for x in raw)})) return 0;")
            if op=="lt":
                source.append(f"    {out}={args[0]} < {args[1]} ? UINT32_MAX : 0u;")
                continue
            if op=="sat":
                expr=f"{args[0]} <= 0.f ? 0.f : ({args[0]} > 1.f ? 1.f : {args[0]})"
            elif op=="min":
                expr=f"{args[0]} <= {args[1]} ? {args[0]} : {args[1]}"
            elif op=="gamma":
                source.append(f"    if (!({args[1]}>0.f) || {args[0]}<0.f) return 0;")
                source.append(f"    if ({args[0]}==0.f) {out}=0u;")
                source.append(f"    else {{ uint32_t log_{i}, exp_{i};")
                source.append(f"      if (!assign(&log_{i},log2f({args[0]})) || "
                              f"!assign(&exp_{i},fl(log_{i})*{args[1]}) || "
                              f"fl(exp_{i}) < -126.f || fl(exp_{i}) > 127.f || "
                              f"!assign(&{out},exp2f(fl(exp_{i})))) return 0; }}")
                continue
            elif op in ("log2","exp2"):
                if op=="log2":
                    source.append(f"    if (!({args[0]}>0.f)) return 0;")
                else:
                    source.append(f"    if ({args[0]} < -126.f || {args[0]} > 127.f) return 0;")
                expr=f"{op}f({args[0]})"
            elif op in ("add","mul","div"):
                if op=="div":
                    source.append(f"    if ({args[1]}==0.f) return 0;")
                expr=(" "+{"add":"+","mul":"*","div":"/"}[op]+" ").join(args)
            elif op=="mad" or op in ("dp2","dp3","dp4"):
                k=1 if op=="mad" else int(op[2])
                if k>1:
                    source.append(f"    uint32_t m{i};")
                source.append(f"    if (!assign(&{out},{args[0]}*{args[k]})) return 0;")
                for j in range(1,k):
                    source.append(f"    if (!assign(&m{i},{args[j]}*{args[j+k]}) || "
                                  f"!assign(&{out},fl({out})+fl(m{i}))) return 0;")
                if op=="mad":
                    source.append(f"    if (!assign(&{out},fl({out})+{args[2]})) return 0;")
                continue
            else:
                need(False)
            source.append(f"    if (!assign(&{out},{expr})) return 0;")
        source.append("    if (!("+" && ".join(f"normal(n[{x}])" for x in indices)+")) return 0;")
        source.extend(f"    rgba[{k}]=n[{x}];" for k,x in enumerate(indices))
        source.extend(("    return 1;","}"))
    source.append(f"const CupOpeningFragmentPass {symbol}[{size}]={{"+",".join(specs)+"};")
    return ("\n".join(source)+"\n").encode("ascii")
