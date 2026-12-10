"""Preserve sourced Unity 2017 AudioSource curves for the private Root Pack builder."""
import argparse
from collections import Counter
from hashlib import file_digest
import json
import math
from pathlib import Path
import re
import struct

try:
    from .cuphead_stage_audio_source_state import EXPECTED_AUTHORED_ROWS
    from .cuphead_stage_graph import stage_graph
    from .cuphead_stage_index import data_directory
    from .cuphead_stage_world_plan import build_plan
    from .cuphead_player_template_native import run_private_arm11
except ImportError:
    from cuphead_stage_audio_source_state import EXPECTED_AUTHORED_ROWS
    from cuphead_stage_graph import stage_graph
    from cuphead_stage_index import data_directory
    from cuphead_stage_world_plan import build_plan
    from cuphead_player_template_native import run_private_arm11

CURVES=("rolloffCustomCurve","panLevelCustomCurve","spreadCustomCurve","reverbZoneMixCustomCurve")
CURVE_FIELDS=("m_Curve","m_PreInfinity","m_PostInfinity","m_RotationOrder")
KEY_FIELDS=("time","value","inSlope","outSlope")
MAX_KEYS=128
UNITY_2017=re.compile(r"2017\.\d+\.\d+[abcfp]\d+")


class AudioCurveSourceError(ValueError):
    pass


def need(ok, reason):
    if not ok:
        raise AudioCurveSourceError(reason)


def i32_bits(value):
    need(type(value) is int and -(1<<31)<=value<(1<<31),"audio_curve_invalid_i32")
    return value & 0xffffffff


def f32_bits(value, *, slope):
    # Unity's stepped tangent representation may use signed infinity. Preserve
    # it in slope lanes only. Python cannot attest preservation of NaN payloads.
    need(type(value) is float and (math.isfinite(value) or slope and math.isinf(value)),
         "audio_curve_invalid_f32")
    try:
        raw=struct.pack("<f",value)
    except OverflowError:
        raise AudioCurveSourceError("audio_curve_f32_out_of_range") from None
    need(struct.unpack("<f",raw)[0]==value,"audio_curve_not_exact_binary32")
    return int.from_bytes(raw,"little")


def curve_words(curve):
    need(type(curve) is dict and set(curve)==set(CURVE_FIELDS),"audio_curve_wrong_layout")
    keys=curve["m_Curve"]
    need(type(keys) is list and len(keys)<=MAX_KEYS,"audio_curve_key_count_out_of_range")
    result=[len(keys),*(i32_bits(curve[name]) for name in CURVE_FIELDS[1:])]
    for key in keys:
        need(type(key) is dict and set(key)==set(KEY_FIELDS),"audio_curve_wrong_key_layout")
        result.extend(f32_bits(key[name],slope=i>=2) for i,name in enumerate(KEY_FIELDS))
    return tuple(result)


def candidate_rows(plan):
    rows={}
    for root in plan["roots"]:
        for owner in root["owners"]:
            for comp in owner["components"]:
                if comp["type"]=="AudioSource":
                    scene_id=comp["path_id"]
                    need(type(scene_id) is int and scene_id and scene_id not in rows
                         and comp["source_status"]=="decoded","audio_curve_unverified_component")
                    rows[scene_id]=owner["game_object"]
    need(len(rows)==EXPECTED_AUTHORED_ROWS,"audio_curve_source_count_mismatch")
    return rows


def private_curves_from_source(source, plan, loader):
    # Independent full-byte typetree reads from the single selected scene.
    # Never put original words into the stage graph or public audits.
    wanted=candidate_rows(plan)
    env=loader(str(source))
    serialized=getattr(env,"file",None)
    version=getattr(serialized,"unity_version",None)
    need(serialized is not None and getattr(serialized,"name",None)==source.name
         and type(version) is str and UNITY_2017.fullmatch(version),"audio_curve_wrong_source_namespace")
    seen={}
    for obj in env.objects:
        need(obj.assets_file is serialized,"audio_curve_merged_source_namespace")
        if obj.type.name=="AudioSource":
            pid=obj.path_id
            need(type(pid) is int and pid in wanted and pid not in seen,"audio_curve_source_component_mismatch")
            tree=obj.parse_as_dict(check_read=True)
            owner=tree.get("m_GameObject") if type(tree) is dict else None
            need(type(owner) is dict and type(owner.get("m_FileID")) is int and owner["m_FileID"]==0
                 and type(owner.get("m_PathID")) is int and owner["m_PathID"]==wanted[pid],
                 "audio_curve_source_owner_mismatch")
            seen[pid]=tuple(curve_words(tree.get(kind)) for kind in CURVES)
    need(seen.keys()==wanted.keys(),"audio_curve_source_incomplete")
    return tuple((pid,wanted[pid],seen[pid]) for pid in wanted)


def build_private_curve_plan(installation,loader=None):
    if loader is None:
        import UnityPy
        loader=UnityPy.load
    source=data_directory(installation)/"level12"
    need(source.is_file() and not source.is_symlink(),"audio_curve_missing_original_scene")
    def digest():
        with source.open("rb") as stream:
            return file_digest(stream,"sha256").hexdigest()
    original=digest()
    plan=build_plan(stage_graph(installation,"12",loader=loader,generate_script_fields=True))
    curves=private_curves_from_source(source,plan,loader)
    need(digest()==original,"audio_curve_original_file_changed")
    return {"serialized_file":"level12","serialized_sha256":original,"build_index":12,"rows":curves}


