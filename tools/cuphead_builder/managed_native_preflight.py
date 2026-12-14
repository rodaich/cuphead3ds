"""Feed local managed metadata into the generic AOT backend, without exporting code.

The probe never supplies fabricated object layouts, runtime adapters, or native
implementations. It reports only aggregate status/categories; even successful
translation is not evidence of a linked or executing application.
"""
import cuphead_arm11_aot as aot
import re
from pathlib import Path
from managed_native_layout import derive_direct_class_layouts

TABLES={1:"TypeRef",2:"TypeDef",4:"Field",6:"MethodDef",10:"MemberRef",
        17:"StandAloneSig",27:"TypeSpec",43:"MethodSpec",112:"UserString"}
ALLOWED={"UnityEngine.GameObject","UnityEngine.Vector2","UnityEngine.Transform",
         "UnityEngine.Collider2D","UnityEngine.BoxCollider2D","UnityEngine.Coroutine",
         "System.Collections.IEnumerator","System.IDisposable","System.String"}

def full_name(row):
    ns=str(getattr(row,"TypeNamespace",""))
    name=str(getattr(row,"TypeName",""))
    return f"{ns}.{name}" if ns else name

def blob_hex(value):
    raw=getattr(value,"value",value)
    return bytes(raw).hex() if isinstance(raw,(bytes,bytearray)) else ""

def classify(exc):
    msg=str(exc).lower()
    for key, terms in (
        ("object_layout",("object layout","object size","runtime binding","field identity","constructor factory","field is outside","verified constructor","newobj","factory")),
        ("reference_abi",("runtime write barrier","unbound class","reference abi","unbound local","reference type","bound typeref","unbound declaring")),
        ("external_call",("same-module methoddef","same-module","unity external","external method","memberref")),
        ("method_metadata",("unresolved methoddef","declaring typedef","method owner","method body was not decoded")),
        ("unsupported_opcode",("unsupported opcode","unsupported instruction","opcode not implemented")),
        ("control_flow",("branch","evaluation stack","uninitialized","exception handler")),
        ("signature",("signature","parameter","enum binding","value-type")),
    ):
        if any(term in msg for term in terms): return key
    return "other_backend_constraint"

def public_reference_details(exc,records):
    message=str(exc)
    matched=[]
    for tok in sorted(set(re.findall(r"0x01[0-9a-fA-F]{6}",message))):
        row=records.row(1,int(tok,16)&0xffffff)
        name=full_name(row) if row is not None else ""
        if name.startswith(("System.","UnityEngine.")):
            matched.append({"type":name,"registered":tok.lower() in records.externals})
    patterns=(
        ("audited resource reference type","unproven_resource_type"),
        ("unbound class signature","unbound_class_signature"),
        ("unbound local reference type","unbound_local_reference"),
        ("unverified coroutine reference ABI","coroutine_signature"),
        ("unverified GameObject reference ABI","game_object_signature"),
        ("unbound referenced class TypeDef","unbound_field_reference"),
        ("unverified external reference type","external_allowlist"),
        ("unsupported external reference","unsupported_external_reference"),
        ("unsupported external isinst","external_type_test"),
        ("evaluation stack type mismatch","stack_type_mismatch"),
        ("incorrect stack height at return","return_stack_height"),
    )
    detail=next((tag for phrase,tag in patterns if phrase.lower() in message.lower()),"other")
    result={"detail":detail}
    opcode=re.search(r"IL_[0-9a-fA-F]+ ([a-z0-9._]+):",message)
    if opcode: result["blocking_opcode"]=opcode.group(1)
    if matched: result["public_type_references"]=matched
    return result

def constructor_layout_details(exc,records,sizes):
    """Report only structural aggregates for a blocked constructor."""
    match=re.search(r"0x(06[0-9a-fA-F]{6}).*?IL_([0-9a-fA-F]+) newobj:",str(exc))
    if not match: return {}
    record=records.get(int(match.group(1),16),{})
    offset=int(match.group(2),16)
    args=[x.get("operand") for x in record.get("instructions",[]) if x["offset"]==offset]
    if len(args)!=1 or not isinstance(args[0],dict): return {}
    arg=args[0]
    result={"operand_table":arg.get("table","unknown")}
    owner=records.owner.get(arg.get("rid")) if arg.get("table")=="MethodDef" else None
    if owner:
        token=owner[0]
        row=records.row(2,int(token,16)&0xffffff)
        if row is not None:
            parent=getattr(getattr(row,"Extends",None),"row",None)
            scope=getattr(getattr(parent,"ResolutionScope",None),"row",None)
            markers={}
            for ix in row.FieldList:
                f=ix.row
                if f is None or f.Flags.fdStatic: continue
                sig=blob_hex(f.Signature)
                key="0x"+sig[2:4] if len(sig)>=4 else "unknown"
                markers[key]=markers.get(key,0)+1
            result.update(layout_planned=token in sizes,
                          field_type_markers=markers,
                          direct_system_object=full_name(parent)=="System.Object",
                          base_scope_is_mscorlib=str(getattr(scope,"Name",""))=="mscorlib",
                          abstract=bool(row.Flags.tdAbstract),
                          interface=bool(row.Flags.tdInterface))
    return {"constructor_layout":result}

