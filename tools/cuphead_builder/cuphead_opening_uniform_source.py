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


def emit_material_source(keys, bindings):
    """Authorize only exact pass-local vertex bindings of original CIL writes."""
    from .cuphead_opening_shader_bindings import KINDS
    if bindings is None or len(keys) != len(KINDS) or len(bindings["passes"]) != 3:
        raise ValueError("opening_material_routes")
    out = ['#include "cuphead_opening_material.h"']
    catalog = []
    for i, (name, kind) in enumerate(zip(keys, KINDS, strict=True)):
        units = name.encode("utf-16-le")
        words = {"vector":4,"scalar":1,"texture":0}[kind]
        if not 0 < len(units) <= 512:
            raise ValueError("opening_material_routes")
        catalog.append(f"    {{key_{i},{len(units)//2}u,{words}u}},")
        out.append(f"static const uint16_t key_{i}[] = {{" +
                   ",".join(str(int.from_bytes(units[j:j+2],"little"))+"u"
                            for j in range(0,len(units),2)) + "};")
    out.extend(["const CupOpeningMaterialKey cup_original_opening_material_keys[7] = {",
                *catalog, "};"])
    specs = []
    for i,p in enumerate(bindings["passes"]):
        vertex = p["progVertex"]
        if len(vertex) != 1:
            raise ValueError("opening_material_routes")
        entries = []
        for j,name in enumerate(keys):
            b = vertex[0]["properties"].get(name)
            if not b or not b.get("buffer") or KINDS[j] == "texture":
                continue
            def esc(s):
                return '"' + ''.join(f"\\{v:03o}" for v in s.encode("utf-8")) + '"'
            entries.append(f"    {{{esc(b['buffer']['name'])},{esc(name)},{j}u,{b['dimension']}u}},")
        if entries:
            out.extend([f"static const CupOpeningMaterialBinding mat_{i}[] = {{", *entries, "};"])
        specs.append(f"    {{{'mat_'+str(i) if entries else '0'},{len(entries)}u}},")
    out.extend(["const CupOpeningMaterialPass cup_original_opening_material_passes[3] = {",
                *specs, "};"])
    return ("\n".join(out)+"\n").encode("ascii")
