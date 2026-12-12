"""Join the verified original scene forest, curves and PCM clip catalog."""
from dataclasses import dataclass, field

from .cuphead_stage_audio_links import AUDIO_TAG, bind_stage_audio_indices, need
from .cuphead_stage_audio_curve_source import CURVES, MAX_KEYS


@dataclass(frozen=True)
class ForestIndex:
    owners: tuple = field(repr=False)
    components: tuple = field(repr=False)
    member_paths: tuple = field(repr=False)


def index_world(world):
    """Same owner-first/ordered-slot traversal as the scene materializer."""
    need(world.get("schema")==1 and world.get("status")=="verified_original_root_pack_structure"
         and world.get("serialized_file")=="level12" and world.get("build_index")==12,
         "stage_audio_plan_wrong_world")
    owners,rows,paths=[],[],[]
    for root in world["roots"]:
        for owner in root["owners"]:
            index=len(owners)
            owners.append(owner["game_object"])
            for slot in owner["components"]:
                paths.append(slot["path_id"])
                rows.append((index,AUDIO_TAG if slot["type"]=="AudioSource" else 0,0))
    need(0<len(owners)<=256 and len(owners)<=len(rows)<=256,
         "stage_audio_plan_forest_extent")
    return ForestIndex(tuple(owners),tuple(rows),tuple(owners+paths))


def compile_plan(world, source_rows, curves, pcm_keys):
    forest=index_world(world)
    need(curves.get("serialized_file")==world["serialized_file"] and
         curves.get("serialized_sha256")==world.get("serialized_sha256") and
         curves.get("build_index")==12,"stage_audio_plan_curve_identity")
    apps,assets=bind_stage_audio_indices(forest,source_rows)
    need(0<len(apps)<=64 and 0<len(assets)<=128,"stage_audio_plan_scope_limit")
    expected={key for key in assets if key[2]=="AudioClip"}
    need(len(pcm_keys)==len(expected) and set(pcm_keys)==expected,
         "stage_audio_plan_pcm_bank_does_not_cover_clips")
    pcm={key:i+1 for i,key in enumerate(pcm_keys)}
    route=tuple(pcm.get(key,0) for key in assets)
    by_source={}
    for source,owner,values in curves["rows"]:
        need(type(source) is int and type(owner) is int and source not in by_source and
             type(values) is tuple and len(values)==len(CURVES),"stage_audio_plan_curve_shape")
        for block in values:
            need(type(block) is tuple and len(block)>=4 and
                 all(type(w) is int and 0<=w<=0xffffffff for w in block) and
                 block[0]<=MAX_KEYS and len(block)==4+block[0]*4,"stage_audio_plan_curve_extent")
        by_source[source]=(owner,tuple(word for block in values for word in block))
    need(set(by_source)=={row.component[1] for row in source_rows},"stage_audio_plan_curve_coverage")
    rendered=[]
    for a in sorted(apps,key=lambda x:x[1]):
        i,j,_,__,scalars=a
        source=forest.member_paths[len(forest.owners)+j]
        owner,values=by_source[source]
        need(owner==forest.owners[i] and len(scalars)==9 and
             all(type(w) is int and 0<=w<=0xffffffff for w in scalars),"stage_audio_plan_owner_or_scalar")
        rendered.append((a,values))
    return forest,tuple(rendered),assets,route


def c_source(compiled,pcm_count,symbol="cup_root_pack_audio_restore_plan"):
    need(symbol in ("cup_root_pack_audio_restore_plan","cup_boot_noise_audio_restore_plan"),
         "stage_audio_plan_invalid_symbol")
    forest,rendered,_,route=compiled
    rows=['/* PRIVATE: generated scene audio from the verified original installation. */',
          '#include "cuphead_stage_audio_plan.h"']
    def words(units):
        return ",".join(f"0x{unit:08x}u" for unit in units)
    for i,(_,values) in enumerate(rendered):
        rows.append(f"static const uint32_t curve_{i}[]={{"+words(values)+"};")
    rows.append("static const uint32_t asset_to_pcm[]={"+words(route)+"};")
    rows.append("static const CupStageAudioPlanRow authored_audio[]={")
    for i,((owner,component,clip,mixer,scalars),values) in enumerate(rendered):
        rows.append("    {"+words((owner,component,clip,mixer))+",{"+words(scalars)+"},"+
                    f"curve_{i},{len(values)}u"+"},")
    rows.extend(("};",f"const CupStageAudioRestorePlan {symbol}={{",
                 "    "+words((len(forest.owners),len(forest.components),len(rendered),len(route),pcm_count))+
                 ",authored_audio,asset_to_pcm","};",""))
    return "\n".join(rows).encode("ascii")