def blocked_operand_details(exc,records,fields):
    """Restrict diagnostics to structural metadata and public framework APIs."""
    match=re.search(r"0x(06[0-9a-fA-F]{6}).*?IL_([0-9a-fA-F]+) (callvirt|call|stfld|ldfld):",str(exc))
    if not match: return {}
    record=records.get(int(match.group(1),16),{})
    offset=int(match.group(2),16)
    args=[x.get("operand") for x in record.get("instructions",[]) if x["offset"]==offset]
    if len(args)!=1 or not isinstance(args[0],dict): return {}
    arg=args[0]
    result={"table":arg.get("table","unknown")}
    if arg.get("table") in ("MemberRef","MethodSpec"):
        symbol=arg.get("declaring_symbol",arg.get("symbol",""))
        assembly=arg.get("scope_assembly","")
        if symbol.startswith(("System.","UnityEngine.")) and (assembly in ("mscorlib","System","System.Core") or assembly.startswith("UnityEngine")):
            result.update(public_api=symbol,public_assembly=assembly,signature_hex=arg.get("signature_hex",""))
    if arg.get("table")=="Field":
        rid=arg.get("rid")
        if type(rid) is int:
            token=f"0x{0x04000000|rid:08x}"
            row=records.row(4,rid)
            sig=blob_hex(row.Signature) if row is not None else ""
            result.update(layout_bound=token in fields,field_type_marker="0x"+sig[2:4] if len(sig)>=4 else "unknown")
    return {"blocked_operand":result}

class Records:
    def __init__(self,pe,read_body):
        self.pe=pe
        self.tables=pe.net.mdtables
        self.read_body=read_body
        self.method_rows=self.tables.MethodDef.rows
        self.types=self.tables.TypeDef.rows
        self.owner={}
        self.method_ids={id(r):i for i,r in enumerate(self.method_rows,1)}
        self.field_owner={}
        self.field_ids={id(r):i for i,r in enumerate(getattr(self.tables.Field,"rows",()),1)}
        self.refs={}
        self.externals={}
        self.cache={}
        for i,row in enumerate(self.types,1):
            token=f"0x{0x02000000|i:08x}"
            self.refs[token]=full_name(row)
            for idx in row.MethodList:
                if idx.row is not None and id(idx.row) in self.method_ids:
                    self.owner[self.method_ids[id(idx.row)]]=(token,full_name(row))
            for idx in row.FieldList:
                if idx.row is not None and id(idx.row) in self.field_ids:
                    self.field_owner[self.field_ids[id(idx.row)]]=(token,full_name(row))
        for i,row in enumerate(self.tables.TypeRef.rows,1):
            name=full_name(row)
            if name in ALLOWED:
                token=f"0x{0x01000000|i:08x}"
                self.externals[token]=name
                if name != "UnityEngine.Vector2":
                    self.refs[token]=name
        if "System.String" not in self.refs.values():
            intrinsic="0x02fffffa"
            if intrinsic in self.refs: raise ValueError("intrinsic tag collision")
            self.refs[intrinsic]="System.String"
    @staticmethod
    def member_reference(row):
        owner=getattr(getattr(row,"Class",None),"row",None)
        if owner is None: return {}
        rec={"symbol":full_name(owner)+"::"+str(row.Name),"signature_hex":blob_hex(row.Signature)}
        scope=getattr(getattr(owner,"ResolutionScope",None),"row",None)
        if scope is not None:
            rec["scope_assembly"]=str(getattr(scope,"Name",""))
            rec["scope_public_key_token"]=blob_hex(getattr(scope,"PublicKey",None))
        return rec
    def row(self,table,rid):
        if not isinstance(rid,int) or rid<1: return None
        name=TABLES.get(table)
        rows=getattr(getattr(self.tables,name,None),"rows",())
        return rows[rid-1] if rid<=len(rows) else None
    def operand(self,arg):
        if arg is None or isinstance(arg,(int,float,str)): return arg
        if isinstance(arg,list): return [self.operand(a) for a in arg]
        index=getattr(arg,"index",None)
        if type(index) is int: return index
        table=getattr(arg,"table",None);rid=getattr(arg,"rid",None)
        if type(table) is not int or type(rid) is not int: return {"kind":"unresolved_operand"}
        rec={"kind":"metadata_token","table":TABLES.get(table,"Other"),"rid":rid}
        row=self.row(table,rid)
        if row is None: return rec
        if table in (1,2):
            rec["symbol"]=full_name(row)
        if table in (4,6):
            owner=(self.field_owner if table==4 else self.owner).get(rid)
            if owner:
                rec["declaring_type_token"],name=owner
                rec["symbol"]=name+"::"+str(row.Name)
        if table==10:
            rec.update(self.member_reference(row))
        if table==43:
            method=getattr(getattr(row,"Method",None),"row",None)
            if method is not None:
                member=self.member_reference(method)
                if member:
                    rec["declaring_symbol"]=member.pop("symbol")
                    rec.update(member)
                    rec["instantiation_hex"]=blob_hex(row.Instantiation)
        return rec
    def __contains__(self,token):
        return type(token) is int and (token>>24)==6 and 0<(token&0xffffff)<=len(self.method_rows)
    def get(self,token,default=None):
        return self[token] if token in self else default
    def __getitem__(self,token):
        if token in self.cache: return self.cache[token]
        if token not in self: raise KeyError(token)
        rid=token&0xffffff
        row=self.method_rows[rid-1]
        owner,name=self.owner.get(rid,(None,""))
        rec={"type":name,"name":str(row.Name),"declaring_type_token":owner,
             "signature_hex":blob_hex(row.Signature),"body_status":"missing",
             "exception_handlers":[],"instructions":[],
             "is_static":bool(row.Flags.mdStatic),"is_virtual":bool(row.Flags.mdVirtual),
             "is_final":bool(row.Flags.mdFinal)}
        if row.Rva:
            try:
                body=self.read_body(self.pe.get_data(row.Rva,1024*1024))
                rec["instructions"]=[{"offset":int(x.offset),"opcode":str(x.opcode),
                                      "operand":self.operand(x.operand)} for x in body.instructions]
                rec["exception_handlers"]=[{} for _ in body.exception_handlers]
                rec["init_locals"]=getattr(body.flags,"InitLocals",False) is True
                locals_token=getattr(body,"local_var_sig_tok",None)
                if locals_token:
                    local_row=self.row(locals_token.table,locals_token.rid)
                    if local_row is None: raise ValueError("missing local signature")
                    rec["local_signature_hex"]=blob_hex(local_row.Signature)
                rec["body_status"]="decoded"
            except Exception:
                rec["body_status"]="decode_failed"
        self.cache[token]=rec
        return rec

