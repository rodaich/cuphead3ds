"""Bounded managed call-closure metadata audit; no method bodies are exported."""
from collections import Counter, deque
from callback_dependency_audit import CALLS

def api_name(row):
    owner=getattr(getattr(row,"Class",None),"row",None)
    ns=str(getattr(owner,"TypeNamespace",""))
    name=str(getattr(owner,"TypeName",""))
    method=str(getattr(row,"Name",""))
    if not name or not method:
        return None
    if ns=="UnityEngine" or ns.startswith("UnityEngine.") or ns=="System" or ns.startswith("System."):
        return f"{ns}.{name}::{method}"
    return None

def analyze_closure(roots, get_body, get_member, limit=128):
    pending=deque(roots)
    seen=set()
    decoded=0
    counts=Counter()
    apis=Counter()
    while pending and len(seen)<limit:
        rid=pending.popleft()
        if rid in seen: continue
        seen.add(rid)
        try:
            body=get_body(rid)
        except Exception:
            counts["unreadable_method"]+=1
            continue
        if body is None:
            counts["no_body"]+=1
            continue
        decoded+=1
        for ins in body.instructions:
            if str(ins.opcode) not in CALLS: continue
            operand=ins.operand
            table=getattr(operand,"table",None)
            target=getattr(operand,"rid",None)
            if type(target) is not int or target<=0:
                counts["unresolved_call"]+=1
            elif table==6:
                counts["same_module_calls"]+=1
                if target not in seen: pending.append(target)
            elif table==10:
                counts["memberref_calls"]+=1
                try: name=api_name(get_member(target))
                except Exception: name=None
                if name: apis[name]+=1
                else: counts["other_memberref_calls"]+=1
            elif table==43:
                counts["generic_methodspec_calls"]+=1
            else:
                counts["unresolved_call"]+=1
    return {"methods_visited":len(seen),"methods_decoded":decoded,
            "limit_reached":any(x not in seen for x in pending),
            "call_counts":dict(counts),"public_api_calls":dict(sorted(apis.items()))}

def audit_closure(path,identity):
    import dnfile
    from dncil.cil.body.reader import read_method_body_from_bytes
    pe=dnfile.dnPE(str(path))
    try:
        tables=pe.net.mdtables
        matching=[x for x in tables.TypeDef.rows if str(x.TypeName)==identity.klass and str(x.TypeNamespace)==identity.namespace]
        if len(matching)!=1: raise ValueError("expected one type")
        method_rows=tables.MethodDef.rows
        indexed={id(x):i for i,x in enumerate(method_rows,1)}
        roots={str(ix.row.Name):indexed[id(ix.row)] for ix in matching[0].MethodList
               if ix.row is not None and str(ix.row.Name) in ("Awake","Start")}
        def get_body(rid):
            row=method_rows[rid-1]
            return read_method_body_from_bytes(pe.get_data(row.Rva,1024*1024)) if row.Rva else None
        def get_member(rid):
            return tables.MemberRef.rows[rid-1]
        return {name:analyze_closure([rid],get_body,get_member) for name,rid in roots.items()}
    finally:
        pe.close()
