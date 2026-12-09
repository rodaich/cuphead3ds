#!/usr/bin/env python3
"""Evidence-backed audit of Cuphead Unity assets for a native 3DS runtime."""
from __future__ import annotations
import argparse, csv, hashlib, json, pathlib, re, sys, zipfile
from collections import Counter, defaultdict
try:
    import UnityPy
except ImportError:
    UnityPy = None
try:
    import dnfile
except ImportError:
    dnfile = None
try:
    from .cuphead_deep_scan import scan_unity_containers, scan_managed_assemblies
    from .cuphead_unity_bindings import SerializedFileIndex
except ImportError:
    from cuphead_deep_scan import scan_unity_containers, scan_managed_assemblies
    from cuphead_unity_bindings import SerializedFileIndex

ALLOW={"AssetBundle","AssetBundleManifest","GameObject","Transform","RectTransform","MonoBehaviour","MonoScript","AnimationClip","Animator","AnimatorController","AnimatorOverrideController","Sprite","SpriteAtlas","Texture2D","AudioClip","TextAsset","Font","Material","Mesh","Shader","PrefabInstance","SceneAsset","VideoClip","Animation","RuntimeAnimatorController"}
RULES={
"menu_ui":r"menu|frontend|title|start|continue|select|option|setting|save.?slot|pause|result|retry|loading|map|island|world",
"player":r"cuphead|mugman|chalice|player|parry|dash|shoot|super|weapon",
"boss":r"boss|devil|king.?dice|goopy|hilda|cagney|ribby|croaks|baroness|beppi|werner|kahl|sally|rumor|cala.?maria|grim|briney|moonshine|glumstone|mortimer|howling|esther|saltbaker",
"enemy":r"enemy|minion|pawn|knight|bishop|rook|queen|slime|bee|ghost|carrot|potato|onion|lobber|juggler|bumper",
"level_environment":r"level|stage|scene|background|foreground|platform|ground|terrain|forest|carnival|casino|graveyard|dock|ship|mountain|cave|factory|theatre|pyramid|bakery",
"audio":r"music|bgm|sound|sfx|voice|audio|ambience|ambient",
"animation_vfx":r"anim|fx|vfx|effect|particle|smoke|fire|explosion|spark|flash"}
PATTERNS={k:re.compile(v,re.I) for k,v in RULES.items()}

def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""): h.update(b)
    return h.hexdigest()

def name_of(obj,data):
    for v in (getattr(obj,"peek_name",lambda:None)(),getattr(data,"m_Name",None),getattr(data,"name",None)):
        if v: return str(v)
    return ""

def classify(bundle,name,typ):
    if typ=="AudioClip": return "audio"
    if typ in ("AnimationClip","Animator","AnimatorController","AnimatorOverrideController","Animation"): return "animation_vfx"
    text=bundle+" "+name
    for k,p in PATTERNS.items():
        if p.search(text): return k
    if typ in ("Font","TextAsset"): return "menu_ui_candidate"
    if typ in ("Sprite","SpriteAtlas","Texture2D","Material","Mesh","Shader"): return "visual_unclassified"
    if typ in ("GameObject","Transform","RectTransform","MonoBehaviour","MonoScript","PrefabInstance","SceneAsset"): return "object_unclassified"
    return "other"

def refs_in(value,out,path="$",depth=0):
    if depth>16: return
    if isinstance(value,dict):
        if "m_FileID" in value and "m_PathID" in value:
            try: out.append({"field":path,"file_id":int(value["m_FileID"]),"path_id":int(value["m_PathID"])})
            except Exception: pass
        for k,v in value.items(): refs_in(v,out,path+"."+str(k),depth+1)
    elif isinstance(value,(list,tuple)):
        for i,v in enumerate(value): refs_in(v,out,path+"["+str(i)+"]",depth+1)

def tree_of(obj):
    for n in ("read_typetree","parse_as_dict"):
        fn=getattr(obj,n,None)
        if callable(fn):
            try:
                x=fn()
                if isinstance(x,dict): return x
            except Exception: pass
    return {}


