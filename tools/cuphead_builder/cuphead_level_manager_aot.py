"""Scoped AOT for the exact original non-EH PlayerLevelDataManager constructor."""
from hashlib import sha256
from pathlib import Path

try:
    from . import cuphead_arm11_aot as aot
    from .cuphead_level_progress_payload import prove_progress_payloads
    from .cuphead_levels_values_proof import prove_original_levels
    from .cuphead_progress_startup_sites import prove_original_progress_startup
    from .cuphead_transform_list_proof import CLR, exact_body
except ImportError:
    import cuphead_arm11_aot as aot
    from cuphead_level_progress_payload import prove_progress_payloads
    from cuphead_levels_values_proof import prove_original_levels
    from cuphead_progress_startup_sites import prove_original_progress_startup
    from cuphead_transform_list_proof import CLR, exact_body

CTOR=0x06000f10
LEAF=0x06000f12
MANAGER="0x02000418"
CHILD="0x02000419"
LIST_FIELD="0x04001824"
LEVEL_FIELD="0x04001825"
ARRAY_SITE=0x94ee5


def require(ok):
    if not ok:
        raise ValueError("original_level_manager_translation_unverified")


# Hash covers all instructions, including both encoded branch deltas.
BODY_DIGEST='acfa707781519349f879710a24a0d6bccd50e5288bf900b2653ec7e09481070e'


def authenticate(md, audit):
    """Only metadata and IL: actual array values require the private source unit."""
    game=aot.read_methods(Path(audit),"Assembly-CSharp.dll")
    mono=aot.read_methods(Path(audit),CLR)
    progress=prove_original_progress_startup(md,game,mono)
    levels=prove_original_levels(md,game,mono)
    children=prove_progress_payloads(md,md.game.net.mdtables)
    exact_body(md.game,game,0x419,0xf12,".ctor","200101118bb8",
               "ldarg.0 ldc.r4 stfld ldarg.0 call ldarg.0 ldarg.1 stfld ret",
               {2:0x0400182c,4:0x0a00018c,7:0x04001825})
    require(len(levels.unsigned_order_words)==70)
    return game,progress,children


def translate(game, progress, children):
    """Emit the exact manager body and compile the original child through normal AOT."""
    require(progress["level_constructor_requires_managed_enum_values"] is True and
            progress["proves_runtime_enumeration"] is False)
    sites=progress["list_sites"]
    require(sites.get((CTOR,0x94edb))==(0x0a000697,0x04001824) and
            sites.get((CTOR,0x94f0b))==(0x0a000698,0x04001824))
    layout=progress["layouts"]
    slot=layout["fields"][LIST_FIELD]
    require(layout["object_sizes"][MANAGER]==8 and slot["offset"]==4 and
            slot["object_size"]==8 and slot["owner_token"]==MANAGER and
            slot["signature_hex"]=="0615120501129064" and
            layout["closed_list_slots"][LIST_FIELD]=={"spec":"15120501129064","element":CHILD})
    leaf_fields={token:f for token,f in children["fields"].items() if f.get("owner_token")==CHILD}
    require(children["object_sizes"][CHILD]==28 and leaf_fields[LEVEL_FIELD]["offset"]==0 and
            leaf_fields[LEVEL_FIELD]["signature_hex"]=="06118bb8")
    method=game[CTOR]
    require(method["assembly"]=="Assembly-CSharp.dll" and method["declaring_type_token"]==MANAGER and
            method["name"]==".ctor" and method["signature_hex"]=="200001" and
            method["local_signature_hex"]=="0704118bb81d118bb808129064" and
            method["exception_handlers"]==[] and method["is_static"] is False)
    require(sha256(b"".join(bytes.fromhex(ins["bytes"]) for ins in method["instructions"])).hexdigest()==BODY_DIGEST)
    array_call=[o for o in method["instructions"] if o["offset"]==ARRAY_SITE]
    require(len(array_call)==1 and array_call[0]["opcode"]=="call" and
            array_call[0]["operand"]["table"]=="MethodSpec" and array_call[0]["operand"]["rid"]==0x7e)
    child=aot.emit_c(game,[LEAF],factories=(LEAF,),fields=leaf_fields,object_sizes={CHILD:28},
                     ref_types={CHILD:"PlayerLevelDataObject"},enum32={"0x020002ee":"08"})
    return MANAGER_SOURCE,child


# C lowering of the exact 34-instruction verified IL shape. The redundant
# original levelID store and per-iteration field reload intentionally remain.
# Unlike generic compilation, no caller other than this constructor is admitted.
MANAGER_SOURCE = r"""
#include "cuphead_object_arena.h"
#include "cuphead_progress_ref_list.h"
#include "cuphead_levels_values.h"

extern unsigned char *cup_new_06000f12(uint32_t bits);

static uint32_t read_u32(const unsigned char *p) {
    return (uint32_t)p[0] | (uint32_t)p[1]<<8 | (uint32_t)p[2]<<16 | (uint32_t)p[3]<<24;
}
static void put_u32(unsigned char *p, uint32_t n) {
    for (unsigned i=0; i<4; ++i)
        p[i]=(unsigned char)(n>>(8*i));
}
static int exact_payload(const unsigned char *p,uint32_t tag,uint32_t expected) {
    uint32_t size;
    return cup_rt_read_payload_size(p,tag,&size) && size==expected;
}
void cup_aot_06000f10(unsigned char *self) {
    if (!exact_payload(self,0x02000418u,8u)) __builtin_trap();
    /* 0x94ed5: signed System.Object::.ctor is empty in the verified linked build. */
    unsigned char *list=cup_progress_ref_list_create(CUP_PROGRESS_LEVEL_DATA);
    if (!list || !cup_rt_store_ref(self+4,list,CUP_PROGRESS_LIST_FIRST_TAG+CUP_PROGRESS_LEVEL_DATA))
        __builtin_trap();
    /* 0x94ee5: exact EnumUtils.GetValues<Levels> typed private clone. */
    unsigned char *values=cup_levels_clone_bound();
    if (!exact_payload(values,CUP_LEVELS_ARRAY_TAG,8+4*CUP_LEVELS_ARRAY_COUNT) ||
        read_u32(values)!=CUP_LEVELS_ARRAY_COUNT || read_u32(values+4)!=4)
        __builtin_trap();
    uint32_t index=0;
    while (index<read_u32(values)) {
        const unsigned char *slot=cup_rt_array_element(values,CUP_LEVELS_ARRAY_TAG,index);
        if (!slot) __builtin_trap();
        uint32_t bits=read_u32(slot);
        unsigned char *child=cup_new_06000f12(bits);
        if (!exact_payload(child,0x02000419u,28u)) __builtin_trap();
        put_u32(child,bits); /* 0x94eff: original second levelID assignment. */
        list=(unsigned char *)(uintptr_t)read_u32(self+4);
        if (!cup_progress_ref_list_add(CUP_PROGRESS_LEVEL_DATA,list,child)) __builtin_trap();
        ++index;
    }
}
unsigned char *cup_new_06000f10(void) {
    unsigned char *self=cup_rt_new(0x02000418u,8u);
    if (!self) __builtin_trap();
    cup_aot_06000f10(self);
    return self;
}
"""
