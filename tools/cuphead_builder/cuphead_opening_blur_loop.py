"""Bounded lowering of the original BlurGamma seven-tap DXBC loop.

This is not general control-flow lowering. Validate the exact induction,
termination and register footprint before duplicating the original body.
Weights are read from the original immediate constant buffer.
"""
from .cuphead_opening_shader_registers import operand

# LOOP; IGE r2.y, r2.x, 7; BREAKC_NZ r2.y; sample; MAD accumulator;
# ADD UV; IADD r2.x, r2.x, 1; ENDLOOP. Nothing else may use r2.
BODY=(
 (48,0,()),
 (33,0,(0x100022,2,0x10000a,2,0x4001,7)),
 (3,128,(0x10001a,2)),
 (69,0,(0x1000f2,3,0x100ae6,0,0x107e46,0,0x106000,0)),
 (50,0,(0x1000f2,1,0x100e46,3,0x909c06,0x10000a,2,0x100e46,1)),
 (0,0,(0x1000c2,0,0x100ea6,0,0x101406,2)),
 (30,0,(0x100012,2,0x10000a,2,0x4001,1)),
 (22,0,()),
)
INIT=(54,0,(0x100012,2,0x4001,0))
OPERANDS={0:3,15:3,16:3,25:2,47:2,50:4,52:3,54:2,56:3,62:0}

def need(ok):
    if not ok:
        raise ValueError("opening_blur_loop_shape")


def signature(row):
    need(not row["extensions"])
    return row["opcode"],row["control"],tuple(row["arguments"])


def expand(program,routes):
    original=program["instructions"]
    target=[i for i,x in enumerate(original) if x["opcode"]==48]
    need(len(target)==1 and len(original)<=128)
    at=target[0]
    imm=original[0]
    need(at>=2 and imm["opcode"]==53 and imm["control"]==3 and not imm["extensions"] and
         len(imm["arguments"])==28 and signature(original[at-1])==INIT and
         tuple(map(signature,original[at:at+8]))==BODY)
    for i in (*original[1:at-1],*original[at+8:]):
        need(i["opcode"] not in (3,22,30,33,48,53))
        # Only the control slice and accumulator MAD may mention induction state.
        if i["opcode"] in OPERANDS:
            cursor=0
            for _ in range(OPERANDS[i["opcode"]]):
                parsed,cursor=operand(i["arguments"],cursor)
                need(parsed["kind"]!=9 and all(rep==0 for rep,_,_ in parsed["indices"]) and
                     not (parsed["kind"]==0 and parsed["indices"][0][1][0]==2))
            need(cursor==len(i["arguments"]))
        else:
            need(i["opcode"] in (88,89,90,98,101,104))
    need(len(routes["sites"])==1 and routes["sites"][0]["offset"]==original[at+3]["offset"] and
         routes["sites"][0]["route"] is not None)
    need(all(type(w) is int and 0<=w<=0xffffffff and (w&0x7f800000)!=0x7f800000
             for w in imm["arguments"]))
    result=list(original[1:at-1])
    sites=[]
    for k in range(7):
        offset=10000+k
        sample,mad,advance=original[at+3:at+6]
        # The immediate vector is selected by r2.x. Preserve its exact
        # swizzle (including the independent alpha lane) before inlining.
        a=mad["arguments"]
        weights=tuple(imm["arguments"][4*k+((a[4]>>(4+2*i))&3)] for i in range(4))
        result.extend(({**sample,"offset":offset},
                       {**mad,"arguments":(*a[:4],0x4002,*weights,*a[7:])},advance))
        sites.append({**routes["sites"][0],"offset":offset})
    result.extend(original[at+8:])
    return {**program,"instructions":result},{**routes,"sites":sites}
