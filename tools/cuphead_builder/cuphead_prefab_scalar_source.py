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


RGBA=("r","g","b","a")


def source_rgba(decoded,keys):
    """Four exact binary32 words from an unambiguous strict decoded struct."""
    result={}
    for name in keys:
        value=decoded[name]
        if type(value) is not dict or set(value)!=set(RGBA):
            continue
        words=source_scalars(value,RGBA)
        if len(words)==4 and all(word[0]==3 for word in words.values()):
            result[name]=tuple(words[key][1] for key in RGBA)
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
    layouts=proof.layouts
    need(len(layouts)==len(IDENTITIES),"prefab_scalar_layout_scope")
    return _bind_scalar_rows(plan,proof.assembly_sha256,proof.scoped_layouts)


def _bind_scalar_rows(plan,digest,scoped_layouts):
    """Internal, for caller-authenticated raw layouts plus an exact private plan."""
    known={}
    for token,name,layout in scoped_layouts:
        need(layout["assembly_sha256"]==digest and layout["ref_types"][token]==name,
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
        scope=(ASSEMBLY,"",name)
        need(scope not in known,"prefab_scalar_duplicate_layout_scope")
        known[scope]=candidates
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


def execute_scalar_writes_arm11(rows, compiler):
    """Exercise real matched source writes, not original object lifecycle.

    Use only authenticated payload sizes plus an isolated synthetic owner.
    Never print/log the input values, per-field offsets or component identities.
    """
    try:
        from .cuphead_player_template_native import run_private_arm11
    except ImportError:
        from cuphead_player_template_native import run_private_arm11
    if not rows.writes:
        return 0
    expect=[]
    items=[]
    for _,ix,bits in rows.writes:
        tag,size,offset,kind=rows.slots[ix]
        items.append(f"{{0x{tag:08x}u,{size}u,{offset}u,{kind}u}}")
        expect.append(f"0x{bits:08x}u")
    source=r"""
#include "cuphead_unity_create.h"
#include "cuphead_prefab_materialize.h"
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char arena[65536+128];
static const uint32_t words[]={ @values@ };
static const CupPrefabScalarSlot scalar[]={ @slots@ };
static const CupPrefabOwnerSpec owner={
    4u, UINT32_MAX, 1u, CUP_U_TRANSFORM_PLAIN, 0u,
    {{0,0,0},{0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}}
};
int main(void){
    for(uint32_t i=0;i<sizeof words/sizeof words[0];++i){
        if(!cup_rt_bind_arena(arena,sizeof arena)) return 1;
        const CupPrefabScalarSlot *s=scalar+i;
        const CupPrefabComponentSpec c[]={{0,CUP_NATIVE_TRANSFORM,4},{0,s->source_tag,s->source_payload_bytes}};
        const CupPrefabScalarWrite w={2,0,words[i]};
        unsigned char *owners[1],*components[2];
        if(!cup_u_materialize_prefab_with_authored_state(cup_rt_generation(),&owner,1,c,2,
               0,0,0,0,s,1,&w,1,owners,components)) return 2;
        const unsigned char *verify=components[1]+s->offset;
        uint32_t read=verify[0];
        if(s->kind!=CUP_PREFAB_BOOL)
            read|=(uint32_t)verify[1]<<8|(uint32_t)verify[2]<<16|(uint32_t)verify[3]<<24;
        if(read!=words[i]) return 3;
    }
    return 0;
}
""".replace("@values@",", ".join(expect)).replace("@slots@",", ".join(items))
    run_private_arm11(source,compiler,extra_sources=("cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c"))
    return len(rows.writes)
