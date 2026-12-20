"""Compile the original finite Level-to-scene-name CIL decision graph."""
from dataclasses import dataclass
from hashlib import sha256

from .cuphead_collision_layout import blob, identity, rows, table_name, type_name
from .cuphead_original_scene_handoff import GAME, METHODS, body, checked_method, literal_i4, row, token
from .cuphead_opening_time_observation import GAME_SHA
from .cuphead_player_template_native import run_private_arm11

ENTRY=0x06000005
MASK=0xffffffff
EMPTY_FIELD=0x0a00000e


def need(condition):
    if not condition:
        raise ValueError("original_level_scene_lookup_unverified")


@dataclass(frozen=True)
class Lookup:
    entries: tuple
    default: tuple


def solve(code):
    """Partition all uint32 inputs at the keys of affine equality/switch tests.

    Track a single affine selector (level+constant) modulo 2**32. Every
    conditional creates only singleton exceptions to the same default path.
    Reject cycles, unknown opcodes, or a conflicting affine stack at a join.
    """
    def get(pc):
        need(pc in code)
        return code[pc]
    def step(pc,stack):
        op,arg,nxt=get(pc)
        if op=="arg":
            return ((nxt,stack+((1,0),)),),()
        if op=="const":
            need(type(arg) is int)
            return ((nxt,stack+((0,arg&MASK),)),),()
        if op=="sub":
            need(len(stack)==2 and stack[0][0]==1 and stack[1][0]==0)
            return ((nxt,((1,(stack[0][1]-stack[1][1])&MASK),)),),()
        if op=="eq":
            need(len(stack)==2 and stack[0][0]==1 and stack[1][0]==0)
            return ((arg,()),(nxt,())),(((stack[1][1]-stack[0][1])&MASK,arg),)
        if op=="switch":
            need(len(stack)==1 and stack[0][0]==1 and 0<len(arg)<=1024)
            return tuple((dest,()) for dest in (*arg,nxt)),tuple(
                ((i-stack[0][1])&MASK,dest) for i,dest in enumerate(arg))
        if op=="br":
            need(not stack)
            return ((arg,()),),()
        need(op=="return" and not stack and isinstance(arg,tuple))
        return (),()

    starts={}
    transitions={}
    keys=set()
    pending=[(min(code),())]
    while pending:
        pc,stack=pending.pop()
        if pc in starts:
            need(starts[pc]==stack)
            continue
        starts[pc]=stack
        edges,conditions=step(pc,stack)
        need(all(dst>pc for dst,_ in edges))
        transitions[pc]=(edges,dict(conditions))
        keys.update(k for k,_ in conditions)
        pending.extend(edges)
    need(len(starts)==len(code))

    def evaluate(value):
        pc=min(code)
        while True:
            edges,branches=transitions[pc]
            if not edges:
                return code[pc][1]
            pc=branches.get(value,edges[-1][0])

    default=evaluate(None)  # None cannot equal a uint32 branch selector.
    return Lookup(tuple((v,evaluate(v)) for v in sorted(keys)),default)


def prove_empty_string(md,tables):
    field=row(tables,"MemberRef",EMPTY_FIELD)
    ref=field.Class
    need(table_name(ref)=="TypeRef" and type_name(ref.row)=="System.String"
         and str(field.Name)=="Empty" and blob(field.Signature)==b"\x06\x0e")
    scope=ref.row.ResolutionScope
    need(table_name(scope)=="AssemblyRef")
    target=identity(scope.row)
    path=md.directory/"mscorlib.dll"
    need(target[0]=="mscorlib" and target[-1]==bytes.fromhex("b77a5c561934e089")
         and path.is_file() and not path.is_symlink())
    linked=md.load(path).net.mdtables
    assemblies=rows(linked,"Assembly")
    need(len(assemblies)==1 and identity(assemblies[0])==target)
    strings=[t for t in rows(linked,"TypeDef") if type_name(t)=="System.String"]
    need(len(strings)==1)
    matches=[f.row for f in strings[0].FieldList if str(f.row.Name)=="Empty"]
    need(len(matches)==1 and matches[0].Flags.fdStatic and matches[0].Flags.fdInitOnly
         and blob(matches[0].Signature)==b"\x06\x0e")



