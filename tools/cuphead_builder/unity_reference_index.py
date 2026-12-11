"""Resolve generic Unity local and external PPtr identities without executing data."""
import posixpath
from dataclasses import dataclass

class ReferenceError(ValueError):
    pass

def normalized_path(value):
    if not isinstance(value,str) or not value or "\x00" in value:
        raise ReferenceError("invalid external path")
    path=value.replace(chr(92),"/")
    if path.lower().startswith("archive:/"):
        path=path[9:]
    if any(part==".." for part in path.split("/")):
        raise ReferenceError("parent traversal in path")
    path=posixpath.normpath(path).strip("/").casefold()
    if not path or path=="." or ":" in path:
        raise ReferenceError("invalid normalized path")
    return path

def select_archive_member(reference, members, source=None):
    """Prefer a precise path, then same-directory, then a unique basename."""
    ref=normalized_path(reference)
    paths=[(member,normalized_path(member)) for member in members]
    base=ref.rsplit("/",1)[-1]
    exact=[m for m,p in paths if p==ref or p.endswith("/"+ref)]
    # A bare basename is not a precise path when several directories match.
    if "/" in ref and exact:
        if len(exact)!=1: raise ReferenceError("ambiguous exact path")
        return exact[0]
    if source:
        folder=posixpath.dirname(normalized_path(source))
        sibling=posixpath.join(folder,base)
        same=[m for m,p in paths if p==sibling]
        if len(same)>1: raise ReferenceError("ambiguous sibling")
        if same: return same[0]
    candidates=[m for m,p in paths if p.rsplit("/",1)[-1]==base]
    if len(candidates)!=1:
        raise ReferenceError("missing or ambiguous external member")
    return candidates[0]

@dataclass(frozen=True)
class ResolvedReference:
    file_id:int
    path_id:int
    object_type:str

def resolve_pointer(owner, pointer, load_external, expected_type=None):
    """Resolve PPtr from the exact source file and return identity plus object."""
    fid=pointer.get("m_FileID")
    pid=pointer.get("m_PathID")
    if type(fid) is not int or type(pid) is not int or fid<0 or pid==0:
        raise ReferenceError("null or malformed PPtr")
    if fid==0:
        target=owner
    else:
        externals=owner.externals
        if fid>len(externals):
            raise ReferenceError("external file ID out of range")
        target=load_external(externals[fid-1].path)
    obj=target.objects.get(pid)
    if obj is None:
        raise ReferenceError("target path ID not found")
    if obj.assets_file is not target:
        raise ReferenceError("target belongs to another file")
    kind=obj.type.name
    if expected_type is not None and kind!=expected_type:
        raise ReferenceError("unexpected object type")
    return ResolvedReference(fid,pid,kind),obj
