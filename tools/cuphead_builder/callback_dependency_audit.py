"""Read managed lifecycle method dependency classes without exporting method bodies."""
from collections import Counter
from managed_script_index import LIFECYCLE

CALLS={"call","callvirt","calli","newobj","jmp","ldftn","ldvirtftn"}
FIELDS={"ldfld","stfld","ldflda","ldsfld","stsfld","ldsflda"}

def summarize_body(body):
    ops=[str(ins.opcode) for ins in body.instructions]
    counts=Counter()
    for ins,op in zip(body.instructions,ops):
        if op in CALLS:
            counts["calls"]+=1
            table=getattr(ins.operand,"table",None)
            if table==0x0a: counts["memberref_calls"]+=1
            if table==0x06: counts["methoddef_calls"]+=1
            if table==0x2b: counts["methodspec_calls"]+=1
        if op in FIELDS: counts["field_accesses"]+=1
        if op=="ldstr": counts["string_loads"]+=1
        if op.startswith(("br","beq","bne","bgt","bge","blt","ble")) or op=="switch":
            counts["branches"]+=1
        if op in ("newobj","newarr","box"): counts["allocations"]+=1
    counts["exception_handlers"]=len(body.exception_handlers)
    counts["instructions"]=len(ops)
    result=dict(counts)
    # Only a no-op body qualifies without a verified receiver/runtime layout.
    result["isolated_execution_eligible"]=bool(ops) and ops[-1]=="ret" and set(ops)<= {"nop","ret"} and not body.exception_handlers
    return result

def audit_lifecycle(path,identity):
    import dnfile
    from dncil.cil.body.reader import read_method_body_from_bytes
    pe=dnfile.dnPE(str(path))
    try:
        rows=pe.net.mdtables.TypeDef.rows
        matches=[row for row in rows if str(row.TypeName)==identity.klass and str(row.TypeNamespace)==identity.namespace]
        if len(matches)!=1: raise ValueError("managed type lookup ambiguous")
        results={}
        for idx in matches[0].MethodList:
            row=idx.row
            name=str(row.Name) if row is not None else ""
            if name not in LIFECYCLE: continue
            if name in results:
                results[name]={"status":"overloaded"}; continue
            if not row.Rva:
                results[name]={"status":"no_cil_body"}; continue
            try:
                body=read_method_body_from_bytes(pe.get_data(row.Rva,1024*1024))
                results[name]={"status":"decoded",**summarize_body(body)}
                if bytes(row.Signature.value)!=b"\x20\x00\x01":
                    results[name]["isolated_execution_eligible"]=False
            except Exception as exc:
                results[name]={"status":"decode_failed","error_type":type(exc).__name__}
        return results
    finally:
        pe.close()