def extract_method_il(pe, rva):
    """Return a parsed CLR method header and its exact IL bytecode."""
    if not rva:
        return None
    try:
        head = pe.get_data(int(rva), 16)
        if not head:
            return None
        first = head[0]
        if (first & 0x03) == 0x02:  # tiny method header
            code_size = first >> 2
            header_size = 1
            max_stack = 8
            local_sig = 0
            flags = "tiny"
        elif (int.from_bytes(head[:2], "little") & 0x03) == 0x03:  # fat header
            flags_size = int.from_bytes(head[:2], "little")
            header_size = ((flags_size >> 12) & 0xF) * 4
            if header_size < 12:
                return None
            code_size = int.from_bytes(head[4:8], "little")
            max_stack = int.from_bytes(head[2:4], "little")
            local_sig = int.from_bytes(head[8:12], "little")
            flags = "fat"
        else:
            return None
        if code_size < 0 or code_size > 16 * 1024 * 1024:
            return None
        code = pe.get_data(int(rva) + header_size, code_size)
        if len(code) != code_size:
            return None
        return {"header": flags, "rva": int(rva), "code_size": code_size,
                "max_stack": max_stack, "local_signature_token": local_sig,
                "il_hex": code.hex()}
    except Exception:
        return None

def managed_scan(folder, il_output=None):
    result={"dnfile_available":dnfile is not None,"assemblies":[],"classes":[],"method_count":0,"il_method_count":0,"il_bytes":0,"errors":[]}
    il_file = pathlib.Path(il_output) if il_output else None
    if il_file is not None:
        il_file.parent.mkdir(parents=True, exist_ok=True)
    il_stream = il_file.open("w", encoding="utf-8") if il_file is not None else None
    if not folder.is_dir():
        if il_stream is not None: il_stream.close()
        return result
    for p in sorted(folder.glob("*.dll")):
        result["assemblies"].append({"file":p.name,"size":p.stat().st_size,"sha256":digest(p)})
        if dnfile is None: continue
        try:
            pe=dnfile.dnPE(str(p))
            if not getattr(pe,"net",None): continue
            for row in pe.net.mdtables.TypeDef.rows:
                ns=str(getattr(row,"TypeNamespace","") or "")
                nm=str(getattr(row,"TypeName","") or "")
                if not nm or nm=="<Module>": continue
                methods=[]; fields=[]
                try:
                    for method_ref in row.MethodList:
                        mr = method_ref.row
                        method_name = str(getattr(mr, "Name", "") or "")
                        methods.append(method_name)
                        result["method_count"] += 1
                        body = extract_method_il(pe, getattr(mr, "Rva", 0))
                        if body:
                            result["il_method_count"] += 1
                            result["il_bytes"] += body["code_size"]
                            if il_file is not None:
                                il_stream.write(json.dumps({"assembly":p.name,"class":(ns+"."+nm).strip("."),"method":method_name,**body}, ensure_ascii=False)+"\n")
                except Exception: pass
                try: fields=[str(x.row.Name) for x in row.FieldList]
                except Exception: pass
                result["classes"].append({"assembly":p.name,"namespace":ns,"name":nm,"full_name":(ns+"."+nm).strip("."),"methods":methods,"fields":fields})
        except Exception as e: result["errors"].append({"file":p.name,"error":str(e)[:250]})
    if il_stream is not None: il_stream.close()
    return result

def inspect(asset_root, data_root=None):
    # AssetBundles contain most sprites/audio; scenes and GameObjects are also
    # stored in resources.assets, sharedassets*.assets and level* files.
    base_root = data_root.parent if data_root is not None else asset_root.parent
    paths = {p.resolve() for p in asset_root.rglob("*") if p.is_file()}
    if data_root is not None:
        for p in data_root.rglob("*"):
            if not p.is_file() or asset_root.resolve() in p.resolve().parents:
                continue
            name = p.name.lower()
            if p.suffix.lower() in (".assets", ".asset") or name in ("globalgamemanagers", "maindata") or re.fullmatch(r"level\d+", name):
                paths.add(p.resolve())
    paths = sorted(paths)
    records=[]; errors=[]; bundles=[]; types=Counter(); cats=Counter()
    for i,p in enumerate(paths,1):
        try: rel=str(p.relative_to(base_root))
        except ValueError: rel=str(p)
        try: env=UnityPy.load(str(p))
        except Exception as e:
            errors.append({"file":rel,"stage":"bundle_load","error":str(e)[:350]}); continue
        local=[]; samples=[]
        for obj in env.objects:
            typ=getattr(getattr(obj,"type",None),"name","Unknown")
            try:
                data=obj.read(); nm=name_of(obj,data); tree=tree_of(obj); refs=[]; refs_in(tree,refs)
                fields={}
                for key in ("m_ClassName","m_Namespace","m_AssemblyName","m_Width","m_Height","m_Length","m_Frequency","m_Channels","m_SampleRate","m_Legacy","m_Enabled"):
                    v=tree.get(key)
                    if isinstance(v,(str,int,float,bool)) or v is None and key in tree: fields[key]=v
                if typ=="MonoBehaviour":
                    script=tree.get("m_Script",{})
                    if isinstance(script,dict):
                        fields["script_path_id"]=script.get("m_PathID",0)
                        fields["script_file_id"]=script.get("m_FileID",0)
                rec={"bundle":p.name,"bundle_path":rel,"source_kind":"assetbundle" if asset_root.resolve() in p.resolve().parents else "unity_serialized_file","path_id":int(getattr(obj,"path_id",0)),"type":typ,"name":nm,"category":classify(p.name,nm,typ),"fields":fields,"reference_count":len(refs),"references":refs[:250]}
                records.append(rec); local.append(rec); samples.append(nm); types[typ]+=1; cats[rec["category"]]+=1
            except Exception as e: errors.append({"file":rel,"path_id":int(getattr(obj,"path_id",0)),"type":typ,"stage":"object_read","error":str(e)[:250]})
        bundles.append({"path":rel,"size":p.stat().st_size,"objects":len(local),"name_samples":samples[:25]})
        if i%25==0: print("[audit] {}/{} Unity containers".format(i,len(paths)),flush=True)
    return records,errors,bundles,dict(types),dict(cats)