def prove(md,record,game_sha):
    need(game_sha==GAME_SHA)
    pe=md.game
    tables=pe.net.mdtables
    owner,typ,name,sig,loc,digest=METHODS[ENTRY]
    method=checked_method(tables,owner,ENTRY,typ,name,sig,True)
    ins=body(pe,record,method,GAME,name,sig,loc)
    need(sha256(b"".join(i.get_bytes() for i in ins)).hexdigest()==digest)
    prove_empty_string(md,tables)

    code={}
    skip=False
    for n,i in enumerate(ins):
        if skip:
            skip=False
            continue
        op=i.opcode.name
        nxt=ins[n+1].offset if n+1<len(ins) else None
        arg=i.operand
        if op in ("ldstr","ldsfld"):
            need(nxt is not None and ins[n+1].opcode.name=="ret")
            if op=="ldstr":
                rid=token(i)
                need(rid is not None and rid>>24==0x70)
                name=pe.net.user_strings.get(rid&0xffffff).value
                need(type(name) is str and 0<len(name)<=255 and name.isascii()
                     and all(c.isalnum() or c=="_" for c in name))
                arg=tuple(map(ord,name))
            else:
                need(token(i)==EMPTY_FIELD)
                arg=()
            op="return"
            skip=True
        elif op.startswith("ldc.i4"):
            op,arg="const",literal_i4(i)
        else:
            op={"ldarg.0":"arg","sub":"sub","beq":"eq","switch":"switch","br":"br"}.get(op)
            need(op is not None)
        code[i.offset]=(op,arg,nxt)
    result=solve(code)
    need(not result.default)
    return result


def emit(lookup):
    unique=dict.fromkeys(units for _,units in lookup.entries if units)
    symbols={u:f"cup_level_scene_{i}" for i,u in enumerate(unique)}
    lines=['#include "cuphead_managed_string.h"']
    for u,s in symbols.items():
        lines.append(f"static const uint16_t {s}[]={{ {','.join(map(str,u))} }};")
    lines.extend(("unsigned char *cup_aot_06000005(uint32_t level)","{","    switch(level) {"))
    for k,u in lookup.entries:
        s=symbols.get(u)
        lines.append(f"    case UINT32_C({k}): return cup_rt_intern_string({s or '0'},{len(u)}u);")
    need(not lookup.default)
    return "\n".join([*lines,"    default: return cup_rt_intern_string(0,0);","    }","}",""])


def verify_arm11(source,lookup,compiler):
    names={k:units for k,units in lookup.entries}
    keys=set(names)|{0,0xffffffff,0x80000000}
    for k in names:
        keys.update(((k-1)&MASK,(k+1)&MASK))
    groups=tuple(dict.fromkeys(names.values()))
    rows=["{"+f"UINT32_C({k}),"+str(groups.index(names[k])+1 if k in names else 0)+"}" for k in sorted(keys)]
    definitions=[f"static const uint16_t name_{i}[]={{ {','.join(map(str,u)) or '0'} }};"
                 for i,u in enumerate(groups)]
    defs="\n".join(definitions)
    catalog=",".join(f"{{name_{i},{len(u)}u}}" for i,u in enumerate(groups))
    run_private_arm11(source+r"""
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char arena[32768];
@definitions@
static const struct { const uint16_t *words; uint32_t len; } catalog[]={{0,0},@catalog@};
static const struct { uint32_t key, index; } cases[]={@cases@};
int main(void) {
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    for (unsigned i=0;i<sizeof cases/sizeof cases[0];++i) {
        unsigned j=cases[i].index;
        uint32_t len;
        unsigned char *value=cup_aot_06000005(cases[i].key);
        if (!value || value!=cup_aot_06000005(cases[i].key)
            || !cup_rt_string_length(value,&len) || len!=catalog[j].len) return 2;
        for (uint32_t k=0;k<len;++k) {
            uint16_t word;
            if (!cup_rt_string_char_at(value,k,&word) || word!=catalog[j].words[k]) return 3;
        }
    }
    return 0;
}
""".replace("@definitions@",defs).replace("@catalog@",catalog).replace("@cases@",",".join(rows)),
        compiler,extra_sources=("cuphead_managed_string.c",))
