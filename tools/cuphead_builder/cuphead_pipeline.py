#!/usr/bin/env python3
"""Cuphead asset preparation pipeline. Commands: check, probe [game], build [game]."""
import argparse, importlib.util, json, os, pathlib, re, runpy, shutil, subprocess, sys, time
HERE=pathlib.Path(__file__).resolve().parent
REPO=HERE.parent.parent
sys.path.insert(0,str(REPO/"tools"))
import steam

def locate_data(path):
    p=pathlib.Path(path).expanduser().resolve()
    if (p/"Cuphead_Data").is_dir(): return p/"Cuphead_Data"
    if p.name.lower()=="cuphead_data" and p.is_dir(): return p
    raise ValueError("Not a Cuphead installation: expected Cuphead_Data in "+str(p))

def resolve_game(path):
    if path: return path
    found=steam.find_cuphead()
    if not found: raise ValueError("Cuphead was not found in Steam libraries. Pass the install path explicitly.")
    return found

def probe(path):
    try:
        path=resolve_game(path); data=locate_data(path); bundles=data/"StreamingAssets"/"AssetBundles"
        return {"ok":True,"install":str(data.parent),"data":str(data),"assetbundles":str(bundles),
          "bundles_found":bundles.is_dir(),"unity_player":(data/"UnityPlayer.dll").is_file()}
    except Exception as e: return {"ok":False,"error":str(e)}

def _run_python_script(script, argv):
    previous=sys.argv
    try:
        sys.argv=[str(script)]+list(argv)
        try:
            runpy.run_path(str(script),run_name="__main__")
            return 0
        except SystemExit as exc: return int(exc.code or 0)
    finally: sys.argv=previous

def classify_animation(name):
    n=name.lower()
    if any(x in n for x in ("shoot","fire","shot","attack","weapon")): return "shoot"
    if any(x in n for x in ("jump","fall","air","dash")): return "jump"
    if any(x in n for x in ("run","walk","move"," locomotion")): return "run"
    if any(x in n for x in ("idle","stand","wait","player")): return "idle"
    return "idle"

