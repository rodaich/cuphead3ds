"""Generic metadata-only lookup of a Unity MonoScript in a managed assembly."""
from dataclasses import dataclass

LIFECYCLE=("Awake","OnEnable","Start","Update","LateUpdate","FixedUpdate","OnDisable","OnDestroy")

@dataclass(frozen=True)
class ScriptIdentity:
    assembly:str
    namespace:str
    klass:str

def script_identity(data):
    fields=[data.get("m_AssemblyName"),data.get("m_Namespace"),data.get("m_ClassName")]
    if not all(isinstance(x,str) for x in fields) or not fields[0] or not fields[2]:
        raise ValueError("incomplete script identity")
    return ScriptIdentity(*fields)

def assembly_filename(identity):
    name=identity.assembly
    if any(x in name for x in ("/",chr(92),":","\x00")) or name in (".",".."):
        raise ValueError("malformed assembly identity")
    return name if name.lower().endswith(".dll") else name+".dll"

def match_managed_type(type_rows, identity):
    matches=[row for row in type_rows if str(row.TypeName)==identity.klass and
             str(row.TypeNamespace)==identity.namespace]
    if len(matches)!=1:
        raise ValueError("missing or ambiguous managed type")
    row=matches[0]
    names={str(m.row.Name) for m in row.MethodList if m.row is not None}
    return {name:name in names for name in LIFECYCLE}

def inspect_assembly(path,identity):
    import dnfile
    pe=dnfile.dnPE(str(path))
    try:
        if pe.net is None or pe.net.mdtables.TypeDef is None:
            raise ValueError("not a managed assembly")
        return match_managed_type(pe.net.mdtables.TypeDef.rows,identity)
    finally:
        pe.close()
