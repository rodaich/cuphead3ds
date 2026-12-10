"""Validate private Root Pack listener and camera state on ARM11, counts only."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct

try:
    from .cuphead_stage_graph import stage_graph
    from .cuphead_stage_index import data_directory
    from .cuphead_stage_world_plan import build_plan
    from .cuphead_player_template_native import run_private_arm11
except ImportError:
    from cuphead_stage_graph import stage_graph
    from cuphead_stage_index import data_directory
    from cuphead_stage_world_plan import build_plan
    from cuphead_player_template_native import run_private_arm11


KINDS=("AudioListener","Camera")
CAMERA_FLOATS=("orthographic size","field of view","near clip plane","far clip plane","m_Depth")


class StageViewStateError(ValueError): pass


def need(cond, reason):
    if not cond:
        raise StageViewStateError(reason)


def bool_word(x):
    need(type(x) in (bool,int) and x in (0,1),"scene_view_noncanonical_flag")
    return int(x)


def f32_word(x):
    need(type(x) is float and math.isfinite(x),"scene_view_not_finite_float")
    try:
        packed=struct.pack("<f",x)
        check,=struct.unpack("<f",packed)
    except (OverflowError,struct.error):
        raise StageViewStateError("scene_view_float_overflow") from None
    need(check==x,"scene_view_not_binary32")
    return int.from_bytes(packed,"little")


def view_words(kind,fields):
    need(kind in KINDS and type(fields) is dict,"scene_view_bad_kind")
    enabled=bool_word(fields.get("m_Enabled"))
    if kind=="AudioListener":
        return (enabled,)
    mask=fields.get("m_CullingMask")
    need(type(mask) is dict and set(mask)=={"m_Bits"} and type(mask["m_Bits"]) is int and
         0<=mask["m_Bits"]<1<<32,"scene_view_bad_culling_mask")
    return (enabled,bool_word(fields.get("orthographic")),
            *(f32_word(fields.get(k)) for k in CAMERA_FLOATS),mask["m_Bits"])


def source_words(graph):
    plan=build_plan(graph)
    nodes={n["path_id"]:n for n in graph["objects"]}
    out={}
    for group in plan["roots"]:
        for owner in group["owners"]:
            for comp in owner["components"]:
                kind=comp["type"]
                if kind in KINDS:
                    node=nodes[comp["path_id"]]
                    need(kind not in out and node["status"]=="decoded","scene_view_original_wrapper_unverified")
                    out[kind]=view_words(kind,node["fields"])
    need(set(out)==set(KINDS),"scene_view_required_original_wrappers_missing")
    return out


def verify_arm11(rows,cc):
    code=r"""
#include "cuphead_prefab_materialize.h"
#include "cuphead_object_arena.h"
#include "cuphead_unity_create.h"
#include "cuphead_unity_scene_view_state.h"
static _Alignas(8) unsigned char arena[8192];
static const CupPrefabOwnerSpec owner={4u,UINT32_MAX,1u,CUP_U_TRANSFORM_PLAIN,0u,
    {{0,0,0},{0,0,0,0x3f800000u},{0x3f800000u,0x3f800000u,0x3f800000u}}};

int main(void) {
    const CupCameraAuthoredState wanted={ @Camera@ };
    CupCameraAuthoredState got;
    const uint32_t listener_enabled=@AudioListener@;
    unsigned char *owners[1],*components[3];
    uint32_t listener=2;
    CupPrefabComponentSpec row[]={
        {0,CUP_NATIVE_TRANSFORM,4u},
        {0,CUP_NATIVE_AUDIO_LISTENER,cup_u_audio_listener_payload_bytes()},
        {0,CUP_NATIVE_CAMERA,cup_u_camera_payload_bytes()}
    };
    if (!cup_rt_bind_arena(arena,sizeof arena) ||
        !cup_u_materialize_prefab_structure(cup_rt_generation(),&owner,1,row,3,owners,components) ||
        cup_u_read_audio_listener_enabled(components[1],&listener) ||
        !cup_u_publish_audio_listener_enabled(components[1],listener_enabled) ||
        !cup_u_read_audio_listener_enabled(components[1],&listener) || listener!=listener_enabled ||
        cup_u_read_camera_state(components[2],&got) || !cup_u_publish_camera_state(components[2],&wanted) ||
        !cup_u_read_camera_state(components[2],&got) || got.enabled!=wanted.enabled ||
        got.orthographic!=wanted.orthographic || got.orthographic_size!=wanted.orthographic_size ||
        got.fov!=wanted.fov || got.near_clip!=wanted.near_clip || got.far_clip!=wanted.far_clip ||
        got.depth!=wanted.depth || got.culling_mask!=wanted.culling_mask)
        return 1;
    return 0;
}
"""
    for key,len_want in (("AudioListener",1),("Camera",8)):
        words=rows.get(key)
        need(type(words) is tuple and len(words)==len_want and all(type(w) is int and 0<=w<1<<32 for w in words),
             "scene_view_bad_input_words")
        code=code.replace(f"@{key}@",",".join(f"0x{n:08x}u" for n in words))
    run_private_arm11(code,cc,extra_sources=("cuphead_prefab_materialize.c","cuphead_prefab_reference_boot.c",
                                           "cuphead_unity_scene_view_state.c"))


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("installation",type=Path)
    p.add_argument("--cc",default="arm-none-eabi-gcc")
    args=p.parse_args(argv)
    phase="source"
    try:
        source=data_directory(args.installation)/"level12"
        need(source.is_file() and not source.is_symlink(),"scene_view_missing_input")
        def digest():
            with source.open("rb") as h:
                return hashlib.file_digest(h,"sha256").hexdigest()
        original=digest()
        rows=source_words(stage_graph(args.installation,"12",generate_script_fields=True))
        need(digest()==original,"scene_view_input_changed")
        phase="arm11"
        verify_arm11(rows,args.cc)
    except Exception:
        print(json.dumps(dict(status="original_root_pack_view_state_unverified",stage=phase)))
        return 1
    print(json.dumps(dict(status="verified_original_root_pack_view_state",listener_rows=1,camera_rows=1,
                          covers_audio_mixing=False,covers_camera_rendering=False,covers_scene_admission=False)))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
