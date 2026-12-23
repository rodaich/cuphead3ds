"""Lower selected private CIL bodies to portable C. Output stays in private build."""
from pathlib import Path
import re,sys,math
import dnfile
from dncil.cil.body.reader import read_method_body_from_bytes

METHODS = {
    32279:"potato",12681:"shoot",32231:"tears",32189:"rings",32195:"carrots",
    31555:"jump",11777:"canPunch",31561:"punchSelect",31573:"punchAttack",
    31615:"move",31621:"timer",31627:"smash",
    15846:"props",15807:"input",15828:"walk",15812:"playerJump",15831:"fall",15820:"dash",15821:"dashEnd",15867:"dashing",15815:"parry",15816:"bounce",

}
PLAYER={'parry':'HandleParry','bounce':'OnParryComplete','props':'.ctor','input':'HandleInput','walk':'HandleWalking','playerJump':'HandleJumping','fall':'HandleFalling','dash':'HandleDash','dashEnd':'DashComplete','dashing':'get_IsDashing'}
BIN={'cgt':'>','add' :'+','sub':'-','div':'/','mul':'*','ceq':'==','clt':'<','rem':'%'}
CMP={'bge':'>=','bgt.un':'>','blt.un':'<','beq':'==','bne.un':'!=','bge.un':'>=','bgt':'>','blt':'<','ble.un':'<='}
def ident(x):
    return re.sub('[^a-zA-Z0-9_]', '_', x)

