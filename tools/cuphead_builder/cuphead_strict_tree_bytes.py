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

    def take(n):
        nonlocal pos
        need(n>=0 and n<=len(data)-pos,"payload_local_extent_unverified")
        start=pos
        pos+=n
        return start

    def pad():
        take((-pos)%4)

    def number(fmt):
        return struct.unpack_from(endian+fmt,data,take(struct.calcsize(fmt)))[0]

    def aligned(node):
        return bool((node.m_MetaFlag or 0)&ALIGN)

    def read(node,depth=0,bulk=False):
        nonlocal visits
        visits+=1
        need(depth<=MAX_DEPTH and visits<=MAX_VISITS,"payload_local_budget_unverified")
        typ,node_children=node.m_Type,node.m_Children
        align=aligned(node) and not bulk
        if typ in SCALARS:
            need(not node_children,"payload_local_schema_unverified")
            out=number(SCALARS[typ])
            if typ=="bool":
                need(out in (0,1),"payload_local_boolean_unverified")
                out=bool(out)
        elif typ=="string":
            n=number("i")
            start=take(n)
            try:
                out=data[start:start+n].decode("utf-8")
            except UnicodeDecodeError:
                raise TreeBytesError("payload_local_text_unverified") from None
            pad()
        elif typ=="pair":
            need(not bulk and len(node_children)==2,"payload_local_schema_unverified")
            out=(read(node_children[0],depth+1),read(node_children[1],depth+1))
        elif node_children and node_children[0].m_Type=="Array":
            array=node_children[0]
            schema=array.m_Children
            need(len(node_children)==1 and len(schema)==2 and
                 schema[0].m_Type in ("int","SInt32") and schema[0].m_Name=="size" and
                 schema[1].m_Name=="data","payload_local_schema_unverified")
            n=number("i")
            need(0<=n<=MAX_VECTOR and n<=MAX_VISITS-visits and n<=len(data)-pos,
                 "payload_local_budget_unverified")
            subtype=schema[1]
            bulk_mode=aligned(subtype)
            out=[read(subtype,depth+1,bulk_mode) for _ in range(n)]
            align=align or aligned(array) or bulk_mode
        else:
            need(typ not in ("Array","TypelessData","ReferencedObject",
                             "ReferencedObjectData","ManagedReferencesRegistry")
                 and node_children,"payload_local_schema_unverified")
            out={}
            for child in node_children:
                name=child.m_Name
                need(type(name) is str and name and name not in out,"payload_local_schema_unverified")
                out[name]=read(child,depth+1)
        if align:
            pad()
        return out

    result=read(root)
    need(pos==len(data),"payload_local_extent_unverified")
    return result
