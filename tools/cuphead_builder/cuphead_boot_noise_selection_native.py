"""Private ARM11 binding of the observed original startup audio query.

The code is scoped to a freshly reconstructed registered original prefab. It
does not set global GetComponent order or create an audio output service.
"""
from pathlib import Path
import os
import shutil
import sys
from tempfile import TemporaryDirectory


def prepare_native_code(player, authored, *, snapshot_out=None):
    """Prove the original callback and actual layouts before weaving the DLL."""
    from .cuphead_arm11_aot import read_methods
    from .cuphead_boot_noise_awake import emit,prove
    from .cuphead_boot_noise_structure import native_plan
    from .cuphead_collision_layout import Metadata
    from .cuphead_deep_scan import scan_managed_assemblies
    from .cuphead_original_boot_scene import file_sha
    from .cuphead_playerinput_layout import playerinput_layout_from_metadata
    from .cuphead_stage_managed_storage import RawStorage
    from .cuphead_startup_prefab_source import GAME,data_directory,need

    def checkpoint(phase):
        print(f"Original boot audio native prepare: phase={phase}",flush=True)

    checkpoint("original_identity")
    assembly=data_directory(player)/"Managed"/GAME
    digest=authored["source_sha"]
    need(file_sha(assembly)==digest,"boot_audio_original_metadata_mismatch")
    checkpoint("private_cil_scan")
    with TemporaryDirectory(prefix="cuphead-audio-private-il-") as t:
        tmp=Path(t)
        origin=tmp/"original"
        origin.mkdir()
        shutil.copyfile(assembly,origin/GAME)
        scan=scan_managed_assemblies(origin,tmp)
        game=read_methods(tmp/scan["il_dump"],GAME)
    if snapshot_out is not None:
        from .cuphead_start_fx_order import prepare as prepare_fx
        try:
            count=prepare_fx(snapshot_out.parent,player,game,digest)
        except (OSError,ValueError,KeyError,TypeError,AttributeError,ImportError):
            print("Original first Start FX private source: phase=unverified")
        else:
            print(f"Original first Start FX private source: textures={count} order_verified=false")
    checkpoint("raw_metadata")
    md=Metadata(assembly)
    try:
        canon=playerinput_layout_from_metadata(md,digest)
        def size(name,tag):
            row=RawStorage(md,digest).build((GAME,"",name),(canon,))["authoritative_component"]
            need(row["typedef_token"]==tag and row["inherits_verified_engine_monobehaviour"],
                 "boot_audio_original_metadata_mismatch")
            return row["instance_payload_bytes"]
        checkpoint("exact_original_callback")
        prove(md,game)
        checkpoint("arm32_prefab_layout")
        leaf=authored["noise"]["leaf"]
        # The ARM11 harness cross-checks each wrapper against the actual
        # native constructor before using them, without a host C toolchain.
        structure=native_plan(leaf,4,4,
                              size("AudioNoiseHandler",0x020003ce),size("AudioManagerComponent",0x020003c9))
        need(file_sha(assembly)==digest,"boot_audio_original_metadata_mismatch")
        from .cuphead_boot_noise_manager import (emit_group_plan,emit_source_storage,prove_source_storage,
                                                  emit_manager_snapshot_layout,prove_manager_snapshot_layout)
        checkpoint("authored_group_references")
        managed=emit_group_plan(leaf,authored["noise"]["manager_authored"])
        checkpoint("raw_managed_source")
        fields=emit_source_storage(prove_source_storage(md,game,digest))
        if snapshot_out is not None:
            checkpoint("raw_manager_snapshot")
            reasons={"boot_noise_snapshot_type_unverified","boot_noise_snapshot_object_unverified",
                     "boot_noise_snapshot_fields_unverified","boot_noise_snapshot_manager_unverified",
                     "boot_noise_snapshot_offsets_unverified","boot_noise_snapshot_layout_unverified",
                     "boot_noise_manager_wrong_type","boot_noise_manager_wrong_field",
                     "boot_noise_manager_wrong_audio_type","boot_noise_manager_wrong_awake",
                     "boot_noise_snapshot_channel_unverified","managed_storage_field_shape_unverified"}
            try:
                snapshot=emit_manager_snapshot_layout(prove_manager_snapshot_layout(md,game,digest))
            except (ValueError,KeyError,TypeError,AttributeError) as error:
                reason=str(error)
                if isinstance(error,KeyError) and error.args==("0x0400160e",):
                    reason="boot_noise_snapshot_channel_unverified"
                print("Original boot audio native manager layout: phase="+
                      (reason if reason in reasons else "snapshot_unverified"))
            else:
                with snapshot_out.open("x",encoding="ascii") as out:
                    out.write(snapshot)
                print("Original boot audio native manager layout: phase=verified")
        if snapshot_out is not None:
            from .cuphead_boot_noise_source_init import prove_deferred_query,emit as emit_source_init
            try:
                prove_deferred_query(md,game)
            except (ValueError,KeyError,TypeError,AttributeError):
                print("Original boot audio deferred metadata: phase=unverified")
            else:
                with snapshot_out.with_name("startup-audio-source-init.private.c").open("x",encoding="ascii") as out:
                    out.write(emit_source_init(game))
                print("Original boot audio deferred metadata: phase=verified")
            from .cuphead_boot_noise_group_init import prove as prove_group_init,emit as emit_group_init
            try:
                prove_group_init(md,game)
            except (ValueError,KeyError,TypeError,AttributeError) as exc:
                reason=str(exc)
                phases={"boot_audio_group_init_body_unverified","boot_audio_group_init_eh_unverified",
                        "boot_audio_group_init_metadata_unverified","playerdata_list_wrong_closed_member",
                        "pause_enumerator_original_signed_mono_body_unverified"}
                print("Original boot audio group metadata: phase="+(reason if reason in phases else "unverified"))
            else:
                with snapshot_out.with_name("startup-audio-group-init.private.c").open("x",encoding="ascii") as out:
                    out.write(emit_group_init())
                print("Original boot audio group metadata: phase=verified")
            from .cuphead_boot_audio_mixer_resource import original_links
            try:
                _,_,groups=original_links(md,game,data_directory(player))
            except (ValueError,KeyError,TypeError,AttributeError,OSError,ImportError) as exc:
                phase=str(exc)
                allowed={"mixer_resource_table","mixer_resource_component","mixer_resource_group_graph",
                         "boot_mixer_resource_metadata_unverified"}
                print("Original boot audio mixer resource: phase="+(phase if phase in allowed else "unverified"))
            else:
                print("Original boot audio mixer resource: phase=verified assigned_groups="+
                      str(sum(x is not None for x in groups))+" set_channels=false playback=false")
                from .cuphead_boot_audio_set_channels import prove as prove_channels,emit as emit_channels
                try:
                    prove_channels(md,game)
                except (ValueError,KeyError,TypeError,AttributeError):
                    print("Original boot audio channel metadata: phase=unverified")
                else:
                    print("Original boot audio channel metadata: phase=verified")
                    try:
                        code=emit_channels(groups,authored["noise"]["audio_assets"],leaf,
                                           authored["noise"]["manager_authored"])
                    except (ValueError,KeyError,TypeError,AttributeError):
                        print("Original boot audio channel plan: phase=unverified")
                    else:
                        with snapshot_out.with_name("startup-audio-channels.private.c").open("x",encoding="ascii") as out:
                            out.write(code)
                        print("Original boot audio channel plan: phase=verified")
            root_awake=snapshot_out.with_name("startup-audio-pre-events.private.c")
            required=(snapshot_out,snapshot_out.with_name("startup-audio-group-init.private.c"),
                      snapshot_out.with_name("startup-audio-channels.private.c"))
            if all(p.is_file() for p in required):
                from .cuphead_boot_audio_awake_prefix import (dictionary_offset,emit as emit_awake,
                                                            emit_base_entry,prove as prove_awake)
                try:
                    prove_awake(md,game)
                except (ValueError,KeyError,TypeError,AttributeError) as exc:
                    phase=str(exc)
                    print("Original boot audio awake prefix metadata: phase="+
                          (phase if phase in ("boot_audio_awake_body_unverified","boot_audio_awake_prefix_metadata_unverified",
                                              "playerdata_list_wrong_closed_member","transform_list_wrong_original_method")
                           else "unverified"))
                else:
                    print("Original boot audio awake prefix metadata: phase=verified")
                    try:
                        prefix=emit_awake(authored["noise"]["manager_authored"],dictionary_offset(md,digest))+emit_base_entry(game)
                    except (ValueError,KeyError,TypeError,AttributeError):
                        print("Original boot audio awake prefix plan: phase=unverified")
                    else:
                        with root_awake.open("x",encoding="ascii") as out:
                            out.write(prefix)
                        print("Original boot audio awake prefix plan: phase=verified")
            from .cuphead_boot_audio_predicate_list import prove as prove_predicates
            try:
                prove_predicates(md,game)
            except (ValueError,KeyError,TypeError,AttributeError) as exc:
                phase=str(exc)
                print("Original boot audio predicate list: phase="+
                      (phase if phase in ("boot_audio_predicate_list_archive_unverified",
                                          "boot_audio_predicate_list_metadata_unverified",
                                          "playerdata_list_wrong_closed_member")
                       else "unverified"))
            else:
                with snapshot_out.with_name("startup-audio-predicate-list.private.ok").open("xb") as out:
                    out.write(b"verified\n")
                print("Original boot audio predicate list: phase=verified")
            from .cuphead_boot_audio_event_sites import prove as prove_events,prove_loader_completion
            try:
                event_plan=prove_events(md,game)
            except (ValueError,KeyError,TypeError,AttributeError,StopIteration) as exc:
                reason=str(exc)
                allowed={"boot_audio_events_body_unverified","boot_audio_event_core_unverified",
                         "boot_audio_event_cas_unverified","boot_audio_event_action_unverified",
                         "boot_audio_event_callback_unverified","boot_audio_event_accessor_unverified",
                         "boot_audio_event_delegate_unverified","boot_audio_event_callback_abi_unverified",
                         "boot_audio_event_slot_count_unverified","transform_list_original_branch_changed",
                         "transform_list_wrong_original_branch","transform_list_wrong_original_operand",
                         "transform_list_original_body_disagrees_with_audit"}
                print("Original boot audio event sites: phase="+(reason if reason in allowed else "unverified"))
            else:
                import json
                with snapshot_out.with_name("startup-audio-event-sites.private.json").open("x",encoding="ascii") as out:
                    json.dump(event_plan,out,separators=(",",":"))
                print("Original boot audio event sites: phase=verified sites="+str(len(event_plan)))
                try:
                    prove_loader_completion(md,game,event_plan)
                except (ValueError,KeyError,TypeError,AttributeError):
                    print("Original boot audio loader event metadata: phase=unverified")
                else:
                    with snapshot_out.with_name("startup-audio-loader-event.private.ok").open("xb") as out:
                        out.write(b"verified\n")
                    print("Original boot audio loader event metadata: phase=verified")
                    from .cuphead_boot_audio_bgm import prove as prove_bgm,emit as emit_bgm
                    try:
                        prove_bgm(md,game)
                    except (ValueError,KeyError,TypeError,AttributeError):
                        print("Original boot audio BGM metadata: phase=unverified")
                    else:
                        with snapshot_out.with_name("startup-audio-bgm.private.c").open("x",encoding="ascii") as out:
                            out.write(emit_bgm(game))
                        print("Original boot audio BGM metadata: phase=verified")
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
    need(len(expected)<=128,"boot_audio_source_list_plan_unverified")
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



