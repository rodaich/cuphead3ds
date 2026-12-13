"""Extract the actual SceneManager destination for original title startup.

A private source inventory with real scene1 and its original Awake/Start
candidates. It does not attest native component activation or drawability.
"""
import argparse
from collections import Counter
import json
from pathlib import Path

from .cuphead_collision_layout import Metadata,rows
from .cuphead_levels_private_data import exclusive_write
from .cuphead_original_boot_scene import file_sha,type_methods
from .cuphead_stage_graph import stage_graph
from .cuphead_stage_index import data_directory
from .cuphead_stage_world_plan import build_plan,summary,refs,linked


def need(ok,label):
    if not ok:
        raise ValueError(label)


def read_title_source(installation):
    data=data_directory(installation).resolve(strict=True)
    original=data/"Managed"/"Assembly-CSharp.dll"
    serialized=data/"level1"
    need(all(p.resolve(strict=True)==p and p.is_file() and not p.is_symlink()
             for p in (original,serialized)),"original_title_source_identity")
    image,level=file_sha(original),file_sha(serialized)
    scripts={}
    graph=stage_graph(data,"1",generate_script_fields=True,private_scene_scripts=scripts)
    plan=build_plan(graph,title=True)
    candidates=[]
    md=Metadata(original)
    try:
        tables=md.game.net.mdtables
        manifest=rows(tables,"Assembly")
        need(len(manifest)==1 and str(manifest[0].Name)=="Assembly-CSharp","original_title_source_identity")
        resolve=type_methods(tables)
        nodes={r["path_id"]:r for r in graph["objects"]}
        for group in plan["roots"]:
            for owner in group["owners"]:
                for row in owner["components"]:
                    if row["type"]!="MonoBehaviour":
                        continue
                    pid=row["path_id"]
                    node=nodes[pid]
                    p=refs(node).get("/m_Script")
                    script=None
                    if p and p.get("target_type")=="MonoScript" and p.get("status")=="resolved_local":
                        identity=linked(p,nodes,{"MonoScript"})
                        script=scripts.get(("level1",identity))
                    elif p and p.get("target_type")=="MonoScript" and p.get("status")=="resolved_external":
                        target=p.get("target_file")
                        if type(target) is str:
                            script=scripts.get((target,p["path_id"]))
                    if script:
                        script=tuple(script)
                    state,methods=resolve(script) if script else ("unbound_script",[])
                    candidates.append({"component_path_id":pid,"owner_path_id":owner["game_object"],
                                       "script":script,"lookup":state,"candidate_methods":methods,
                                       "enabled":node["fields"].get("m_Enabled"),
                                       "owner_active":owner["active_self"]})
    finally:
        md.close()
    need(file_sha(original)==image and file_sha(serialized)==level,"original_title_source_changed")
    return {"schema":"cuphead-original-title-source-v1","scene":graph["scene"],
            "assembly_sha256":image,"serialized_sha256":level,"structure":plan,
            "startup_candidates":candidates,"component_kinds":dict(sorted(Counter(
                row["type"] for group in plan["roots"] for owner in group["owners"]
                for row in owner["components"]).items())),
            "covers_unity_callback_dispatch_order":False,"covers_native_scene_activation":False}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("installation",type=Path)
    p.add_argument("private_output",type=Path)
    args=p.parse_args(argv)
    try:
        original=read_title_source(args.installation)
        exclusive_write(args.private_output,json.dumps(original,separators=(",",":")).encode("ascii"))
        counts=summary(original["structure"])
        candidates=original["startup_candidates"]
        bound=sum(x["lookup"]=="game_type_found" for x in candidates)
        print(f"Original title scene source: build_index=1 owners={counts['owner_count']} "
              f"components={counts['component_count']} game_scripts={bound}/{len(candidates)} activation=false")
    except (ValueError,TypeError,KeyError,OSError,AttributeError,IndexError,RuntimeError):
        print("Original title scene source: phase=unverified activation=false")
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
