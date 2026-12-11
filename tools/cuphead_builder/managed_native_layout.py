"""Conservative native arena layout for direct System.Object classes.

This is a *new* compiler-owned payload representation, not a Mono heap layout.
Only fields fully representable as primitive or opaque reference slots qualify;
unknown structures, inherited payloads, explicit layouts and marshaling reject.
"""
import cuphead_arm11_aot as aot

def align(n,a):
    return (n+a-1)//a*a

def array_element_end(data,at,depth=0):
    """Validate a bounded SZARRAY element signature without exposing its storage."""
    if depth>8 or at>=len(data): raise ValueError("invalid array element")
    mark=data[at]
    if mark in (2,3,4,5,6,7,8,9,10,11,12,13,14,24,25,28):
        return at+1
    if mark in (17,18):
        _,end=aot.class_token_at(data,at+1,allow_external=True)
        return end
    if mark==29:
        return array_element_end(data,at+1,depth+1)
    raise ValueError("unverified array element representation")

def plan_payload(fields,ref_types):
    """Fields are (metadata token, symbol, CLI signature); return size and slots."""
    at=0
    slots={}
    seen=set()
    for token,symbol,sig in fields:
        if token in seen: raise ValueError("duplicate field")
        seen.add(token)
        data=bytes.fromhex(sig)
        if len(data)<2 or data[0]!=6: raise ValueError("invalid field signature")
        marker=data[1]
        bind=False
        if marker in (2,8,9,12) and len(data)==2:
            width=1 if marker==2 else 4
            bind=True
        elif marker in (14,28) and len(data)==2: # string/object: opaque reserved reference slot
            width=4
        elif marker==29:
            if array_element_end(data,2)!=len(data): raise ValueError("trailing array signature")
            width=4  # reserve opaque reference only; array operations still require a separate ABI
        elif marker==18:
            target,end=aot.class_token_at(data,2,allow_external=True)
            if end!=len(data): raise ValueError("trailing class field signature")
            width=4
            bind=target.startswith("0x02") and target in ref_types
        else:
            raise ValueError("unsupported field representation")
        at=align(at,min(width,4))
        if at+width>65536: raise ValueError("payload exceeds limit")
        if bind: slots[token]=(symbol,sig,at)
        at+=width
    return max(4,align(at,4)),slots

def derive_direct_class_layouts(records):
    sizes,fields={},{}
    for i,row in enumerate(records.types,1):
        try:
            if row.Flags.tdInterface or row.Flags.tdAbstract or row.Flags.tdExplicitLayout:
                continue
            if "`" in str(row.TypeName): continue
            parent=getattr(getattr(row,"Extends",None),"row",None)
            if str(getattr(parent,"TypeNamespace",""))!="System" or str(getattr(parent,"TypeName",""))!="Object":
                continue
            scope=getattr(getattr(parent,"ResolutionScope",None),"row",None)
            if str(getattr(scope,"Name",""))!="mscorlib": continue
            key=getattr(getattr(scope,"PublicKey",None),"value",b"")
            if bytes(key).hex()!="b77a5c561934e089": continue
            if len(row.FieldList)>1024: continue
            owner=f"0x{0x02000000|i:08x}"
            name=records.refs[owner]
            specs=[]
            for item in row.FieldList:
                f=item.row
                if f is None: raise ValueError("missing field")
                if f.Flags.fdStatic: continue
                if f.Flags.fdHasFieldMarshal or f.Flags.fdHasFieldRVA: raise ValueError("interop field")
                rid=records.field_ids[id(f)]
                token=f"0x{0x04000000|rid:08x}"
                sig=bytes(f.Signature.value).hex()
                specs.append((token,name+"::"+str(f.Name),sig))
            size,slots=plan_payload(specs,records.refs)
            sizes[owner]=size
            for token,(symbol,sig,offset) in slots.items():
                fields[token]={"owner":name,"owner_token":owner,"symbol":symbol,
                               "signature_hex":sig,"offset":offset,"object_size":size}
        except (AttributeError,KeyError,TypeError,ValueError,aot.Unsupported):
            continue
    return sizes,fields