def emit_manager_snapshot(rows,leaf,authored):
    """Materialize the verified pre-Awake values, but do not invoke Awake."""
    from .cuphead_startup_prefab_source import need
    by_path={tuple(row["path"]):row for row in rows}
    label="boot_audio_full_snapshot_plan_unverified"
    need(len(by_path)==len(rows),label)
    plan=emit_source_lists(rows,leaf,authored)
    def storage(path,count):
        r=by_path[path]
        cap,version,empty=(r[k] for k in ("capacity","version_bits","shared_empty"))
        need(type(cap) is int and count==r["size"] and count<=cap<=256 and type(version) is int and
             0<=version<=0xffffffff and type(empty) is bool and (not empty or cap==0),label)
        return "{"+",".join(f"{v}u" for v in (count,cap,version,int(empty)))+"}"
    top=[storage((key,),len(authored[key])) for key in ("sounds","bgmPlaylist")]
    ids=[by_path[(key,)]["backing_identity"] for key in ("sounds","bgmPlaylist")]
    need(all(type(i) is int and 0<=i<256 for i in ids),label)
    source_paths=[tuple(row["path"]) for row in rows if tuple(row["path"]) not in (("sounds",),("bgmPlaylist",))]
    expected=[("bgmSources",),("bgmAlternates",),*((k,i,"sources") for k in ("sounds","bgmPlaylist")
              for i in range(len(authored[k])))]
    need(source_paths==expected,label)
    return plan.replace('static unsigned char *original_backings[256];',
        'static unsigned char *original_backings[256],*original_lists[128];').replace(
        'original_backings[p->backing]=got.items;',
        'original_backings[p->backing]=got.items; original_lists[i]=rows;')+r"""
#define VERIFY_NATIVE_NOISE_MANAGER 1
static const CupBootObservedListState original_group_states[]={@TOP@};
static const uint32_t original_group_ids[]={@IDS@};

static void store_noise_word(unsigned char *p,uint32_t value)
{
    for (uint32_t i=0;i<4u;++i) p[i]=(unsigned char)(value>>(8u*i));
}

static int publish_original_manager(uint32_t g)
{
    const uint32_t group_tag=0x020003cau,manager_tag=0x020003c9u;
    unsigned char *manager=original_group_bindings.manager;
    const uint32_t *m=noise_manager_fields,*f=noise_group_fields;
    const CupBootNoiseGroupPlan *p=&noise_group_plan;
    unsigned char *groups[CUP_BOOT_NOISE_GROUP_MAX_GROUPS],*top[2]={0,0};
    if (original_group_bindings.generation!=g || g!=cup_rt_generation() ||
        !cup_rt_matches_payload(manager,manager_tag,m[0])) return 0;
    for (uint32_t i=1;i<=5u;++i)
        if (original_word(manager+m[i])) return 0;
    if (manager[m[6]] || manager[m[7]]) return 0;
    for (uint32_t i=0;i<p->group_count;++i) {
        const CupBootNoiseGroupRow *r=p->groups+i;
        if (original_group_bindings.emission[i]) return 0;
        unsigned char *s=cup_rt_new_serialized_string(p->keys+r->key.first,r->key.count);
        unsigned char *item=cup_rt_new(group_tag,f[0]);
        if (!s || !item || !original_lists[2u+i] ||
            !cup_rt_store_ref(item+f[1],original_lists[2u+i],CUP_BOOT_NOISE_SOURCE_LIST_TAG) ||
            !cup_rt_store_ref(item+f[3],s,CUP_MANAGED_STRING_TAG)) return 0;
        uint32_t count=0;
        if (!cup_rt_string_length(s,&count) || count!=r->key.count) return 0;
        for (uint32_t j=0;j<count;++j) {
            uint16_t unit=0;
            if (!cup_rt_string_char_at(s,j,&unit) || unit!=p->keys[r->key.first+j]) return 0;
        }
        store_noise_word(item+f[2],r->trigger);
        item[f[4]]=(unsigned char)r->is_playing;
        item[f[6]]=(unsigned char)r->activated_manually;
        item[f[7]]=(unsigned char)r->is_faded_out;
        store_noise_word(item+f[8],r->volume);
        groups[i]=item;
    }
    const CupBootNoiseSpan spans[]={p->sounds,p->playlist};
    for (uint32_t i=0;i<2u;++i) {
        const CupBootObservedListState *expected=original_group_states+i;
        const enum CupProgressRefKind kind=CUP_BOOT_NOISE_SOUND_GROUP_LIST;
        top[i]=cup_boot_noise_import_list(kind,g,expected,groups+spans[i].first);
        CupProgressRefListState got;
        if (!top[i] || !cup_progress_ref_list_state(kind,top[i],&got) ||
            got.size!=expected->size || got.capacity!=expected->capacity || got.version!=expected->version) return 0;
        uint32_t id=original_group_ids[i];
        for (uint32_t j=0;j<256u;++j)
            if (original_backings[j]==got.items && j!=id) return 0;
        if (original_backings[id] && original_backings[id]!=got.items) return 0;
        original_backings[id]=got.items;
        for (uint32_t j=0;j<got.size;++j) {
            unsigned char *item=0;
            if (!cup_progress_ref_list_get(kind,top[i],j,&item) || item!=groups[spans[i].first+j]) return 0;
        }
    }
    if (cup_rt_typeof(original_lists[0])!=CUP_BOOT_NOISE_SOURCE_LIST_TAG ||
        cup_rt_typeof(original_lists[1])!=CUP_BOOT_NOISE_SOURCE_LIST_TAG ||
        cup_rt_typeof(top[0])!=CUP_BOOT_NOISE_SOUND_GROUP_LIST_TAG ||
        cup_rt_typeof(top[1])!=CUP_BOOT_NOISE_SOUND_GROUP_LIST_TAG) return 0;
    /* All targets were type-checked, allocated and filled above. No callbacks
       or failing allocations happen inside this manager publication. */
    store_noise_word(manager+m[1],p->channel);
    store_noise_word(manager+m[2],(uint32_t)(uintptr_t)original_lists[0]);
    store_noise_word(manager+m[3],(uint32_t)(uintptr_t)original_lists[1]);
    store_noise_word(manager+m[4],(uint32_t)(uintptr_t)top[0]);
    store_noise_word(manager+m[5],(uint32_t)(uintptr_t)top[1]);
    manager[m[6]]=(unsigned char)p->autoplay;
    manager[m[7]]=(unsigned char)p->autoplay_playlist;
    return original_word(manager+m[4])==(uint32_t)(uintptr_t)top[0] &&
           original_word(manager+m[5])==(uint32_t)(uintptr_t)top[1];
}
""".replace("@TOP@",",".join(top)).replace("@IDS@",",".join(str(i) for i in ids))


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
    static const uint16_t witness_name[]={0x0057u};
    unsigned char *name=cup_rt_intern_string(witness_name,1u);
    unsigned char *probe=cup_u_create_named_gameobject(name);
    unsigned char *probe_transform=cup_u_get_transform(probe,CUP_NATIVE_TRANSFORM);
    uint32_t owner_bytes=0,transform_bytes=0;
    if (!cup_rt_read_payload_size(probe,CUP_NATIVE_GAMEOBJECT,&owner_bytes) ||
        !cup_rt_read_payload_size(probe_transform,CUP_NATIVE_TRANSFORM,&transform_bytes)) return 13;
    for (uint32_t i=0;i<NOISE_OWNERS;++i)
        if (noise_owners[i].payload_bytes!=owner_bytes) return 13;
    for (uint32_t i=0;i<NOISE_COMPONENTS;++i)
        if (noise_components[i].exact_native_tag==CUP_NATIVE_TRANSFORM &&
            noise_components[i].payload_bytes!=transform_bytes) return 13;
    if (!cup_rt_bind_arena(arena,sizeof arena)) return 13;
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
#ifdef VERIFY_NATIVE_NOISE_MANAGER
    if (!publish_original_manager(g) || publish_original_manager(g)) return 12;
