"""Lower exact Unity/DXBC texture routes and scalar fragment operations.

This is a reference path: actual samplers/derivatives and PICA TexEnv lowering
are separate. No unmapped texture or implicit render target is substituted.
"""
from .cuphead_opening_vertex_ir import PIXEL_ARITH, VERTEX_OPCODES, lower_stage, reference_fixture

PIXEL_OPCODES = VERTEX_OPCODES | PIXEL_ARITH.keys() | {69,88,90,98,99,100}


def unknown_pixel_opcodes(program):
    return tuple(sorted({row["opcode"] for row in program["instructions"]} - PIXEL_OPCODES))


def lower_pixel(program,routes):
    if routes is None or routes["sha256"] != program["shader_sha256"] or routes["entry"] != program["entry_index"]:
        raise ValueError("opening_pixel_identity")
    sites = {row["offset"]:row for row in routes["sites"]}
    if len(sites) != len(routes["sites"]):
        raise ValueError("opening_pixel_sample_route")
    return lower_stage(program,sites)


def pixel_fixture(plan):
    return reference_fixture(plan, lambda tex,sampler,u,v: (u,v,(tex+sampler)/32.0,1.0))
