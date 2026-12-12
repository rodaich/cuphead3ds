"""Private ARM11 binding of the observed original startup audio query.

The code is scoped to a freshly reconstructed registered original prefab. It
does not set global GetComponent order or create an audio output service.
"""
from pathlib import Path
import os
import shutil
import sys
from tempfile import TemporaryDirectory


def prepare_native_code(player, authored, *, host_cc="python -m ziglang cc"):
    """Prove the original callback and actual layouts before weaving the DLL."""
    from .cuphead_arm11_aot import read_methods
    from .cuphead_boot_noise_awake import emit,prove
    from .cuphead_boot_noise_structure import native_plan
    from .cuphead_collision_layout import Metadata
    from .cuphead_deep_scan import scan_managed_assemblies
    from .cuphead_original_boot_scene import file_sha
    from .cuphead_playerinput_layout import playerinput_layout_from_metadata
    from .cuphead_prefab_engine_abi import probe_native_prefab_engine_sizes
    from .cuphead_stage_managed_storage import RawStorage
    from .cuphead_startup_prefab_source import GAME,data_directory,need

    assembly=data_directory(player)/"Managed"/GAME
    digest=authored["source_sha"]
    need(file_sha(assembly)==digest,"boot_audio_original_metadata_mismatch")
    with TemporaryDirectory(prefix="cuphead-audio-private-il-") as t:
        tmp=Path(t)
        origin=tmp/"original"
        origin.mkdir()
        shutil.copyfile(assembly,origin/GAME)
        scan=scan_managed_assemblies(origin,tmp)
        game=read_methods(tmp/scan["il_dump"],GAME)
    md=Metadata(assembly)
    try:
        canon=playerinput_layout_from_metadata(md,digest)
        def size(name,tag):
            row=RawStorage(md,digest).build((GAME,"",name),(canon,))["authoritative_component"]
            need(row["typedef_token"]==tag and row["inherits_verified_engine_monobehaviour"],
                 "boot_audio_original_metadata_mismatch")
            return row["instance_payload_bytes"]
        prove(md,game)
        sizes=probe_native_prefab_engine_sizes(host_cc)
        leaf=authored["noise"]["leaf"]
        structure=native_plan(leaf,sizes["GameObject"],sizes["Transform"],
                              size("AudioNoiseHandler",0x020003ce),size("AudioManagerComponent",0x020003c9))
        need(file_sha(assembly)==digest,"boot_audio_original_metadata_mismatch")
        from .cuphead_boot_noise_manager import emit_group_plan,emit_source_storage,prove_source_storage
        managed=emit_group_plan(leaf,authored["noise"]["manager_authored"])
        fields=emit_source_storage(prove_source_storage(md,game,digest))
        return emit(game)+structure+managed+fields
    finally:
        md.close()


def emit_selection(leaf,slot):
    from .cuphead_startup_prefab_source import need
    kinds=leaf["kinds"][0]
    need(type(slot) is int and 0<=slot<len(kinds) and kinds[slot]=="AudioSource" and
         kinds.count("AudioSource")>=2,"boot_audio_original_slot_unverified")
    return r'''
#include "cuphead_unity_objects.h"
#include "cuphead_scene_membership.h"
enum { NOISE_OBSERVED_AUDIO=@SLOT@ };

int cup_aot_boot_noise_awake_observed(uint32_t g,unsigned char *actor,
    unsigned char *const *owners,uint32_t owner_count,
    unsigned char *const *parts,uint32_t part_count)
{
    if (!g || g!=cup_rt_generation() || !owners || !parts ||
        owner_count!=NOISE_OWNERS || part_count!=NOISE_COMPONENTS || actor!=parts[NOISE_ACTOR] ||
        !cup_u_match_registered_forest(g,owners,owner_count,parts,part_count)) return 0;
    const CupPrefabComponentSpec *spec=&noise_components[NOISE_OBSERVED_AUDIO];
    unsigned char *root=parts[NOISE_TR], *audio=parts[NOISE_OBSERVED_AUDIO], *owner=0;
    if (spec->owner_index!=0u || spec->exact_native_tag!=CUP_NATIVE_AUDIO_SOURCE ||
        !cup_rt_matches_payload(audio,CUP_NATIVE_AUDIO_SOURCE,spec->payload_bytes) ||
        !cup_u_read_component_gameobject(audio,&owner) || owner!=owners[0] ||
        !cup_u_scene_contains_live(g,audio,CUP_NATIVE_AUDIO_SOURCE,root)) return 0;
    return noise_awake(actor,audio);
}
'''.replace("@SLOT@",str(slot))