def verify_arm11(plan,compiler):
    rows=plan["rows"]
    need(0<len(rows)<=EXPECTED_AUTHORED_ROWS,"audio_curve_arm11_input_rows")
    packs=[]
    for _,_,curves in rows:
        need(type(curves) is tuple and len(curves)==len(CURVES),"audio_curve_arm11_input_shape")
        for words in curves:
            need(type(words) is tuple and len(words)>=4 and
                 all(type(w) is int and 0<=w<1<<32 for w in words) and
                 words[0]<=MAX_KEYS and len(words)==4+4*words[0],"audio_curve_arm11_input_shape")
        packs.append(tuple(w for words in curves for w in words))
    values="\n".join(f"static const uint32_t row_{i}[]={{"+
                       ",".join(f"0x{w:08x}u" for w in pack)+"};"
                       for i,pack in enumerate(packs))
    table=",".join(f"{{row_{i}, {len(pack)}u}}" for i,pack in enumerate(packs))
    fixture=r"""
#include "cuphead_unity_create.h"
#include "cuphead_unity_objects.h"
#include "cuphead_unity_audio_curves.h"
#include "cuphead_unity_audio_source_state.h"
#include "cuphead_object_arena.h"
static _Alignas(8) unsigned char arena[16384];
@data@
static const struct { const uint32_t *words; uint32_t count; } rows[]={ @table@ };
static const uint32_t invalid[]={1,0,0,0,0,0x7f800000u,0,0,0,0,0,0,0,0,0,0,0,0,0,0};

int main(void)
{
    for (unsigned i=0; i<sizeof(rows)/sizeof(rows[0]); ++i) {
        uint32_t value=77;
        if (!cup_rt_bind_arena(arena,sizeof arena))
            return 1;
        unsigned char *owner=cup_rt_new(CUP_NATIVE_GAMEOBJECT,4);
        unsigned char *audio=cup_rt_new(CUP_NATIVE_AUDIO_SOURCE,cup_u_audio_source_scalar_payload_bytes());
        unsigned char *another=cup_rt_new(CUP_NATIVE_AUDIO_SOURCE,cup_u_audio_source_scalar_payload_bytes());
        if (!owner || !audio || !another || !cup_u_register(owner,owner) ||
            !cup_u_register(audio,owner) || !cup_u_register(another,owner))
            return 2;
        const uint32_t before=cup_rt_allocation_checkpoint();
        unsigned char *packet=owner;
        if (cup_u_materialize_audio_curve_packet(audio,invalid,sizeof(invalid)/sizeof(invalid[0]),&packet) ||
            cup_u_materialize_audio_curve_packet(audio,rows[i].words,rows[i].count-1,&packet) ||
            cup_u_materialize_audio_curve_packet(owner,rows[i].words,rows[i].count,&packet) ||
            packet!=owner || cup_rt_allocation_checkpoint()!=before)
            return 3;
        if (!cup_u_materialize_audio_curve_packet(audio,rows[i].words,rows[i].count,&packet) ||
            cup_u_read_audio_curve_packet_word(another,packet,0,&value) ||
            cup_u_read_audio_curve_packet_word(audio,packet,rows[i].count,&value) || value!=77)
            return 4;
        for (uint32_t j=0; j<rows[i].count; ++j)
            if (!cup_u_read_audio_curve_packet_word(audio,packet,j,&value) || value!=rows[i].words[j])
                return 5;
        if (!cup_u_finalize_destroy(owner) || cup_u_read_audio_curve_packet_word(audio,packet,0,&value))
            return 6;
    }
    return 0;
}
""".replace("@data@",values).replace("@table@",table)
    run_private_arm11(fixture,compiler,extra_sources=("cuphead_unity_audio_source_state.c",
                                                    "cuphead_unity_audio_curves.c"))


def private_plan_summary(plan):
    rows=plan["rows"]
    keys=dict(Counter({kind:sum(curves[i][0] for _,_,curves in rows) for i,kind in enumerate(CURVES)}))
    return {"status":"verified_original_root_pack_audio_curve_storage",
            "rows":len(rows),"serialized_curve_counts":len(rows)*len(CURVES),
            "key_counts":keys,"covers_curve_sampling":False,"covers_audio_playback":False,
            "covers_wrapper_abi_enrollment":False}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("installation",type=Path)
    p.add_argument("--cc",default="arm-none-eabi-gcc")
    args=p.parse_args(argv)
    try:
        plan=build_private_curve_plan(args.installation)
        verify_arm11(plan,args.cc)
        info=private_plan_summary(plan)|{"covers_arm11_curve_word_storage":True}
    except AudioCurveSourceError as exc:
        info={"status":"original_root_pack_audio_curve_storage_unverified","reason":str(exc)}
    except Exception:
        info={"status":"original_root_pack_audio_curve_storage_unverified","reason":"audio_curve_source_unavailable"}
    print(json.dumps(info,sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
