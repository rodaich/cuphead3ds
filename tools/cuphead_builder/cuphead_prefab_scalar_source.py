"""Bind private strict Unity typetree scalar evidence to proven ARM32 fields."""
from dataclasses import dataclass, field
import math
import struct

try:
    from .cuphead_prefab_binding import need, scoped_identity
    from .cuphead_original_player_prefab_registry import ASSEMBLY, IDENTITIES, NAMES
except ImportError:
    from cuphead_prefab_binding import need, scoped_identity
    from cuphead_original_player_prefab_registry import ASSEMBLY, IDENTITIES, NAMES

KINDS = {"0602":1,"0608":2,"060c":3}


def source_scalars(decoded, keys):
    """Only generated custom fields from a successful strict script parse."""
    result={}
    for name in keys:
        value=decoded[name]
        if type(value) is bool:
            result[name]=(1,int(value))
        elif type(value) is int and -(1<<31)<=value<(1<<31):
            result[name]=(2,value&0xffffffff)
        elif type(value) is float and math.isfinite(value):
            try:
                raw=struct.pack("<f",value)
            except OverflowError:
                continue
            if struct.unpack("<f",raw)[0]==value:
                result[name]=(3,struct.unpack("<I",raw)[0])
    return result


@dataclass(frozen=True)
class VerifiedScalarRows:
    slots: tuple = field(repr=False)
    writes: tuple = field(repr=False)
    captured_component_count: int
    unbound_word_count: int


def bind_scalar_rows(plan, proof):
    """Partial proof only: exact native tuples for covered authored fields.

    Supports original strict sources only. Unresolved fields never become zero
    writes or grants that an entire component/scene is materialized.
    """
    layouts=(proof.controller,proof.motor,proof.player_input,proof.animation)
    known={}
    for token,name,layout in zip(IDENTITIES,NAMES,layouts):
        need(layout["assembly_sha256"]==proof.assembly_sha256 and layout["ref_types"][token]==name,
             "prefab_scalar_layout_scope")
        sizes=layout["object_sizes"]
        candidates={}
        for row in layout["fields"].values():
            # The proven layouts contain only the exact TypeDef lineage.
            kind=KINDS.get(row["signature_hex"])
            if kind is None:
                continue
            field_name=row["symbol"].split("::",1)[1]
            entry=(int(token,16),sizes[token],row["offset"],kind)
            if field_name in candidates:
                candidates[field_name]=None # Ambiguous shadowed field.
            else:
                candidates[field_name]=entry
        known[(ASSEMBLY,"",name)]=candidates
    sources={}
    for row in plan.get("private_strict_scalar_sources",[]):
        identity=scoped_identity(row["identity"],{"MonoBehaviour"})
        words=row["words"]
        need(identity not in sources and isinstance(words,dict) and
             all(isinstance(n,str) and n and isinstance(w,(list,tuple)) and len(w)==2
                 and type(w[0]) is int and w[0] in (1,2,3) and type(w[1]) is int
                 and 0<=w[1]<=0xffffffff and (w[0]!=1 or w[1]<=1)
                 and (w[0]!=3 or (w[1]&0x7f800000)!=0x7f800000) for n,w in words.items()),
             "prefab_scalar_bad_source")
        sources[identity]=words
    slots,writes,indices=[],[],{}
    captured,unbound=0,0
    gid=len(plan["owners"])
    for owner in plan["owners"]:
        for comp in owner["components"]:
            identity=scoped_identity(comp["identity"])
            if identity in sources:
                need(comp.get("metadata_status")=="script_generated","prefab_scalar_not_strict_source")
                captured+=1
                assembly,namespace,name=comp["script"][:3]
                if assembly==ASSEMBLY[:-4]:
                    assembly=ASSEMBLY
                potential=known.get((assembly,namespace,name),{})
                for field_name,(kind,bits) in sorted(sources.pop(identity).items()):
                    slot=potential.get(field_name)
                    if slot is None or kind!=slot[3]:
                        unbound+=1
                        continue
                    if slot not in indices:
                        indices[slot]=len(slots)
                        slots.append(slot)
                    writes.append((gid,indices[slot],bits))
            gid+=1
    need(not sources,"prefab_scalar_source_not_in_exact_plan")
    need(len(writes)<=1024 and len(slots)<=1024,"prefab_scalar_capacity")
    return VerifiedScalarRows(tuple(slots),tuple(writes),captured,unbound)
