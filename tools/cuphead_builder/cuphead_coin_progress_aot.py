"""Bounded PlayerCoinManager .ctor AOT; no general boxing or exception runtime."""
import json
import os
import tempfile
from pathlib import Path

try:
    from . import cuphead_arm11_aot as aot
    from .cuphead_collision_layout import Metadata
    from .cuphead_level_progress_payload import prove_progress_payloads
    from .cuphead_levels_enumerator_proof import prove_levels_enumerator
    from .cuphead_levels_mono_runtime_probe import inputs
    from .cuphead_levels_private_data import render_source, source_digests
    from .cuphead_levels_values_proof import prove_original_levels
    from .cuphead_playerdata_layout import prove_playerdata_layout
    from .cuphead_progress_startup_sites import CLR, prove_original_progress_startup
    from .cuphead_transform_list_proof import exact_body
except ImportError:
    import cuphead_arm11_aot as aot
    from cuphead_collision_layout import Metadata
    from cuphead_level_progress_payload import prove_progress_payloads
    from cuphead_levels_enumerator_proof import prove_levels_enumerator
    from cuphead_levels_mono_runtime_probe import inputs
    from cuphead_levels_private_data import render_source, source_digests
    from cuphead_levels_values_proof import prove_original_levels
    from cuphead_playerdata_layout import prove_playerdata_layout
    from cuphead_progress_startup_sites import CLR, prove_original_progress_startup
    from cuphead_transform_list_proof import exact_body


class CoinAotError(ValueError):
    pass


COIN = 0x06000ef7
ENTRY = 0x06000f08
OWNER = "0x02000412"
ENTRY_TYPE = "0x02000413"
GAME = "Assembly-CSharp.dll"
COUNT = 70
EH = [{"handler_type":"2","try_start":60,"try_end":118,"handler_start":118,"handler_end":138}]
CURSOR_SCHEMA = "cuphead_levels_cursor_same_images_receipt_v1"


def need(test, label):
    if not test:
        raise CoinAotError(label)


def check_current_receipt(observed, enum_receipt):
    """Current position is observed after exact signed Array.GetEnumerator."""
    want={"schema":CURSOR_SCHEMA,"source_sha256":enum_receipt["source_sha256"],
          "ordered_data_sha256":enum_receipt["ordered_data_sha256"],
          "count":COUNT,"exact_current_box_type":True,"exact_current_unboxed_bits":True,
          "implements_idisposable":False}
    need(isinstance(observed,dict) and observed==want and
         all(type(observed[k]) is type(v) for k,v in want.items()),
         "coin_original_positioned_cursor_witness_required")


def read_receipt(path):
    with Path(path).open("rb") as f:
        raw=f.read(4097)
    need(0<len(raw)<=4096,"coin_runtime_receipt_size")
    return json.loads(raw)


def check_static(proof, cursor, payload, methods):
    sites=proof.get("list_sites",{})
    need(proof.get("coin_constructor_requires_enumerator_and_finally") is True and
         all(sites.get((COIN,k))==v for k,v in {
             0x9467d:(0x0a00068c,0x04001809),0x94688:(0x0a00068d,0x0400180b),
             0x94699:(0x0a00068d,0x0400180b),0x946dd:(0x0a00068f,0x0400180b)}.items()),
         "coin_original_list_sites_unverified")
    sizes=proof.get("layouts",{}).get("object_sizes",{})
    fields=proof.get("layouts",{}).get("fields",{})
    need(sizes.get(OWNER)==16 and all(fields.get(k,{}).get("offset")==v for k,v in
         (("0x04001809",4),("0x0400180b",12))),"coin_original_manager_layout_unverified")
    leaf=payload.get("fields",{}).get("0x0400180c",{})
    need(payload.get("object_sizes",{}).get(ENTRY_TYPE)==12 and leaf.get("offset")==0
         and leaf.get("owner_token")==ENTRY_TYPE and leaf.get("signature_hex")=="06118bb8",
         "coin_original_level_and_coins_layout_unverified")
    need(cursor.get("levels_cursor_il_verified") is True and
         cursor.get("implements_idisposable") is False and cursor.get("value_impl_is_native") is True,
         "coin_original_finally_dispatch_unverified")
    row=methods.get(COIN,{})
    need(row.get("assembly")==GAME and row.get("declaring_type_token")==OWNER and
         row.get("exception_handlers")==EH and row.get("local_signature_hex")=="0704118bb8125112904c128251",
         "coin_original_finally_region_unverified")