def build(game,out):
    if UnityPy is None: raise RuntimeError("UnityPy and .NET analysis tools are required: py -m pip install UnityPy Pillow dnfile dncil")
    game=game.resolve(); data=game/"Cuphead_Data" if (game/"Cuphead_Data").is_dir() else game
    if data.name.lower()!="cuphead_data": raise ValueError("Select Cuphead install folder or Cuphead_Data.")
    root=data/"StreamingAssets"/"AssetBundles"
    if not root.is_dir(): raise FileNotFoundError(str(root))
    out.mkdir(parents=True,exist_ok=True)
    deep_scan = scan_unity_containers(data, root, out)
    objects = deep_scan["objects"]
    errors = deep_scan["errors"]
    bundles = deep_scan["containers"]
    types = deep_scan["type_counts"]
    cats = {}
    for record in objects:
        record["bundle"] = record["container"]
        record["bundle_path"] = record["container_path"]
        record["category"] = classify(record["container"], record["name"], record["type"])
        cats[record["category"]] = cats.get(record["category"], 0) + 1
    managed = scan_managed_assemblies(data/"Managed", out)
    # Bind only against the serialized file named by each MonoBehaviour PPtr.
    file_index = SerializedFileIndex()
    scripts = defaultdict(list)
    for obj in objects:
        container = obj["container_path"]
        serialized = obj.get("serialized_file", "")
        file_index.add(container, serialized)
        if obj["type"] == "MonoScript":
            scripts[(container, serialized, obj["path_id"])].append(obj["fields"])
    links = []
    for component in deep_scan["scene_graph"]["script_components"]:
        target, resolution = file_index.target(component)
        if not component.get("serialized_file") or target is None:
            continue
        candidates = scripts.get((*target, component.get("script_path_id")), [])
        if len(candidates) != 1:
            continue
        sf = candidates[0]
        if sf.get("m_ClassName"):
            links.append({"bundle": pathlib.Path(component["container_path"]).name,
                          "container_path": component["container_path"],
                          "serialized_file": component["serialized_file"],
                          "path_id": component["path_id"], "class": sf["m_ClassName"],
                          "namespace": sf.get("m_Namespace"), "assembly": sf.get("m_AssemblyName"),
                          "resolution": resolution})
    bindings = {(x["container_path"], x["serialized_file"], x["path_id"]): x for x in links}
    for obj in objects:
        if obj["type"] == "MonoBehaviour":
            link = bindings.get((obj["container_path"], obj.get("serialized_file", ""), obj["path_id"]), {})
            obj["fields"].update(script_class=link.get("class", ""),
                                 script_namespace=link.get("namespace", ""),
                                 script_assembly=link.get("assembly", ""))
    groups=defaultdict(list)
    for x in objects:
        if x["category"] in ("menu_ui","menu_ui_candidate","player","enemy","boss","level_environment","audio","animation_vfx"):
            groups[x["category"]].append({"bundle":x["bundle"],"path_id":x["path_id"],"type":x["type"],"name":x["name"]})
    def count_regex(pattern):
        rx=re.compile(pattern,re.I)
        return sum(bool(rx.search(x["name"]+" "+x["bundle"])) for x in objects)
    checks=[
    {"system":"menu_frontend","status":"candidates_found" if groups["menu_ui"] or groups["menu_ui_candidate"] else "evidence_missing","evidence":{"named_candidates":len(groups["menu_ui"])+len(groups["menu_ui_candidate"])},"required_work":"Resolve frontend scenes, UI prefab hierarchy, button handlers, save slots, localization and screen transitions."},
    {"system":"world_map","status":"candidates_found" if count_regex(r"map|island|world|level.?select|stage.?select") else "evidence_missing","evidence":{"map_named_objects":count_regex(r"map|island|world|level.?select|stage.?select")},"required_work":"Resolve map scene graph, coordinates, path graph, stage IDs, unlock conditions and transitions."},
    {"system":"player","status":"inventory_found" if groups["player"] else "evidence_missing","evidence":{"player_objects":len(groups["player"]),"animation_clips":types.get("AnimationClip",0)},"required_work":"Map player prefabs, animation clips/events, input, movement physics, dash, parry, weapons, supers, damage and death."},
    {"system":"levels_scenes","status":"partial_inventory" if types.get("GameObject",0) or groups["level_environment"] else "evidence_missing","evidence":{"gameobjects":types.get("GameObject",0),"scene_assets":types.get("SceneAsset",0),"prefabs":types.get("PrefabInstance",0),"environment_candidates":len(groups["level_environment"])},"required_work":"Recover scene/prefab hierarchy, transforms, meshes, tilemaps, colliders, triggers, camera rails, checkpoints and stage scripting."},
    {"system":"enemies","status":"inventory_found" if groups["enemy"] else "evidence_missing","evidence":{"enemy_candidates":len(groups["enemy"])},"required_work":"Connect enemy prefabs to scripts, animation events, AI states, hitboxes, health, attacks, projectile patterns and drops."},
    {"system":"bosses","status":"inventory_found" if groups["boss"] else "evidence_missing","evidence":{"boss_candidates":len(groups["boss"])},"required_work":"Recover boss phase graphs, attack timelines, projectile patterns, weak points, damage thresholds, phase changes and defeat conditions."},
    {"system":"animation_vfx","status":"inventory_found" if types.get("AnimationClip",0) else "evidence_missing","evidence":{"clips":types.get("AnimationClip",0),"candidates":len(groups["animation_vfx"])},"required_work":"Extract animation curves, events, sprite bindings, particle parameters, timing and native playback data."},
    {"system":"audio","status":"inventory_found" if types.get("AudioClip",0) else "evidence_missing","evidence":{"audio_clips":types.get("AudioClip",0)},"required_work":"Export/transcode music and SFX, map event names to game events, implement mixer and 3DS audio playback."},
    {"system":"managed_game_logic","status":"cil_methods_extracted" if managed.get("methods_with_il", 0) else ("metadata_extracted" if managed["classes"] else ("assemblies_found_tool_missing" if managed["assemblies"] and dnfile is None else "metadata_not_extracted")),"evidence":{"assemblies":len(managed["assemblies"]),"managed_classes":len(managed["classes"]),"managed_methods":managed.get("method_count",0),"methods_with_il":managed.get("methods_with_il",0),"monobehaviours":types.get("MonoBehaviour",0),"monoscripts":types.get("MonoScript",0),"dnfile_available":managed.get("dnfile_available",False),"dncil_available":managed.get("dncil_available",False)},"required_work":"Use the exported CIL method dump to map Unity callbacks, state machines, physics, attacks, scene transitions and progression; map MonoScript references to assembly/type IDs, then reimplement required behavior in native C/C++."},
    {"system":"save_pause_progression","status":"candidates_found" if count_regex(r"save|profile|progress|unlock|pause|checkpoint") else "evidence_missing","evidence":{"named_candidates":count_regex(r"save|profile|progress|unlock|pause|checkpoint")},"required_work":"Trace save/profile serialization, pause state, checkpoints, currencies, unlocks and continue/new-game flow."},
    {"system":"native_3ds_runtime","status":"not_implemented","evidence":{"asset_inventory_is_not_gameplay_logic":True},"required_work":"Implement Cuphead-specific asset loaders, scene graph, menu/map, player, collision/physics, AI, boss state machines, audio, save and input."}]
    allfiles=[]
    for p in sorted(data.rglob("*")):
        if p.is_file():
            allfiles.append({"path":str(p.relative_to(game)),"size":p.stat().st_size,"extension":p.suffix.lower(),"sha256":digest(p) if p.suffix.lower() in (".dll",".exe",".config",".json",".assets",".resource",".ress") else None})
    roadmap=["managed_game_logic","menu_frontend","world_map","player","levels_scenes","enemies","bosses","animation_vfx","audio","save_pause_progression","native_3ds_runtime"]
    bundle_count=sum(1 for x in bundles if "/AssetBundles/" in x.get("path","").replace("\\","/"))
    report={"schema":2,"source":str(game),"unity_data":str(data),"bundles_scanned":bundle_count,"unity_serialized_containers_scanned":len(bundles),"unity_source_counts":deep_scan["source_counts"],"unity_typetree_dump":deep_scan.get("typetree_dump"),"scene_graph_counts":{k:len(v) for k,v in deep_scan["scene_graph"].items()},"objects_indexed":len(objects),"type_counts":types,"category_counts":cats,"bundles":bundles,"objects":objects,"script_links":links,"scene_graph":deep_scan["scene_graph"],"managed_assemblies":managed,"managed_method_dump":managed.get("il_dump"),"files":allfiles,"errors":errors,"system_readiness":checks,"implementation_order":roadmap,"limitations":["Categories based on names are discovery hints, not confirmed gameplay semantics.","Unity asset inspection does not execute or fully decompile C# gameplay logic.","This audit does not claim a playable native port."]}
    master=out/"CUPHEAD-FULL-RUNTIME-AUDIT.json"
    master.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    with (out/"CUPHEAD-IMPLEMENTATION-ROADMAP.md").open("w",encoding="utf-8") as f:
        f.write("# Cuphead 3DS runtime reconstruction roadmap\n\nBundles: {} | Objects: {} | Managed classes: {} | Errors: {}\n\n".format(len(bundles),len(objects),len(managed["classes"]),len(errors)))
        for c in checks:
            f.write("## {}\n\nStatus: {}\n\nEvidence: {}\n\nRequired work: {}\n\n".format(c["system"],c["status"],json.dumps(c["evidence"],ensure_ascii=False),c["required_work"]))
        f.write("## Implementation order\n\n")
        for i,x in enumerate(roadmap,1): f.write("{}. {}\n".format(i,x))
        f.write("\nThis is a source-data audit, not a completed port.\n")
    with (out/"CUPHEAD-OBJECT-INDEX.csv").open("w",newline="",encoding="utf-8-sig") as f:
        w=csv.DictWriter(f,fieldnames=["bundle","bundle_path","path_id","type","name","category","reference_count"]); w.writeheader()
        for x in objects: w.writerow({k:x.get(k) for k in w.fieldnames})
    summary={"bundles_scanned":bundle_count,"unity_containers_scanned":len(bundles),"objects_indexed":len(objects),"type_counts":types,"category_counts":cats,"managed_assemblies":len(managed["assemblies"]),"managed_classes":len(managed["classes"]),"managed_methods":managed.get("method_count",0),"methods_with_il":managed.get("methods_with_il",0),"scene_graph_counts":{k:len(v) for k,v in deep_scan["scene_graph"].items()},"unity_typetree_dump":deep_scan.get("typetree_dump"),"script_links":len(links),"parse_errors":len(errors),"systems":[{"system":x["system"],"status":x["status"]} for x in checks]}
    (out/"CUPHEAD-AUDIT-SUMMARY.json").write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding="utf-8")
    (out/"CUPHEAD-SCENE-GRAPH.json").write_text(json.dumps(deep_scan["scene_graph"],ensure_ascii=False,indent=2),encoding="utf-8")
    managed_index = {
        "assemblies": managed["assemblies"],
        "classes": managed["classes"],
        "type_references": managed.get("type_references", []),
        "method_count": managed.get("method_count", 0),
        "methods_with_il": managed.get("methods_with_il", 0),
        "il_dump": managed.get("il_dump"),
        "method_body_errors": managed.get("method_body_errors", []),
        "errors": managed.get("errors", []),
    }
    (out/"CUPHEAD-MANAGED-TYPE-INDEX.json").write_text(json.dumps(managed_index,ensure_ascii=False,indent=2),encoding="utf-8")
    archive=out/"CUPHEAD-FULL-RUNTIME-AUDIT.zip"
    with zipfile.ZipFile(archive,"w",zipfile.ZIP_DEFLATED) as z:
        for p in out.iterdir():
            if p.is_file() and p!=archive: z.write(p,p.name)
    return summary

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("game"); p.add_argument("--output",default="build/cuphead-full-runtime-audit"); a=p.parse_args(argv)
    try:
        r=build(pathlib.Path(a.game),pathlib.Path(a.output)); print(json.dumps(r,ensure_ascii=False,indent=2)); return 0
    except Exception as e:
        print("FULL AUDIT FAILED: {}: {}".format(type(e).__name__,e),file=sys.stderr); return 1
if __name__=="__main__": sys.exit(main())
