"""Lower the original four-argument SceneLoader.LoadLevel to ARM11 C.

Only this authenticated, straight-line CIL method is supported. Its three
original callees remain real link imports, not a scene request or fallback.
"""
from hashlib import sha256

from .cuphead_original_scene_handoff import GAME, METHODS, body, checked_method, token
from .cuphead_player_template_native import run_private_arm11

ENTRY=0x06004426
ROOT_ARGS=("u32","u32","u32","ref")
CALLS={
    0x0600441c:(0x02000afc,"SceneLoader","set_CurrentLevel","000101118bb8",("u32",),None),
    0x06000005:(*METHODS[0x06000005][:4],("u32",),"ref"),
    0x06004424:(*METHODS[0x06004424][:4],("ref","u32","u32","u32","ref"),None),
}
SHAPE=(("ldarg.0",None),("call",0x0600441c),("ldarg.0",None),
       ("call",0x06000005),("ldarg.1",None),("ldc.i4.0",None),
       ("ldarg.2",None),("ldarg.3",None),("call",0x06004424),("ret",None))


def need(condition):
    if not condition:
        raise ValueError("original_scene_load_level_unverified")


def prove(md,record):
    pe=md.game
    tables=pe.net.mdtables
    owner,typ,name,sig,loc,digest=METHODS[ENTRY]
    row=checked_method(tables,owner,ENTRY,typ,name,sig,True)
    decoded=body(pe,record,row,GAME,name,sig,loc)
    need(sha256(b"".join(i.get_bytes() for i in decoded)).hexdigest()==digest)
    for mid,(owner,typ,name,sig,_,_) in CALLS.items():
        checked_method(tables,owner,mid,typ,name,sig,True)
    stream=tuple((i.opcode.name,token(i) if i.opcode.name=="call" else i.operand)
                 for i in decoded)
    need(stream==SHAPE)
    return stream


def emit(stream):
    need(stream==SHAPE)
    def ctype(t):
        return {"u32":"uint32_t","ref":"unsigned char *","void":"void"}[t]
    def export(t):
        return f"cup_aot_{t:08x}"
    lines=['#include <stdint.h>']
    for callee,(*_,args,result) in CALLS.items():
        params=", ".join(ctype(t) for t in args)
        lines.append(f"extern {ctype(result or 'void')} {export(callee)}({params});")
    args=", ".join(f"{ctype(t)} a{i}" for i,t in enumerate(ROOT_ARGS))
    lines.extend((f"void {export(ENTRY)}({args})","{"))
    stack=[]
    for n,(op,arg) in enumerate(stream):
        if op.startswith("ldarg."):
            index=int(op[-1])
            stack.append((ROOT_ARGS[index],f"a{index}"))
        elif op=="ldc.i4.0":
            stack.append(("u32","UINT32_C(0)"))
        elif op=="call":
            *_,arg_types,result=CALLS[arg]
            values=stack[-len(arg_types):]
            need(tuple(t for t,_ in values)==arg_types)
            del stack[-len(arg_types):]
            call=f"{export(arg)}({', '.join(v for _,v in values)})"
            if result:
                lines.append(f"    {ctype(result)} v{n} = {call};")
                stack.append((result,f"v{n}"))
            else:
                lines.append(f"    {call};")
        else:
            need(op=="ret" and not stack and n==len(stream)-1)
            lines.append("    return;")
    return "\n".join([*lines,"}",""])


def verify_arm11(source,compiler):
    run_private_arm11(source+r"""
static unsigned phase,error;
static unsigned char name,callback;
void cup_aot_0600441c(uint32_t level) {
    error |= phase!=0 || level!=UINT32_C(0xf123acba);
    phase=1;
}
unsigned char *cup_aot_06000005(uint32_t level) {
    error |= phase!=1 || level!=UINT32_C(0xf123acba);
    phase=2;
    return &name;
}
void cup_aot_06004424(unsigned char *s,uint32_t x,uint32_t zero,
                      uint32_t y,unsigned char *cb) {
    error |= phase!=2 || s!=&name || x!=4 || zero!=0 || y!=7 || cb!=&callback;
    phase=3;
}
int main(void) {
    cup_aot_06004426(UINT32_C(0xf123acba),4,7,&callback);
    return error || phase!=3;
}
""",compiler)
