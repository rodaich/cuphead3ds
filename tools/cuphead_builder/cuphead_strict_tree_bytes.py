"""Bounded local Unity typetree decode for the linked Dialoguer asset."""

import struct


class TreeBytesError(ValueError):
    pass


SCALARS={
    "SInt8":"b","UInt8":"B","char":"B","bool":"B",
    "short":"h","SInt16":"h","unsigned short":"H","UInt16":"H",
    "int":"i","SInt32":"i","unsigned int":"I","UInt32":"I",
    "long long":"q","SInt64":"q","unsigned long long":"Q","UInt64":"Q",
    "float":"f","double":"d",
}
ALIGN=0x4000
MAX_BYTES=32*1024*1024
MAX_VISITS=500_000
MAX_VECTOR=100_000
MAX_DEPTH=64
# Fixed semantic groups from the authenticated Dialoguer editor schema. Never
# expose path IDs, raw names, byte offsets, recorded sizes or field contents.
GROUPS=frozenset({"stock","master","dialogues","phases","dialogue_vars","globals","themes"})
EXTENT_FAILURES=frozenset({"scalar_underrun","text_underrun","pad_underrun","negative_text_length",
                           "negative_vector_length","vector_extent"})
TREE_EXTENT_PHASES=frozenset(
    f"payload_local_{group}_{failure}_unverified" for group in GROUPS for failure in EXTENT_FAILURES
) | {"payload_local_trailing_bytes_unverified"}


def semantic_group(parent, name, depth):
    if parent=="stock" and depth==1 and name=="data":
        return "master"
    if parent=="master" and name in ("dialogues","globals","themes"):
        return name
    if parent=="dialogues" and name=="phases":
        return "phases"
    if parent=="dialogues" and name in ("booleans","floats","strings"):
        return "dialogue_vars"
    return parent



def need(ok, reason):
    if not ok:
        raise TreeBytesError(reason)


def exact_tree_bytes(root,data,endian):
    """Interpret only a plain Unity value tree, consuming exactly its extent.

    Offsets, names and order come from the supplied verified schema, never a
    guessed search through authored bytes. Unsupported features refuse.
    """
    need(type(data) is bytes and 0<len(data)<=MAX_BYTES and endian in ("<",">"),
         "payload_local_input_unverified")
    pos=visits=0

    def extent(group,failure):
        return f"payload_local_{group}_{failure}_unverified"

    def take(n,group,failure):
        nonlocal pos
        need(0<=n<=len(data)-pos,extent(group,failure))
        start=pos
        pos+=n
        return start

    def pad(group):
        take((-pos)%4,group,"pad_underrun")

    def number(fmt,group):
        return struct.unpack_from(endian+fmt,data,take(struct.calcsize(fmt),group,"scalar_underrun"))[0]

    def aligned(node):
        return bool((node.m_MetaFlag or 0)&ALIGN)

    def read(node,depth=0,bulk=False,group="stock"):
        nonlocal visits
        visits+=1
        need(depth<=MAX_DEPTH and visits<=MAX_VISITS,"payload_local_budget_unverified")
        typ,node_children=node.m_Type,node.m_Children
        group=semantic_group(group,node.m_Name,depth)
        align=aligned(node) and not bulk
        if typ in SCALARS:
            need(not node_children,"payload_local_schema_unverified")
            out=number(SCALARS[typ],group)
            if typ=="bool":
                need(out in (0,1),"payload_local_boolean_unverified")
                out=bool(out)
        elif typ=="string":
            n=number("i",group)
            need(n>=0,extent(group,"negative_text_length"))
            start=take(n,group,"text_underrun")
            try:
                out=data[start:start+n].decode("utf-8")
            except UnicodeDecodeError:
                raise TreeBytesError("payload_local_text_unverified") from None
            pad(group)
        elif typ=="pair":
            need(not bulk and len(node_children)==2,"payload_local_schema_unverified")
            out=(read(node_children[0],depth+1,group=group),read(node_children[1],depth+1,group=group))
        elif node_children and node_children[0].m_Type=="Array":
            array=node_children[0]
            schema=array.m_Children
            need(len(node_children)==1 and len(schema)==2 and
                 schema[0].m_Type in ("int","SInt32") and schema[0].m_Name=="size" and
                 schema[1].m_Name=="data","payload_local_schema_unverified")
            n=number("i",group)
            need(n>=0,extent(group,"negative_vector_length"))
            need(n<=MAX_VECTOR and n<=MAX_VISITS-visits,"payload_local_budget_unverified")
            need(n<=len(data)-pos,extent(group,"vector_extent"))
            subtype=schema[1]
            bulk_mode=aligned(subtype)
            out=[read(subtype,depth+1,bulk_mode,group) for _ in range(n)]
            align=align or aligned(array) or bulk_mode
        else:
            need(typ not in ("Array","TypelessData","ReferencedObject",
                             "ReferencedObjectData","ManagedReferencesRegistry")
                 and node_children,"payload_local_schema_unverified")
            out={}
            for child in node_children:
                name=child.m_Name
                need(type(name) is str and name and name not in out,"payload_local_schema_unverified")
                out[name]=read(child,depth+1,group=group)
        if align:
            pad(group)
        return out

    result=read(root)
    need(pos==len(data),"payload_local_trailing_bytes_unverified")
    return result