def emit_source_lists(rows,leaf,authored):
    """Bind observed list storage to actual typed Source rows and child refs."""
    from .cuphead_boot_noise_manager import compile_group_plan
    from .cuphead_startup_prefab_source import need
    spans,_,_,_,sources,groups,_=compile_group_plan(leaf,authored)
    expected={("bgmSources",):spans[0],("bgmAlternates",):spans[1]}
    for name,span in zip(("sounds","bgmPlaylist"),spans[2:]):
        for i in range(span[1]):
            expected[(name,i,"sources")]=groups[span[0]+i][0]
    seen=set()
    rendered=[]
    for row in rows:
        path=tuple(row["path"])
        if path in (("sounds",),("bgmPlaylist",)):
            continue
        label="boot_audio_source_list_plan_unverified"
        need(path in expected and path not in seen,label)
        seen.add(path)
        first,count=expected[path]
        cap,version,storage,empty=(row[k] for k in ("capacity","version_bits","backing_identity","shared_empty"))
        need(row["size"]==count and type(cap) is int and count<=cap<=256 and
             type(version) is int and 0<=version<=0xffffffff and type(storage) is int and
             0<=storage<256 and type(empty) is bool and (not empty or cap==0),label)
        rendered.append(f"{{ {first}u,{{{count}u,{cap}u,{version}u,{int(empty)}u}}, {storage}u }}")
    need(seen==set(expected) and sum(n for _,n in expected.values())==len(sources),
         "boot_audio_source_list_plan_unverified")
    return r"""
#define VERIFY_NATIVE_NOISE_SOURCE_ROWS 1
#include "cuphead_progress_ref_list.h"
typedef struct { uint32_t first; CupBootObservedListState state; uint32_t backing; } OriginalSourceList;
static const OriginalSourceList original_source_lists[]={@ROWS@};
static CupBootNoiseGroupBindings original_group_bindings;
static CupBootNoiseSourceObjects original_sources;
static unsigned char *original_backings[256];

static uint32_t original_word(const unsigned char *p)
{
    return p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24);
}
static int check_original_noise_source_lists(uint32_t g,unsigned char **owners,unsigned char **parts)
{
    if (!cup_boot_noise_bind_group_plan(g,owners,NOISE_OWNERS,parts,NOISE_COMPONENTS,&original_group_bindings) ||
        !cup_boot_noise_restore_source_rows(&original_group_bindings,&original_sources) ||
        original_sources.count!=noise_group_plan.source_count) return 0;
    for (uint32_t i=0;i<sizeof original_source_lists/sizeof original_source_lists[0];++i) {
        const OriginalSourceList *p=&original_source_lists[i];
        const enum CupProgressRefKind kind=CUP_BOOT_NOISE_SOURCE_LIST;
        unsigned char *rows=cup_boot_noise_import_list(kind,g,&p->state,original_sources.rows+p->first);
        CupProgressRefListState got;
        if (!rows || !cup_progress_ref_list_state(kind,rows,&got) ||
            got.size!=p->state.size || got.capacity!=p->state.capacity || got.version!=p->state.version)
            return 0;
        for (uint32_t j=0;j<256u;++j)
            if (original_backings[j]==got.items && j!=p->backing) return 0;
        if (original_backings[p->backing] && original_backings[p->backing]!=got.items) return 0;
        original_backings[p->backing]=got.items;
        for (uint32_t j=0;j<got.size;++j) {
            const uint32_t k=p->first+j;
            unsigned char *item=0;
            if (!cup_progress_ref_list_get(kind,rows,j,&item) || item!=original_sources.rows[k] ||
                !cup_rt_matches_payload(item,0x020003cbu,noise_source_layout.bytes) ||
                original_word(item+noise_source_layout.audio)!=(uint32_t)(uintptr_t)original_group_bindings.audio[k] ||
                item[noise_source_layout.no_loop]!=noise_group_sources[k].no_loop) return 0;
        }
    }
    return 1;
}
""".replace("@ROWS@",",\n".join(rendered))


