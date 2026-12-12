"""Verify original Mono List<Source>.RemoveAt and its overlapping Shift."""
from hashlib import sha256

from .cuphead_startup_prefab_source import need
from .cuphead_transform_list_proof import at,exact_body

# Raw bytes are not emitted; these digests pin the exact signed Mono methods.
MONO_METHODS=(
    (0xd4e,"RemoveAt","20010108","e76e2a2a8d79680cfd76333a01ecae9b68af0b4d244c9f89f8cc8c66331ed06c",
     {5:0x0a0000f7,8:0x06003b1c,13:0x0a000120,15:0x0a0000f2,17:0x0a0000f7,19:0x06000432,
      22:0x0a000103,25:0x0a000103}),
    (0xd42,"Shift","2002010808","3605f9bc1c7388e9400dca553fc2320d8ed8ae9f5ea6164298904227f01159f0",
     {9:0x0a0000f7,12:0x0a0000f2,15:0x0a0000f2,20:0x0a0000f7,23:0x06000436,
      26:0x0a0000f7,29:0x0a0000f7,34:0x0a0000f2,36:0x0a0000f7,39:0x06000432}),
)


def verify_archived_mono(methods):
    for rid,name,sig,digest,_ in MONO_METHODS:
        row=methods[0x06000000|rid]
        need(tuple(row.get(k) for k in ("assembly","type","name","signature_hex","body_status",
                                       "is_static","exception_handlers"))==
             ("mscorlib.dll","System.Collections.Generic.List`1",name,sig,"decoded",False,[]) and
             sha256(bytes.fromhex("".join(op["bytes"] for op in row["instructions"]))).hexdigest()==digest,
             "boot_audio_source_remove_mono_unverified")


def prove(md,mono_methods):
    from .cuphead_playerdata_layout import signed_mscorlib
    from .cuphead_playerdata_list_proof import check_member,prove_mono_storage
    verify_archived_mono(mono_methods)
    t=md.game.net.mdtables
    check_member(t,0x602,"RemoveAt","20010108","15120501128f2c")
    core_list,tables=signed_mscorlib(md,at(t,"TypeRef",1),"System.Collections.Generic.List`1")
    mono=md.load(md.directory/"mscorlib.dll")
    need(core_list is at(tables,"TypeDef",0x10e) and mono.net.mdtables is tables,
         "boot_audio_source_remove_mono_unverified")
    prove_mono_storage(mono,mono_methods)
    for rid,name,sig,_,edges in MONO_METHODS:
        exact_body(mono,mono_methods,0x10e,rid,name,sig,edges=edges)


def verify_native(mono_methods,compiler):
    from .cuphead_player_template_native import run_private_arm11
    verify_archived_mono(mono_methods)
    run_private_arm11(r"""
#include "cuphead_object_arena.h"
#include "cuphead_progress_ref_list.h"
static _Alignas(8) unsigned char arena[32768];
int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    const enum CupProgressRefKind kind=CUP_BOOT_NOISE_SOURCE_LIST;
    unsigned char *a=cup_rt_new(0x020003cbu,12),*b=cup_rt_new(0x020003cbu,12),*c=cup_rt_new(0x020003cbu,12);
    unsigned char *rows[]={a,0,b,c};
    static const CupBootObservedListState input={4,8,0xffffffffu,0};
    unsigned char *list=cup_boot_noise_import_list(kind,g,&input,rows),*out=0;
    unsigned char *not_observed=cup_progress_ref_list_create(kind);
    CupProgressRefListState before,after;
    if (!list || !a || !b || !c || !not_observed ||
        !cup_progress_ref_list_add(kind,not_observed,a) ||
        cup_boot_noise_source_remove_at(not_observed,0) ||
        cup_boot_noise_source_remove_at(list,4) ||
        !cup_progress_ref_list_state(kind,list,&before) || before.size!=4 || before.version!=0xffffffffu ||
        !cup_boot_noise_source_remove_at(list,1) ||
        !cup_progress_ref_list_get(kind,list,0,&out) || out!=a ||
        !cup_progress_ref_list_get(kind,list,1,&out) || out!=b ||
        !cup_progress_ref_list_get(kind,list,2,&out) || out!=c ||
        !cup_progress_ref_list_state(kind,list,&after) || after.size!=3 || after.capacity!=8 ||
        after.version || after.items!=before.items) return 2;
    unsigned char *tail=cup_rt_array_reference_slot(after.items,CUP_BOOT_NOISE_SOURCE_ARRAY_TAG,3);
    if (!tail || tail[0] || tail[1] || tail[2] || tail[3] ||
        !cup_boot_noise_source_remove_at(list,2) ||
        !cup_boot_noise_source_remove_at(list,0) ||
        !cup_boot_noise_source_remove_at(list,0) ||
        cup_boot_noise_source_remove_at(list,0) ||
        !cup_progress_ref_list_state(kind,list,&after) || after.size || after.capacity!=8 || after.version!=3 ||
        !cup_progress_ref_list_add(kind,list,b) ||
        !cup_progress_ref_list_get(kind,list,0,&out) || out!=b ||
        !cup_rt_bind_arena(arena,sizeof arena) || cup_boot_noise_source_remove_at(list,0)) return 3;
    return 0;
}
""",compiler,extra_sources=("cuphead_progress_ref_list.c",))