#endif
#ifdef VERIFY_NATIVE_NOISE_AWAKE_BASE
    unsigned char *manager=original_group_bindings.manager;
    if (enter_observed_manager_awake(0) || enter_observed_manager_awake(g+1u) ||
        cup_u_read_monobehaviour_use_gui_layout(manager,&value) ||
        !enter_observed_manager_awake(g) ||
        !cup_u_read_monobehaviour_use_gui_layout(manager,&value) || value!=0u) return 19;
#endif
#ifdef VERIFY_NATIVE_NOISE_SET_CHANNELS
    if (!verify_observed_set_channels(g,parts)) return 16;
#endif
#ifdef VERIFY_NATIVE_NOISE_GROUP_INIT
    if (!verify_observed_group_init(g,parts)) return 15;
#endif
#ifdef VERIFY_NATIVE_NOISE_AWAKE_PREFIX
    if (!finish_observed_awake_lists(g,parts)) return 17;
#endif
#ifdef VERIFY_NATIVE_NOISE_EVENT_REGISTRATION
    if (!verify_observed_event_registration(g)) return 18;
#endif
#ifdef VERIFY_NATIVE_BGM_NO_TRACK
    if (!verify_no_track_bgm_callbacks(g)) return 22;
#endif
#ifdef VERIFY_NATIVE_LOADER_EVENT_CONTRACT
    if (!verify_loader_event_contract(g)) return 21;
