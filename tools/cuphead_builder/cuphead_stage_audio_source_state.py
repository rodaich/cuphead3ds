"""Private source-scoped proof of Root Pack AudioSource authored scalar state."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

try:
    from .cuphead_stage_graph import stage_graph
    from .cuphead_stage_index import data_directory
    from .cuphead_stage_world_plan import build_plan, refs
    from .cuphead_stage_view_state import bool_word, f32_word
    from .cuphead_player_template_native import run_private_arm11
except ImportError:
    from cuphead_stage_graph import stage_graph
    from cuphead_stage_index import data_directory
    from cuphead_stage_world_plan import build_plan, refs
    from cuphead_stage_view_state import bool_word, f32_word
    from cuphead_player_template_native import run_private_arm11


FLAGS=("m_Enabled","m_PlayOnAwake","Loop","Mute","Spatialize","SpatializePostEffects",
       "BypassEffects","BypassListenerEffects","BypassReverbZones")
SINT=("Priority","rolloffMode")
FLOATS=("m_Volume","m_Pitch","DopplerLevel","MinDistance","MaxDistance","Pan2D")
LINKS=(("clip","/m_audioClip","AudioClip"),("mixer","/OutputAudioMixerGroup","AudioMixerGroup"))
EXPECTED_AUTHORED_ROWS=39


class AudioSourceProofError(ValueError): pass


def need(test,reason):
    if not test:
        raise AudioSourceProofError(reason)


def scalar_words(fields):
    need(type(fields) is dict,"audio_source_bad_fields")
    flags=sum(bool_word(fields.get(k))<<i for i,k in enumerate(FLAGS))
    signed=tuple(fields.get(k) for k in SINT)
    need(all(type(word) is int and -(1<<31)<=word<(1<<31) for word in signed),
         "audio_source_bad_i32")
    return (flags,*(n&0xffffffff for n in signed),*(f32_word(fields.get(k)) for k in FLOATS))


def reference_status(pointer,kind):
    """The pointer's source meaning is separate from a working runtime asset."""
    if type(pointer) is not dict:
        return "unknown"
    fid,pid=pointer.get("file_id"),pointer.get("path_id")
    status=pointer.get("status")
    if type(fid) is not int or type(pid) is not int or fid<0:
        return "unknown"
    if pid==0 and fid==0 and status=="null":
        return "authored_null"
    source=pointer.get("target_file")
    verified_external=(fid>0 and status=="resolved_external" and type(source) is str and bool(source)
                       and "/" not in source and chr(92) not in source and source!="level12")
    if pid!=0 and pointer.get("target_type")==kind and (fid==0 and status=="resolved_local" or verified_external):
        return "resolved_source_only"
    return "unknown"


def source_rows(graph):
    plan=build_plan(graph)
    nodes={n["path_id"]:n for n in graph["objects"]}
    words=[]
    link_counts={k:Counter({label:0 for label in ("authored_null","resolved_source_only","unknown")})
                 for k,_,_ in LINKS}
    for root in plan["roots"]:
        for owner in root["owners"]:
            for comp in owner["components"]:
                if comp["type"]!="AudioSource":
                    continue
                node=nodes[comp["path_id"]]
                need(node["status"]=="decoded","audio_source_undecoded_original")
                words.append(scalar_words(node["fields"]))
                pointers=refs(node)
                for key,path,kind in LINKS:
                    link_counts[key][reference_status(pointers.get(path),kind)]+=1
    need(len(words)==EXPECTED_AUTHORED_ROWS,"audio_source_row_count_changed")
    return tuple(words),{k:dict(v) for k,v in link_counts.items()}


def verify_arm11(rows,cc):
    need(type(rows) is tuple and 0<len(rows)<=EXPECTED_AUTHORED_ROWS and all(
        type(words) is tuple and len(words)==9 and all(type(w) is int and 0<=w<1<<32 for w in words)
        for words in rows),"audio_source_bad_words")
    code=r"""
#include "cuphead_prefab_materialize.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_audio_source_state.h"
static _Alignas(8) unsigned char arena[8192];
static const CupPrefabOwnerSpec owner={4u,UINT32_MAX,1u,CUP_U_TRANSFORM_PLAIN,0u,
    {{0,0,0},{0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}}};
static const CupAudioSourceAuthoredScalars rows[]={ @rows@ };
/* Static storage keeps GCC from emitting an implicit freestanding memset
 * for this mostly zero aggregate in the loop. */
static const CupAudioSourceAuthoredScalars invalid={512,0,0,0,0,0,0,0,0};

static int same(const CupAudioSourceAuthoredScalars *a,const CupAudioSourceAuthoredScalars *b) {
    return a->flags==b->flags && a->priority==b->priority && a->rolloff==b->rolloff &&
        a->volume==b->volume && a->pitch==b->pitch && a->doppler==b->doppler &&
        a->min_distance==b->min_distance && a->max_distance==b->max_distance && a->pan_2d==b->pan_2d;
}

int main(void) {
    const CupPrefabComponentSpec spec[]={{0,CUP_NATIVE_TRANSFORM,4u},
        {0,CUP_NATIVE_AUDIO_SOURCE,cup_u_audio_source_scalar_payload_bytes()}};
    if (spec[1].payload_bytes!=36u || !cup_rt_bind_arena(arena,sizeof arena)) return 1;
    for (unsigned i=0;i<sizeof(rows)/sizeof(rows[0]);i++) {
        unsigned char *owners[1],*components[2];
        uint32_t bytes=0;
        CupAudioSourceAuthoredScalars got;
        if (!cup_u_materialize_prefab_structure(cup_rt_generation(),&owner,1,spec,2,owners,components) ||
            !cup_rt_read_payload_size(components[1],CUP_NATIVE_AUDIO_SOURCE,&bytes) || bytes!=36u ||
            cup_u_read_audio_source_scalars(components[1],&got) ||
            cup_u_publish_audio_source_scalars(components[0],&rows[i]) ||
            !cup_u_publish_audio_source_scalars(components[1],&rows[i]) ||
            cup_u_publish_audio_source_scalars(components[1],&invalid) ||
            !cup_u_read_audio_source_scalars(components[1],&got) || !same(&got,&rows[i]))
            return 2;
    }
    return 0;
}
""".replace("@rows@",",".join("{"+",".join(f"0x{n:08x}u" for n in row)+"}" for row in rows))
    run_private_arm11(code,cc,extra_sources=("cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c",
                                           "cuphead_unity_audio_source_state.c"))


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("installation",type=Path)
    p.add_argument("--cc",default="arm-none-eabi-gcc")
    args=p.parse_args(argv)
    phase="source"
    try:
        source=data_directory(args.installation)/"level12"
        need(source.is_file() and not source.is_symlink(),"audio_source_missing_input")
        def digest():
            with source.open("rb") as handle:
                return hashlib.file_digest(handle,"sha256").hexdigest()
        original=digest()
        words,links=source_rows(stage_graph(args.installation,"12",generate_script_fields=True))
        need(digest()==original,"audio_source_input_changed")
        phase="arm11"
        verify_arm11(words,args.cc)
    except Exception:
        print(json.dumps(dict(status="original_root_pack_audio_source_scalars_unverified",stage=phase)))
        return 1
    print(json.dumps(dict(status="verified_original_root_pack_audio_source_scalars",rows=len(words),
        source_reference_counts=links,clip_and_mixer_runtime_binding_required=True,
        animation_curve_binding_required=True,covers_wrapper_abi_enrollment=False,
        covers_playback=False,covers_mixing=False),sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