def compile_all(assembly,dest):
    pe=dnfile.dnPE(str(assembly),clr_lazy_load=True)
    t=pe.net.mdtables
    constants={}
    functions=[]
    def enum(prefix,k):
        key=prefix+ident(k)
        if key in constants and constants[key]!=k:raise ValueError('identifier collision')
        constants[key]=k
        return key
    for rid,name in METHODS.items():
        m=t.MethodDef.rows[rid-1]
        if str(m.Name)!={'shoot':'Shoot','canPunch':'inPunchPosition'}.get(name,PLAYER.get(name,'MoveNext')):
            raise ValueError('unsupported edition')
        body=read_method_body_from_bytes(pe.get_data(m.Rva,65536))
        code=body.instructions
        index={x.offset:j for j,x in enumerate(code)}
        depths={}; todo=[(code[0].offset,0)]
        lines={};labels=set()
        while todo:
            pc,depth=todo.pop()
            if pc in depths:
                if depths[pc]!=depth:raise ValueError((rid,pc,'inconsistent stack'))
                continue
            depths[pc]=depth
            j=index[pc];x=code[j];k=x.opcode.name;o=x.operand
            dst=[];fall=True;stmt=''
            def lower(n,expr=None):
                nonlocal depth
                depth-=n
                if depth<0:raise ValueError((rid,pc,'stack underflow'))
                if expr is None:return ''
                a=[f's[{depth+i}]' for i in range(n)]
                r=f's[{depth}]='+expr.format(*a)+';'
                depth+=1
                return r
            if k in ('ldnull','ldarg.0','ldsfld'):stmt=lower(0,'1' if k=='ldarg.0' else '0')
            elif k.startswith('ldc.'):
                v=o if o is not None else (-1 if k.endswith('.m1') else int(k[-1]))
                if not math.isfinite(v):raise ValueError('nonfinite')
                stmt=lower(0,repr(v))
            elif k=='ldstr':stmt=lower(0,enum('STR_',pe.net.user_strings.get(o.rid).value))
            elif k.startswith(('ldloc','stloc')):
                i=o.index if o is not None else int(k[-1])
                if not 0<=i<12:raise ValueError('local index')
                if k.startswith('ldloc'):stmt=lower(0,f'l[{i}]')
                else:lower(1);stmt=f'l[{i}]=s[{depth}];'
            elif k in ('ldfld','stfld','ldflda'):
                f=str(t.tables[o.table].rows[o.rid-1].Name)
                if name in PLAYER and f in ('direction','state','timer'):f+='_'+str(o.rid)
                fid=enum('F_',f)
                local=f.startswith(('<','$'))
                field=('c->v' if local else 'motor' if name in PLAYER else 'state')+'['+fid+']'
                if k=='ldflda':stmt=lower(1,fid)
                elif k=='stfld':lower(2);stmt=f'{field}=s[{depth+1}];'
                elif f in ('x','y','z'):stmt=lower(1,'component({0},'+fid+')')
                else:stmt=lower(1,field)
            elif k in ('call','callvirt','newobj'):
                target=t.tables[o.table].rows[o.rid-1]
                if o.table==43:target=target.Method.row
                sig=target.Signature.value
                if sig[0]&16:sig=bytes((sig[0]&~16,))+sig[2:]
                if sig[0] not in (0,32) or sig[1]>8:raise ValueError('unsupported signature')
                n=sig[1]+int(k!='newobj' and bool(sig[0]&32))
                ret=k=='newobj' or sig[2]!=1
                lower(n)
                call=f'bridge(c,M_{name},{enum("B_",str(target.Name))},s+{depth},{n})'
                stmt=lower(0,call) if ret else call+';'
            elif k in BIN:
                stmt=lower(2,'(int){0}%(int){1}' if k=='rem' else '{0}'+BIN[k]+'{1}')
            elif k=='dup':stmt=lower(1,'{0}')+lower(0,f's[{depth-1}]')
            elif k=='ldlen':stmt=lower(1,'arrayLength({0})')
            elif k=='ldelem.ref':stmt=lower(2,'element({0},{1})')
            elif k in ('stelem.i2','pop','initobj'):lower(3 if k=='stelem.i2' else 1)
            elif k in ('conv.r4','conv.i4','newarr','neg'):
                stmt=lower(1,{'conv.r4':'{0}','conv.i4':'(int){0}','newarr':'0','neg':'-{0}'}[k])
            elif k=='switch':
                lower(1);dst=o
                stmt=f'switch((int)s[{depth}]){{'+''.join(f'case {i}:goto L{p};' for i,p in enumerate(o))+'}'
            elif k.startswith('br') or k in CMP:
                dst=[o]
                if k in CMP:
                    lower(2);stmt=f'if(s[{depth}]{CMP[k]}s[{depth+1}])'
                elif k in ('br','br.s'):fall=False
                else:
                    if not k.startswith(('brtrue','brfalse')):raise ValueError(k)
                    lower(1);stmt='if('+('!' if 'false' in k else '')+f's[{depth}])'
                stmt+=f'goto L{o};'
            elif k=='ret':
                fall=False
                if depth!=int(name not in ('shoot','props','input','walk','playerJump','fall','dashEnd','parry','bounce')):raise ValueError((rid,pc,'return depth',depth))
                stmt='return (int)s[0];' if depth else 'return 0;'
            else:raise ValueError((rid,pc,k))
            if depth>24:raise ValueError('stack overflow')
            labels.update(dst)
            todo.extend((p,depth)for p in dst)
            if fall:todo.append((code[j+1].offset,depth))
            lines[pc]=stmt
        out=[f'static int run_{name}(Fiber*c){{float s[25]={{0}},l[12]={{0}};int budget=4096;(void)c;(void)l;(void)budget;']
        for pc,stmt in sorted(lines.items()):
            if pc in labels:out.append(f'L{pc}: if(--budget<=0){{fault=1;return 0;}}')
            out.append(stmt)
        functions.extend(out+['}'])
        print(name,len(lines),'reachable instructions')
    enums=['M_'+n for n in METHODS.values()]+list(constants)
    dest.write_text('enum {'+','.join(enums)+',FIELD_CAP};\n#include "bridge.h"\n'+'\n'.join(functions)+'\n')
if __name__=='__main__':compile_all(Path(sys.argv[1]),Path(sys.argv[2]))