def run(args):
    ap=argparse.ArgumentParser(description=__doc__); sub=ap.add_subparsers(dest="command",required=True)
    p=sub.add_parser("probe"); p.add_argument("game",nargs="?",default="")
    sub.add_parser("check")
    b=sub.add_parser("build"); b.add_argument("game",nargs="?",default="")
    b.add_argument("--output",default="build/cuphead3ds"); b.add_argument("--max-sprites",type=int,default=500)
    b.add_argument("--prefix",action="append",default=[]); b.add_argument("--tex3ds",default=None); b.add_argument("--beta-manifest",default="")
    b.add_argument("--skip-preview-build",action="store_true"); a=ap.parse_args(args)
    if a.command=="check":
        result={"UnityPy":importlib.util.find_spec("UnityPy") is not None,"Pillow":importlib.util.find_spec("PIL") is not None,
          "tex3ds":shutil.which("tex3ds"),"cuphead_steam_install":steam.find_cuphead() or None}
        print(json.dumps(result,indent=2)); return 0 if result["UnityPy"] and result["Pillow"] else 2
    if a.command=="probe":
        result=probe(a.game); print(json.dumps(result,indent=2)); return 0 if result["ok"] else 2
    info=probe(a.game)
    if not info["ok"]: print(info["error"],file=sys.stderr); return 2
    if not info["bundles_found"]: print("Cuphead AssetBundles directory is missing: "+info["assetbundles"],file=sys.stderr); return 2
    out=pathlib.Path(a.output).expanduser().resolve(); out.mkdir(parents=True,exist_ok=True)
    inv=out/"cuphead-unitypy-inventory.json"; exp=out/"sprites"; bundles=pathlib.Path(info["assetbundles"])
    commands=[] if a.beta_manifest else [
      [str(HERE/"unitypy_inventory.py"),str(bundles),"-o",str(inv)],
      [str(HERE/"unitypy_export_sprites.py"),str(bundles),"-o",str(exp),"--max",str(a.max_sprites)]
    ]
    # Explicit filters remain opt-in. Default mode discovers actual Unity Sprite names.
    if a.prefix and not a.beta_manifest:
        for prefix in a.prefix: commands[1].extend(["--prefix",prefix])
    started=time.time()
    for i,cmd in enumerate(commands,1):
        print("[{}/{}] {}".format(i,len(commands)," ".join(cmd)),flush=True)
        code=_run_python_script(pathlib.Path(cmd[0]),cmd[1:])
        if code:
            # Preserve a machine-readable diagnostic even when Sprite decoding fails.
            if i == 2:
                manifest_path = exp / "sprite-manifest.json"
                if manifest_path.is_file():
                    try:
                        failed_manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                    except Exception as exc:
                        failed_manifest = {"error": "Could not parse sprite manifest: " + str(exc)}
                    failure_report = {
                        "schema": 4,
                        "game": "Cuphead",
                        "status": "blocked",
                        "failed_stage": "sprite_export",
                        "source_data": info["data"],
                        "sprite_source": str(bundles),
                        "sprite_manifest": str(manifest_path),
                        "sprites_exported": int(failed_manifest.get("exported", 0)),
                        "sprite_errors": int(failed_manifest.get("error_count", len(failed_manifest.get("errors", [])))),
                        "error_samples": failed_manifest.get("errors", [])[:20],
                        "elapsed_seconds": round(time.time() - started, 2),
                        "next_stage": "resolve the first stage-specific Sprite error and rerun export",
                    }
                    (out / "cuphead-build-report.json").write_text(
                        json.dumps(failure_report, indent=2, ensure_ascii=False), encoding="utf-8"
                    )
                    print(json.dumps(failure_report, indent=2, ensure_ascii=False), file=sys.stderr)
            return code
    beta_path=pathlib.Path(a.beta_manifest).expanduser().resolve() if a.beta_manifest else out/"beta-playable-manifest.json"
    if not a.beta_manifest:
        manifest=json.loads((exp/"sprite-manifest.json").read_text(encoding="utf-8"))
        classifier=HERE/"create_beta_playable_manifest.py"
        code=_run_python_script(classifier,["--input",str(exp/"sprite-manifest.json"),"--output",str(beta_path)])
        if code: return code
    beta=json.loads(beta_path.read_text(encoding="utf-8"))
    selected_rows=[row for row in beta.get("sprites",[]) if isinstance(row,dict) and isinstance(row.get("raw"),dict)]
    selected_rows=[row for row in selected_rows if row["raw"].get("file")]
    selected=[row["raw"] for row in selected_rows]
    source_root=pathlib.Path(a.beta_manifest).expanduser().resolve().parent if a.beta_manifest else exp
    manifest={"sprites":selected}
    tex3ds=a.tex3ds or shutil.which("tex3ds"); converted=[]; t3xdir=out/"textures"; t3xdir.mkdir(exist_ok=True)
    if tex3ds:
        for item in selected:
            src=source_root/item["file"]; dst=t3xdir/(src.stem+".t3x")
            proc=subprocess.run([tex3ds,"-i",str(src),"-o",str(dst)],capture_output=True,text=True)
            if proc.returncode:
                print("tex3ds failed for {}: {}".format(src.name,proc.stderr[-500:]),file=sys.stderr); continue
            row=next((r for r in selected_rows if r["raw"].get("file")==item["file"]),{})
            converted.append({"name":item.get("name",src.stem),"category":row.get("category","other"),"file":str(dst.relative_to(out))})
    sdroot=out/"sdcard"/"3ds"/"Cuphead3DS"; sdroot.mkdir(parents=True,exist_ok=True)
    asset_index=[]
    for item in converted:
        source=out/item["file"]
        category=item.get("category","other")
        category_dir=sdroot/"assets"/category
        category_dir.mkdir(parents=True,exist_ok=True)
        target=category_dir/source.name
        shutil.copy2(source,target)
        asset_index.append({"name":item["name"],"category":category,"file":str(target.relative_to(sdroot))})
    (sdroot/"cuphead-beta-assets.json").write_text(json.dumps({"selected_count":len(selected_rows),"converted_count":len(converted),"assets":asset_index},indent=2,ensure_ascii=False),encoding="utf-8")
    staged=[]; animation_lines=[]; counts={"idle":0,"run":0,"jump":0,"shoot":0}
    for item in selected:
        src=t3xdir/(pathlib.Path(item["file"]).stem+".t3x")
        if not src.is_file(): continue
        name=item.get("name","")
        match=re.fullmatch(r"cuphead_(idle|run|jump|shoot_straight)_(\d+)",name,re.I)
        if not match: continue
        group={"shoot_straight":"shoot"}.get(match.group(1).lower(),match.group(1).lower())
        if counts[group]>=16: continue
        shutil.copy2(src,sdroot/src.name); staged.append(src.name)
        animation_lines.append(group+"|"+src.name); counts[group]+=1
    (sdroot/"cuphead-preview-animations.txt").write_text("\n".join(animation_lines)+"\n",encoding="utf-8")
    preview={"attempted":False,"built":False,"reason":None,"path":None}
    make=shutil.which("make") or shutil.which("mingw32-make")
    if a.skip_preview_build: preview["reason"]="disabled by --skip-preview-build"
    elif not make: preview["reason"]="make was not found in PATH"
    elif not os.environ.get("DEVKITARM"): preview["reason"]="DEVKITARM is not set; install/configure devkitPro"
    
    else:
        preview["attempted"]=True; proc=subprocess.run([make,"-C",str(REPO/"cuphead_preview")],cwd=str(REPO))
        built=REPO/"cuphead_preview"/"cuphead_preview.3dsx"
        if proc.returncode==0 and built.is_file():
            target=sdroot/"cuphead_preview.3dsx"; shutil.copy2(built,target)
            preview.update({"built":True,"path":str(target)})
        else: preview["reason"]="native preview build failed with exit code {}".format(proc.returncode)
    (sdroot/"README.txt").write_text("\n".join([
      "Copy this entire sdcard folder to the root of your Azahar virtual SD card.",
      "Launch cuphead_preview.3dsx from the Homebrew Menu.",
      "This is a native renderer/gameplay-input prototype using converted local sprites, not the complete Cuphead game."
    ])+"\n",encoding="utf-8")
    report={"schema":3,"game":"Cuphead","source_data":info["data"],"inventory":str(inv),
      "sprite_source":str(bundles),"sprite_manifest":str(exp/"sprite-manifest.json") if not a.beta_manifest else None,"beta_playable_manifest":str(beta_path),
      "beta_selected_count":len(selected),"sprites_exported":len(manifest["sprites"]),"textures_converted":len(converted),"textures":converted,
      "tex3ds_available":bool(tex3ds),"sdcard_package":str(out/"sdcard"),"preview_frames_staged":staged,
      "preview_animation_counts":counts,"native_preview":preview,"elapsed_seconds":round(time.time()-started,2),
      "next_stage":"validate the converted sprite atlas and continue implementing Cuphead gameplay"}
    (out/"cuphead-build-report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    print(json.dumps(report,indent=2))
    return 0 if manifest["sprites"] else 3

def main(): return run(sys.argv[1:])
if __name__=="__main__": raise SystemExit(main())