def emit_checked(methods, proof, cursor, payload, enum_receipt, observed):
    """Lower only this receipt-verified method; unsupported failures trap.

    The exact typed cursor never escapes, and the immediately unboxed Current
    object is not observable. Do not use this emitter as a generic EH or
    allocation exception implementation.
    """
    check_static(proof,cursor,payload,methods)
    check_current_receipt(observed,enum_receipt)
    native_entry=aot.emit_c(methods,[ENTRY],
        ref_types={ENTRY_TYPE:"LevelAndCoins"},object_sizes={ENTRY_TYPE:12})
    # Keep this emitted leaf separate from the same method in a later larger closure.
    native_entry=native_entry.replace("cup_aot_06000f08","cup_private_coin_leaf_06000f08")
    return native_entry+"""
extern unsigned char *cup_progress_ref_list_create(int);
extern int cup_progress_ref_list_add(int,unsigned char *,unsigned char *);
extern unsigned char *cup_levels_clone_bound(void);
extern unsigned char *cup_levels_enumerator_create(unsigned char *);
extern int cup_levels_enumerator_move_next(unsigned char *);
extern int cup_levels_enumerator_current_bits(const unsigned char *,u32 *);
extern unsigned char *cup_rt_new(u32,u32);
extern u32 cup_rt_typeof(const unsigned char *);
extern int cup_rt_matches_payload(const unsigned char *,u32,u32);
extern int cup_rt_store_ref(unsigned char *,unsigned char *,u32);

/* Maps only the authenticated SimpleEnumerator isinst IDisposable edge.
 * A different receiver is not silently treated as non-disposable. */
static int cup_coin_finally_is_exact_nondisposable(const unsigned char *cursor) {
    return cup_rt_typeof(cursor)==0x02b0000cu;
}
void cup_aot_06000ef7(unsigned char *self) {
    unsigned char *coins,*first,*list,*array,*cursor,*entry;
    u32 bits;
    int next, failed=0;
    if (!cup_rt_matches_payload(self,0x02000412u,16u)) __builtin_trap();
    /* Original initializer order, including the overwritten first list. */
    coins=cup_progress_ref_list_create(1);
    if (!coins || !cup_rt_store_ref(self+4u,coins,0x02b00009u)) __builtin_trap();
    first=cup_progress_ref_list_create(0);
    if (!first || !cup_rt_store_ref(self+12u,first,0x02b00008u)) __builtin_trap();
    /* Exact original Object::.ctor is empty. */
    list=cup_progress_ref_list_create(0);
    if (!list || !cup_rt_store_ref(self+12u,list,0x02b00008u)) __builtin_trap();
    array=cup_levels_clone_bound();
    if (!array) __builtin_trap();
    cursor=cup_levels_enumerator_create(array);
    if (!cursor) __builtin_trap();
    /* Original try starts at branch to MoveNext. Local failures leave it
     * through the same finally; managed exception propagation not provided. */
    goto move_next;
body:
    if (!cup_levels_enumerator_current_bits(cursor,&bits)) goto fault;
    entry=cup_rt_new(0x02000413u,12u);
    if (!entry) goto fault;
    cup_private_coin_leaf_06000f08(entry);
    entry[0]=(unsigned char)bits;
    entry[1]=(unsigned char)(bits>>8);
    entry[2]=(unsigned char)(bits>>16);
    entry[3]=(unsigned char)(bits>>24);
    if ((unsigned char *)(__UINTPTR_TYPE__)((u32)self[12]|((u32)self[13]<<8)|((u32)self[14]<<16)|((u32)self[15]<<24))!=list
        || !cup_progress_ref_list_add(0,list,entry)) goto fault;
move_next:
    next=cup_levels_enumerator_move_next(cursor);
    if (next==1) goto body;
    if (next!=0) goto fault;
    goto cleanup;
fault:
    failed=1;
cleanup:
    if (!cup_coin_finally_is_exact_nondisposable(cursor) || failed) __builtin_trap();
    return;
}
unsigned char *cup_new_private_original_coin_manager(void) {
    unsigned char *object=cup_rt_new(0x02000412u,16u);
    if (!object) return 0;
    cup_aot_06000ef7(object);
    return object;
}
"""


