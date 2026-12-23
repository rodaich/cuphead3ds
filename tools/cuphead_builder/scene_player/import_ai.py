"""Extract regular difficulty data from the user's managed assembly."""
from pathlib import Path
import dnfile,sys,json,re,math
from dncil.cil.body.reader import read_method_body_from_bytes
d=dnfile.dnPE(sys.argv[1],clr_lazy_load=True)
t=d.net.mdtables
def method(index,name):
    ty=t.TypeDef.rows[index-1]
    assert str(ty.TypeName)=={676:'Slime',739:'Veggies'}[index]
    m,=[m.row for m in ty.MethodList if str(m.row.Name)==name]
    return read_method_body_from_bytes(d.get_data(m.Rva,65536)).instructions
def mode(i):
    il=method(i,'GetMode')
    a,b=[x.operand for x in il if x.opcode.name=='beq']
    vals=[];groups=[]
    for x in il:
        if not a<=x.offset<b:continue
        k=x.opcode.name;o=x.operand
        if k.startswith('ldc'):vals.append(round(o,5) if o!=None else int(k.split('.')[-1]))
        if k=='ldstr':vals.append(d.net.user_strings.get(o.rid).value)
        if k=='newobj':groups.append((o.rid,vals));vals=[]
    return groups
def select(g,token,n=0):
    return [v for k,v in g if k==token][n]
s=mode(676);v=mode(739)
a,b=select(s,2672,0)[-9:],select(s,2672,2)[-9:]
il=method(676,'CreateTimeline')
sw=next(x.operand for x in il if x.opcode.name=='switch')
hp,f1,f2=[round(x.operand,5) for x in il if sw[1]<=x.offset<sw[2] and x.opcode.name=='ldc.r4']
pot=select(v,2672)[-7:]+select(v,2120)
on=select(v,2672,1)
car=select(v,2672,4)
rain=select(v,2672,2)
patterns=[list(map(int,x.split(','))) for x in rain if isinstance(x,str)]
assert len(patterns)==7 and all(len(p)==11 for p in patterns)
def seq(i):
    return [dict(HJ=1,LJ=2,RJ=3,HL=4,**{'D.5':5})[x.strip()] for x in select(s,1936,i)[0].split(',')]+[0]
def emit(x):
    if isinstance(x,list):return '{'+','.join(map(emit,x))+'}'
    assert math.isfinite(x)
    return str(x)
out={'tearRange':rain[-2:],'tearTiming':rain[-5:-2],'firstPunchCount':[select(s,1936,i)[1] for i in range(2)],'slime': [hp,f1,f2],'jumps':[a,b],'orders':[seq(0),seq(1)],'punch':select(s,1937),'tomb':select(s,2672,5)+[select(s,1938,2)[0]],'offsets':list(map(int,select(s,1938,2)[1].split(','))),'pot':pot,'onion':on,'rain':patterns,'carrot':car+select(v,2672,5)+select(v,2672,6)}
with Path(sys.argv[2]).open('w') as f:
    for name,vs in out.items():
        dims={'jumps':'[9]','orders':'[24]','rain':'[11]'}.get(name,'')
        dtype='int' if name in ('rain','orders','offsets') else 'float'
        f.write('static const '+dtype+' '+name+'[]'+dims+'='+emit(vs)+';\n')
        print(name,len(vs))
