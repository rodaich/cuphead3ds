"""Scoped AOT for the exact original non-EH PlayerLevelDataManager constructor."""
import json
import os
import tempfile
from hashlib import sha256
from pathlib import Path

try:
    from . import cuphead_arm11_aot as aot
    from .cuphead_coin_progress_aot import compile_coin_objects
    from .cuphead_collision_layout import Metadata
    from .cuphead_levels_mono_runtime_probe import inputs
    from .cuphead_levels_private_data import render_source, source_digests
    from .cuphead_playerdata_layout import prove_playerdata_layout
    from .cuphead_level_progress_payload import prove_progress_payloads
    from .cuphead_levels_values_proof import prove_original_levels
    from .cuphead_progress_startup_sites import prove_original_progress_startup
    from .cuphead_transform_list_proof import CLR, exact_body
except ImportError:
    import cuphead_arm11_aot as aot
    from cuphead_coin_progress_aot import compile_coin_objects
    from cuphead_collision_layout import Metadata
    from cuphead_levels_mono_runtime_probe import inputs
    from cuphead_levels_private_data import render_source, source_digests
    from cuphead_playerdata_layout import prove_playerdata_layout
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


def authenticate(md, audit, *, verify_values=None):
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
    if verify_values is not None:
        verify_values(levels.unsigned_order_words)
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
    # Keep distinct from the same general-AOT leaf emitted by future closures.
    child=child.replace("cup_new_06000f12","cup_private_level_new_leaf_06000f12")
    child=child.replace("cup_aot_06000f12","cup_private_level_leaf_06000f12")
    return MANAGER_SOURCE,child


# C lowering of the exact 34-instruction verified IL shape. The redundant
# original levelID store and per-iteration field reload intentionally remain.
# Unlike generic compilation, no caller other than this constructor is admitted.
MANAGER_SOURCE = r"""
#include "cuphead_object_arena.h"
#include "cuphead_progress_ref_list.h"
#include "cuphead_levels_values.h"

extern unsigned char *cup_private_level_new_leaf_06000f12(uint32_t bits);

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
static void cup_private_level_init_06000f10(unsigned char *self) {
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
        unsigned char *child=cup_private_level_new_leaf_06000f12(bits);
        if (!exact_payload(child,0x02000419u,28u)) __builtin_trap();
        put_u32(child,bits); /* 0x94eff: original second levelID assignment. */
        list=(unsigned char *)(uintptr_t)read_u32(self+4);
        if (!cup_progress_ref_list_add(CUP_PROGRESS_LEVEL_DATA,list,child)) __builtin_trap();
        ++index;
    }
}
unsigned char *cup_new_private_original_level_manager(void) {
    unsigned char *self=cup_rt_new(0x02000418u,8u);
    if (!self) __builtin_trap();
    cup_private_level_init_06000f10(self);
    return self;
}
"""


def prepare_level_startup(root, methods_audit, enum_receipt, expected_game=None):
    """Authenticate exact image receipts without writing generated private data."""
    digests=source_digests(root)
    _,game_path,_=inputs(root)
    require(expected_game is None or Path(expected_game).resolve(strict=True)==game_path.resolve(strict=True))
    with Path(enum_receipt).open("rb") as f:
        receipt=f.read(4097)
    require(len(receipt)<=4096)
    raw_enum=json.loads(receipt)
    private=[]
    md=Metadata(game_path)
    try:
        game,proof,children=authenticate(md,methods_audit,
            verify_values=lambda words:private.append(render_source(raw_enum,digests,words)))
        manager,leaf=translate(game,proof,children)
        parent=prove_playerdata_layout(md,md.game.net.mdtables,game)
        field=f"0x{aot.LEVEL_PARENT_STORE:08x}"
        checked_fields={field:parent["fields"][field]}
        require(checked_fields[field]==aot.LEVEL_PARENT_LAYOUT)
        binding={"verified_private_level_native_source":True,"type":MANAGER,"payload_bytes":8,
                 "parent_digest":aot.coin_body_digest(game[aot.COIN_PARENT_CTOR]),
                 "callee_digest":aot.coin_body_digest(game[CTOR]),"parent_store_offset":96}
        require(source_digests(root)==digests and len(private)==1)
        return binding,checked_fields,manager,leaf,private[0]
    finally:
        md.close()


def enroll_level_startup(prepared, fields, refs, object_sizes):
    binding,verified_fields,_,_,_=prepared
    require(verified_fields=={f"0x{aot.LEVEL_PARENT_STORE:08x}":aot.LEVEL_PARENT_LAYOUT}
            and all(fields.get(key)==f for key,f in verified_fields.items())
            and refs.get(aot.COIN_PARENT_OWNER)=="PlayerData" and object_sizes.get(aot.COIN_PARENT_OWNER)==104
            and refs.get(MANAGER,"PlayerLevelDataManager")=="PlayerLevelDataManager"
            and object_sizes.get(MANAGER,8)==8)
    refs[MANAGER]="PlayerLevelDataManager"
    object_sizes[MANAGER]=8
    return binding


def compile_progress_startup_objects(prepared_coin, prepared_level, destination, compiler):
    """Compile private coin/level manager(s) and exactly one shared Levels unit.

    The caller obtains each descriptor against the same exact game path and
    same enum receipt. The full generated C units must then also match before
    any compile step; there is no fallback/default Levels data.
    """
    require(prepared_coin is not None or prepared_level is not None)
    if prepared_coin is not None and prepared_level is not None:
        require(prepared_coin[-1]==prepared_level[-1])
    path=Path(destination)
    native=Path(__file__).with_name("native")
    # Stage all build products in a private directory, then move to reserved
    # destinations only after the complete set was compiled successfully.
    names=[]
    if prepared_coin is not None:
        names.append("original-coin-progress.o")
    if prepared_level is not None:
        names.extend(("original-level-progress.o","original-level-leaf.o"))
    names.append("private-original-levels.o")
    require(not any(os.path.lexists(path/name) for name in names))
    with tempfile.TemporaryDirectory(dir=path,prefix="private-progress-build-") as staging_name:
        staging=Path(staging_name)
        if prepared_coin is not None:
            compile_coin_objects(prepared_coin,staging,compiler)
        if prepared_level is not None:
            _,_,manager,leaf,private_unit=prepared_level
            aot.compile_object(manager,staging/"original-level-progress.o",[*compiler,"-I"+str(native)])
            aot.compile_object(leaf,staging/"original-level-leaf.o",compiler)
            if prepared_coin is None:
                src=staging/"private-original-levels.c"
                with os.fdopen(os.open(src,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as out:
                    out.write(private_unit)
                aot.compile_object(src.read_text(encoding="ascii"),staging/"private-original-levels.o",
                                   [*compiler,"-I"+str(native)])
        for name in names:
            p=staging/name
            require(p.is_file() and not p.is_symlink())
            os.chmod(p,0o600)
        for name in names:
            (staging/name).replace(path/name)
    return tuple(path/name for name in names)