#endif
#ifdef VERIFY_NATIVE_NOISE_SOURCE_INIT_TRUE
    if (!verify_observed_source_init_true(g,owners,parts)) return 14;
#endif
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        cup_aot_boot_noise_awake_observed(g,actor,owners,NOISE_OWNERS,parts,NOISE_COMPONENTS)) return 10;
#ifdef VERIFY_NATIVE_NOISE_AWAKE_BASE
    if (enter_observed_manager_awake(g) || enter_observed_manager_awake(cup_rt_generation())) return 20;
#endif
    return 0;
}
'''
    with TemporaryDirectory(prefix="cuphead-private-noise-abi-") as tmp:
        env=os.environ.copy()
        env.update(ZIG_GLOBAL_CACHE_DIR=str(Path(tmp)/"global"),ZIG_LOCAL_CACHE_DIR=str(Path(tmp)/"local"))
        run_private_arm11(code,compiler,architecture=arch,compile_env=env,extra_sources=(
            "cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c",
            "cuphead_managed_string.c","cuphead_unity_audio_source_state.c","cuphead_unity_audio_curves.c",
            "cuphead_scene_membership.c","cuphead_boot_noise_group_source.c","cuphead_unity_create.c",
            "cuphead_progress_ref_list.c","cuphead_boot_audio_predicate_list.c","cuphead_boot_audio_events.c"))
