"""Emit private named float-word routes for the PICA opening draw bridge."""


def emit_uniform_source(passes):
    def need(ok):
        if not ok:
            raise ValueError("opening_uniform_routes")

    def literal(name):
        need(isinstance(name, str) and 0 < len(name) <= 256 and "\0" not in name)
        # Fixed-width octal escapes preserve UTF-8 and cannot consume adjacent digits.
        return '"' + ''.join(f"\\{b:03o}" for b in name.encode("utf-8")) + '"'

    need(len(passes) == 3)
    out = ['#include "cuphead_opening_uniform_source.h"']
    specs = []
    for i, (uniforms, live, routes) in enumerate(passes):
        need(routes is not None and len(uniforms) <= 96 and
             {(b, v) for b, v, _ in live} == set(uniforms))
        rows = {}
        for r in routes:
            key = r["buffer_slot"], r["vector"], r["lane"]
            if key not in live:
                continue
            _, v, lane = key
            off = r["variable_offset"]
            need(key not in rows and 0 <= lane < 4 and
                 r["byte_offset"] == 16*v + 4*lane and
                 0 <= off <= min(r["byte_offset"], 65532) and off % 4 == 0)
            rows[key] = "{%s,%s,%du}" % (literal(r["buffer_name"]), literal(r["variable"]), off)
        need(rows.keys() == live)
        if uniforms:
            out.append(f"static const CupOpeningNamedRow named_{i}[] = {{")
            for b, v in uniforms:
                fields = ",".join(rows.get((b,v,l), "{0}") for l in range(4))
                out.append(f"    {{{b}u,{v}u,{{{fields}}}}},")
            out.append("};")
        specs.append(f"    {{{'named_'+str(i) if uniforms else '0'},{len(uniforms)}u}},")
    out.extend(["const CupOpeningNamedPass cup_original_opening_named[CUP_OPENING_VERTEX_PASSES] = {",
                *specs, "};"])
    return ("\n".join(out) + "\n").encode("ascii")
