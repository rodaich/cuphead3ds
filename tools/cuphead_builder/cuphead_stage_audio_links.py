"""Bind original Root Pack clip and mixer PPtrs to exact native forest slots."""
import argparse
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass, field
from hashlib import file_digest
import io
import json
from pathlib import Path

from .cuphead_audio_pcm import AudioPCMError, decode_loose_clip
from .cuphead_prefab_sprite_links import Link, LocalExternalResolver, follow, namespace, read, need
from .cuphead_stage_audio_source_state import EXPECTED_AUTHORED_ROWS, scalar_words
from .cuphead_stage_index import data_directory

SCENE = "level12"
AUDIO_TAG = 0x02ffffef
NULL_ASSET = 0
EXACT = {"resolved_local", "resolved_external", "explicit_null"}
GROUP_CLASSES={"AudioMixerGroup":273,"AudioMixerGroupController":243}
MIXER_CLASSES={"AudioMixer":240,"AudioMixerController":241}


def follow_serialized_mixer_class(path,pointer,classes,resolver):
    for kind,class_id in classes.items():
        link=follow(path,pointer,kind,resolver)
        if link.status=="explicit_null":
            return link
        if link.status=="wrong_target_class":
            continue
        if link.status in EXACT:
            target=namespace(resolver,link.target[0])
            obj=resolver.readers[target][link.target[1]]
            if getattr(obj.type,"value",None)!=class_id:
                return Link("wrong_target_class")
        return link
    return Link("wrong_target_class")


def verified_mixer_group(link,resolver,read_node=read):
    """Authenticate the serialized group class and its mixer-master graph."""
    if link.target is None:
        return link
    try:
        def mixer_ref(path,pointer):
            return follow_serialized_mixer_class(path,pointer,MIXER_CLASSES,resolver).target
        source,group=read_node(link.target,resolver)
        mixer=mixer_ref(source,group.get("m_AudioMixer"))
        need(mixer is not None,"stage_audio_mixer_malformed_group")
        source,tree=read_node(mixer,resolver)
        master=follow_serialized_mixer_class(source,tree.get("m_MasterGroup"),GROUP_CLASSES,resolver).target
        pending,seen=[master],set()
        while pending:
            key=pending.pop()
            need(key is not None and key not in seen and len(seen)<128,"stage_audio_mixer_malformed_tree")
            seen.add(key)
            group_source,data=read_node(key,resolver)
            need(mixer_ref(group_source,data.get("m_AudioMixer"))==mixer,"stage_audio_mixer_wrong_group_owner")
            children=data.get("m_Children")
            need(type(children) is list and len(children)<=128-len(seen)-len(pending),
                 "stage_audio_mixer_malformed_tree")
            pending.extend(follow_serialized_mixer_class(group_source,p,GROUP_CLASSES,resolver).target
                           for p in children)
        need(link.target in seen,"stage_audio_mixer_group_unreachable")
        return link
    except (ValueError,KeyError,TypeError,OSError):
        return Link("unverified_mixer_group_graph")



@dataclass(frozen=True)
class AudioSourceLink:
    owner: tuple = field(repr=False)
    component: tuple = field(repr=False)
    slot: int
    clip: Link = field(repr=False)
    mixer: Link = field(repr=False)
    scalars: tuple = field(repr=False)


def source_rows(plan, resolver, count=EXPECTED_AUTHORED_ROWS):
    need(plan.get("schema")==1 and plan.get("status")=="verified_original_root_pack_structure" and
         plan.get("serialized_file")==SCENE and plan.get("build_index")==12,"stage_audio_wrong_scene")
    seen,result,mixer_cache=set(),[],{}
    for root in plan["roots"]:
        for entry in root["owners"]:
            owner=(SCENE,entry["game_object"],"GameObject")
            rows=entry["components"]
            if not any(row["type"]=="AudioSource" for row in rows):
                continue
            owner_path,owner_tree=read(owner,resolver)
            raw=owner_tree.get("m_Component")
            need(type(raw) is list and len(raw)==len(rows),"stage_audio_unverified_component_count")
            for slot,row in enumerate(rows):
                if row["type"]!="AudioSource":
                    continue
                key=(SCENE,row["path_id"],"AudioSource")
                path,tree=read(key,resolver)
                need(row["source_status"]=="decoded" and key not in seen and
                     follow(owner_path,raw[slot].get("component"),"AudioSource",resolver).target==key and
                     follow(path,tree.get("m_GameObject"),"GameObject",resolver).target==owner,
                     "stage_audio_unverified_owner_slot")
                seen.add(key)
                clip=follow(path,tree.get("m_audioClip"),"AudioClip",resolver)
                mx=follow_serialized_mixer_class(path,tree.get("OutputAudioMixerGroup"),GROUP_CLASSES,resolver)
                if mx not in mixer_cache:
                    mixer_cache[mx]=verified_mixer_group(mx,resolver)
                mixer=mixer_cache[mx]
                # Keep unresolved states distinct; never form runnable nulls
                # from a missing pointer or a namespace we cannot authenticate.
                result.append(AudioSourceLink(owner,key,slot,clip,mixer,scalar_words(tree)))
    need(len(result)==count,"stage_audio_source_count_changed")
    return tuple(result)