def prepare_coin_startup(root, methods_audit, enum_receipt, observed, expected_game=None):
    """Verify raw startup plus both Windows witnesses; return private build units."""

    digests=source_digests(root)
    _,game_path,_=inputs(root)
    need(expected_game is None or Path(expected_game).resolve(strict=True)==game_path.resolve(strict=True),
         "coin_original_game_image_mismatch")
    md=Metadata(game_path)
    try:
        game=aot.read_methods(Path(methods_audit),GAME)
        mono=aot.read_methods(Path(methods_audit),CLR)
        levels=prove_original_levels(md,game,mono)
        raw_enum=read_receipt(enum_receipt)
        raw_current=read_receipt(observed)
        private_unit=render_source(raw_enum,digests,levels.unsigned_order_words)
        proof=prove_original_progress_startup(md,game,mono)
        cursor=prove_levels_enumerator(md,mono)
        payload=prove_progress_payloads(md,md.game.net.mdtables)
        exact_body(md.game,game,0x413,0xf08,".ctor","200001","ldarg.0 call ret",{1:0x0a00018c})
        source=emit_checked(game,proof,cursor,payload,raw_enum,raw_current)
        parent=prove_playerdata_layout(md,md.game.net.mdtables,game)
        fields={f"0x{0x04000000|rid:08x}":parent["fields"][f"0x{0x04000000|rid:08x}"]
                for rid in (0x17e3,0x17e4)}
        binding={"verified_private_coin_native_source":True,"type":OWNER,"payload_bytes":16,
                 "parent_digest":aot.coin_body_digest(game[aot.COIN_PARENT_CTOR]),
                 "callee_digest":aot.coin_body_digest(game[COIN]),
                 "parent_store_offsets":{int(k,16)&0xffffff:v["offset"] for k,v in fields.items()}}
        need(source_digests(root)==digests,"coin_source_changed")
        return binding,fields,source,private_unit
    finally:
        md.close()

def emit_verified(root, methods_audit, enum_receipt, observed):
    """Keep one standalone original test entry point on the full private gate."""
    _,_,source,private_unit=prepare_coin_startup(root,methods_audit,enum_receipt,observed)
    return source,private_unit


def enroll_coin_startup(prepared, fields, refs, object_sizes):
    binding, verified_fields, _, _=prepared
    need(all(fields.get(k)==v for k,v in verified_fields.items())
         and refs.get(aot.COIN_PARENT_OWNER)=="PlayerData" and object_sizes.get(aot.COIN_PARENT_OWNER)==104
         and refs.get(OWNER,"PlayerCoinManager")=="PlayerCoinManager"
         and object_sizes.get(OWNER,16)==16,
         "coin_integration_playerdata_layout_mismatch")
    refs[OWNER]="PlayerCoinManager"
    object_sizes[OWNER]=16
    return binding


def compile_coin_objects(prepared, destination, compiler):
    """Private coin object and source data object for the same runtime image."""
    _,_,source,private_unit=prepared
    p=Path(destination)
    coin,levels=p/"original-coin-progress.o",p/"private-original-levels.o"
    aot.compile_object(source,coin,compiler)
    # Do not leave generated original constants or publicly visible output files.
    native=Path(__file__).with_name("native")
    with tempfile.TemporaryDirectory(dir=p,prefix="private-coin-build-") as temp:
        source_path=Path(temp)/"private-original-levels.c"
        with os.fdopen(os.open(source_path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),"wb") as out:
            out.write(private_unit)
        aot.compile_object(source_path.read_text(encoding="ascii"),levels,[*compiler,"-I"+str(native)])
    return coin,levels