def static_field_inventory(records):
    """Metadata-only bindings; values and class initialization remain runtime obligations."""
    result={}
    for rid,(owner,name) in records.field_owner.items():
        row=records.row(4,rid)
        if row is None or not row.Flags.fdStatic: continue
        if row.Flags.fdLiteral or row.Flags.fdHasFieldRVA or row.Flags.fdHasFieldMarshal: continue
        token=f"0x{0x04000000|rid:08x}"
        result[token]={"static":True,"init_only":bool(row.Flags.fdInitOnly),"owner_token":owner,
                       "symbol":name+"::"+str(row.Name),"signature_hex":blob_hex(row.Signature)}
    return result

def direct_interface_returns(records):
    """Accept exact InterfaceImpl rows for pointer representations only."""
    local={id(row):(f"0x{0x02000000|i:08x}",row) for i,row in enumerate(records.types,1)}
    external={id(row):(f"0x{0x01000000|i:08x}",row) for i,row in enumerate(records.tables.TypeRef.rows,1)}
    result=set()
    for impl in getattr(getattr(records.tables,"InterfaceImpl",None),"rows",()):
        owner=local.get(id(getattr(getattr(impl,"Class",None),"row",None)))
        interface_row=getattr(getattr(impl,"Interface",None),"row",None)
        if not owner or interface_row is None: continue
        source,row=owner
        parent=getattr(getattr(row,"Extends",None),"row",None)
        if row.Flags.tdInterface or full_name(parent) in ("System.ValueType","System.Enum"): continue
        target=local.get(id(interface_row))
        if target and not target[1].Flags.tdInterface: continue
        if not target:
            target=external.get(id(interface_row))
            if not target or full_name(interface_row) not in {"System.Collections.IEnumerator","System.IDisposable"}: continue
            scope=getattr(getattr(interface_row,"ResolutionScope",None),"row",None)
            if str(getattr(scope,"Name",""))!="mscorlib" or blob_hex(getattr(scope,"PublicKey",None))!="b77a5c561934e089": continue
        if source in records.refs and target[0] in records.refs:
            result.add((source,target[0]))
    return result