def verify_native_selection(source,leaf,slot,compiler=None,*,list_proof=""):
    from .cuphead_player_template_native import run_private_arm11
    arch="-mcpu=mpcore" if compiler is None else "-march=armv6k"
    compiler=compiler or (sys.executable,"-m","ziglang","cc","-target","arm-freestanding-eabihf")
    code=source+emit_selection(leaf,slot)+list_proof+r'''
static _Alignas(8) unsigned char arena[262144];
static unsigned char *owners[NOISE_OWNERS],*parts[NOISE_COMPONENTS],*packets[NOISE_AUDIO_COUNT];
static CupSceneMembershipComponent membership[NOISE_COMPONENTS];

int main(void)
{
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 1;
    const uint32_t g=cup_rt_generation();
    if (!cup_u_scene_membership_open(g,0,0) ||
        !cup_boot_noise_materialize_structure(g,owners,NOISE_OWNERS,parts,NOISE_COMPONENTS,packets,NOISE_AUDIO_COUNT))
        return 2;
    unsigned char *actor=parts[NOISE_ACTOR],*root=parts[NOISE_TR],*cur=0;
    if (cup_aot_boot_noise_awake_observed(g,actor,owners,NOISE_OWNERS,parts,NOISE_COMPONENTS) ||
        !cup_aot_boot_noise_read_current(&cur) || cur) return 3;
    for (uint32_t i=0;i<NOISE_COMPONENTS;++i) {
        membership[i].component=parts[i];
        membership[i].transform=cup_u_get_transform(owners[noise_components[i].owner_index],CUP_NATIVE_TRANSFORM);
    }
    if (!cup_u_scene_membership_admit(g,root,membership,NOISE_COMPONENTS) ||
        !cup_u_scene_membership_set_complete(g,1)) return 4;
    uint32_t other=UINT32_MAX;
    for (uint32_t i=0;i<NOISE_AUDIO_COUNT;++i) {
        uint32_t j=noise_audio_slots[i];
        if (j!=NOISE_OBSERVED_AUDIO && noise_components[j].owner_index==0) { other=j; break; }
    }
    if (other==UINT32_MAX) return 5;
    unsigned char *selected=parts[NOISE_OBSERVED_AUDIO],*wrong=parts[other];
    parts[NOISE_OBSERVED_AUDIO]=wrong; parts[other]=selected;
    if (cup_aot_boot_noise_awake_observed(g,actor,owners,NOISE_OWNERS,parts,NOISE_COMPONENTS) ||
        !cup_aot_boot_noise_read_current(&cur) || cur) return 6;
    parts[NOISE_OBSERVED_AUDIO]=selected; parts[other]=wrong;
    if (!cup_aot_boot_noise_awake_observed(g,actor,owners,NOISE_OWNERS,parts,NOISE_COMPONENTS) ||
        !cup_aot_boot_noise_read_current(&cur) || cur!=actor ||
        !cup_u_scene_membership_is_persistent(g,owners[0])) return 7;
    uint32_t value=2;
    if (!cup_u_read_monobehaviour_use_gui_layout(actor,&value) || value) return 8;
    for (uint32_t i=0;i<NOISE_AUDIO_COUNT;++i) {
        uint32_t j=noise_audio_slots[i];
        const int set=cup_u_audio_source_read_ignore_listener_pause(parts[j],&value);
        if (j==NOISE_OBSERVED_AUDIO ? (!set || value!=1u) : set) return 9;
    }
#ifdef VERIFY_NATIVE_NOISE_SOURCE_ROWS
    if (!check_original_noise_source_lists(g,owners,parts)) return 11;
#endif
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        cup_aot_boot_noise_awake_observed(g,actor,owners,NOISE_OWNERS,parts,NOISE_COMPONENTS)) return 10;
    return 0;
}
'''
    with TemporaryDirectory(prefix="cuphead-private-noise-abi-") as tmp:
        env=os.environ.copy()
        env.update(ZIG_GLOBAL_CACHE_DIR=str(Path(tmp)/"global"),ZIG_LOCAL_CACHE_DIR=str(Path(tmp)/"local"))
        run_private_arm11(code,compiler,architecture=arch,compile_env=env,extra_sources=(
            "cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c",
            "cuphead_managed_string.c","cuphead_unity_audio_source_state.c","cuphead_unity_audio_curves.c",
            "cuphead_scene_membership.c","cuphead_boot_noise_group_source.c",
            "cuphead_progress_ref_list.c"))