def bind_stage_audio_indices(forest, rows):
    """Numeric private rows: owner, component, clip ID, mixer ID, scalar words.

    Asset zero means authored null; nonzero IDs are one-based in the exact
    typed scope vector. A slot is not playable merely because its link exists.
    """
    owners=forest.member_paths[:len(forest.owners)]
    paths=forest.member_paths[len(owners):]
    need(len(set(forest.member_paths))==len(forest.member_paths) and len(paths)==len(forest.components),
         "stage_audio_invalid_forest_shape")
    owner_lists=[[] for _ in owners]
    for j,(i,tag,_) in enumerate(forest.components):
        need(type(i) is int and 0<=i<len(owners),"stage_audio_invalid_forest_owner")
        owner_lists[i].append((j,tag,paths[j]))
    asset_ids,used,bound={},set(),[]
    for row in rows:
        need(row.owner[0]==row.component[0]==SCENE and row.owner[2]=="GameObject" and
             row.component[2]=="AudioSource" and row.owner[1] in owners,"stage_audio_invalid_source_key")
        i=owners.index(row.owner[1])
        need(type(row.slot) is int and 0<=row.slot<len(owner_lists[i]),"stage_audio_invalid_source_slot")
        j,tag,pid=owner_lists[i][row.slot]
        need(tag==AUDIO_TAG and pid==row.component[1] and j not in used,"stage_audio_invalid_source_slot")
        used.add(j)
        def asset(link,kinds):
            need(link.status in EXACT,"stage_audio_unresolved_asset")
            if link.status=="explicit_null":
                need(link.target is None,"stage_audio_invalid_null_asset")
                return NULL_ASSET
            need(type(link.target) is tuple and len(link.target)==3 and link.target[2] in kinds,
                 "stage_audio_wrong_asset_class")
            return asset_ids.setdefault(link.target,len(asset_ids)+1)
        bound.append((i,j,asset(row.clip,("AudioClip",)),asset(row.mixer,GROUP_CLASSES),row.scalars))
    need(used=={j for j,(_,tag,_) in enumerate(forest.components) if tag==AUDIO_TAG},
         "stage_audio_incomplete_forest_coverage")
    return tuple(bound),tuple(asset_ids)


def validated_source(installation,plan,loader=None):
    if loader is None:
        import UnityPy
        loader=UnityPy.load
    data=data_directory(installation)
    resolver=LocalExternalResolver(data,loader)
    path=namespace(resolver,SCENE)
    def digest():
        with path.open("rb") as source:
            return file_digest(source,"sha256").hexdigest()
    need(digest()==plan.get("serialized_sha256"),"stage_audio_world_source_changed")
    rows=source_rows(plan,resolver)
    need(digest()==plan["serialized_sha256"],"stage_audio_world_source_changed")
    return rows,resolver


def decode_source_clip(target,resolver):
    """Read a previously bound clip's exact loose serialized resource privately."""
    need(type(target) is tuple and len(target)==3 and target[2]=="AudioClip","stage_audio_wrong_asset_class")
    path,tree=read(target,resolver)
    return decode_loose_clip(tree,path,resolver.data)


def summary(rows, resolver=None):
    clips={row.clip.target for row in rows if row.clip.status in {"resolved_external","resolved_local"}}
    decodes=Counter()
    if resolver is not None:
        for target in clips:
            try:
                decode_source_clip(target,resolver)
                decodes["pcm16_verified"]+=1
            except (AudioPCMError,ValueError,KeyError,OSError,TypeError):
                decodes["pcm16_unverified"]+=1
    return {"status":"original_root_pack_audio_asset_links","source_rows":len(rows),
            "clip_counts":dict(Counter(row.clip.status for row in rows)),
            "mixer_counts":dict(Counter(row.mixer.status for row in rows)),
            "distinct_clips":len(clips),"private_decode_counts":dict(decodes),
            "covers_mixing":False,"covers_playback":False}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("installation",type=Path)
    p.add_argument("private_world_plan",type=Path)
    p.add_argument("--verify-pcm16",action="store_true")
    args=p.parse_args(argv)
    try:
        with redirect_stdout(io.StringIO()),redirect_stderr(io.StringIO()):
            plan=json.loads(args.private_world_plan.read_text(encoding="utf-8"))
            rows,resolver=validated_source(args.installation,plan)
            result=summary(rows,resolver if args.verify_pcm16 else None)
    except Exception:
        print(json.dumps({"status":"original_root_pack_audio_asset_links_unverified"}))
        return 1
    print(json.dumps(result,sort_keys=True))
    return 0


if __name__=="__main__":
    raise SystemExit(main())