def resource_reference_types(records, core_tables):
    """Prove resource handle types from exact local and CoreModule ancestry.

    This does not attest that any resource exists, that a resource provider is
    registered, or that loading it will succeed on a target runtime.
    """
    def rows(tables, name):
        return getattr(getattr(tables, name, None), "rows", ()) or ()

    assemblies = rows(core_tables, "Assembly")
    if len(assemblies) != 1 or str(assemblies[0].Name) != "UnityEngine.CoreModule":
        return set()
    core = list(rows(core_tables, "TypeDef"))
    core_by_id = {id(row): row for row in core}
    core_by_name = {}
    for row in core:
        core_by_name.setdefault(full_name(row), []).append(row)
    roots = core_by_name.get("UnityEngine.Object", [])
    if len(roots) != 1 or roots[0].Flags.tdInterface:
        return set()
    root = roots[0]

    def reaches(row, members, external, seen=None):
        seen = set() if seen is None else seen
        while row is not None:
            marker = id(row)
            if marker in seen:
                return False
            if marker not in members:
                return external(row)
            seen.add(marker)
            if row.Flags.tdInterface:
                return False
            if row is root:
                return True
            row = getattr(getattr(row, "Extends", None), "row", None)
        return False

    core_names = {name for name, candidates in core_by_name.items()
                  if len(candidates) == 1 and reaches(candidates[0], core_by_id, lambda _: False)}
    assembly_refs = {id(row): row for row in rows(records.tables, "AssemblyRef")}
    type_refs = list(rows(records.tables, "TypeRef"))
    external_by_id = {id(row): row for row in type_refs}

    def core_reference(row):
        if id(row) not in external_by_id:
            return False
        scope = getattr(getattr(row, "ResolutionScope", None), "row", None)
        if id(scope) not in assembly_refs or str(scope.Name) != "UnityEngine.CoreModule":
            return False
        version = ("MajorVersion", "MinorVersion", "BuildNumber", "RevisionNumber")
        if any(getattr(scope, field, None) != getattr(assemblies[0], field, None) for field in version):
            return False
        return full_name(row) in core_names

    local = {id(row): row for row in records.types}
    proven = {f"0x{0x02000000|i:08x}" for i, row in enumerate(records.types, 1)
              if reaches(row, local, core_reference)}
    proven.update(f"0x{0x01000000|i:08x}" for i, row in enumerate(type_refs, 1)
                  if core_reference(row))
    # Resource handles use the already-audited reference ABI, not new layouts.
    return proven.intersection(records.refs)


def probe_native_translation(path,identity):
    import dnfile
    from dncil.cil.body.reader import read_method_body_from_bytes
    pe=dnfile.dnPE(str(path))
    try:
        records=Records(pe,read_method_body_from_bytes)
        matches=[row for row in records.types if str(row.TypeName)==identity.klass and str(row.TypeNamespace)==identity.namespace]
        if len(matches)!=1: raise ValueError("expected one type")
        roots={}
        for ix in matches[0].MethodList:
            row=ix.row
            if row is not None and str(row.Name) in ("Awake","Start"):
                roots[str(row.Name)]=0x06000000|records.method_ids[id(row)]
        sizes,fields=derive_direct_class_layouts(records)
        static_fields=static_field_inventory(records)
        interface_returns=direct_interface_returns(records)
        resource_types=set()
        core_path=Path(path).parent / "UnityEngine.CoreModule.dll"
        if core_path.is_file():
            core_pe=dnfile.dnPE(str(core_path))
            try:
                resource_types=resource_reference_types(records,core_pe.net.mdtables)
            finally:
                core_pe.close()
        result={}
        for name,token in roots.items():
            try:
                source=aot.emit_c(records,[token],ref_types=records.refs,fields=fields,object_sizes=sizes,
                                  external_types=records.externals,unity_registry=True,static_fields=static_fields,arena_ref_writes=True,interface_returns=interface_returns,resource_types=resource_types)
                # Source remains ephemeral; no private method body or native output is published.
                result[name]={"status":"translated_not_linked","generated_bytes":len(source.encode())}
            except aot.Unsupported as exc:
                result[name]={"status":"blocked","reason":classify(exc),**public_reference_details(exc,records),**constructor_layout_details(exc,records,sizes),**blocked_operand_details(exc,records,fields)}
            except Exception as exc:
                result[name]={"status":"adapter_error","error_type":type(exc).__name__}
        result["layout_summary"]={"planned_classes":len(sizes),"accessible_fields":len(fields),"static_metadata_fields":len(static_fields),"direct_interface_returns":len(interface_returns),"resource_reference_types":len(resource_types)}
        return result
    finally:
        pe.close()
