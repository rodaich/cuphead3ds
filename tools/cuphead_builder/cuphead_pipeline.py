#!/usr/bin/env python3
"""Cuphead asset preparation pipeline. Commands: check, probe [game], build [game]."""
import argparse, contextlib, importlib.util, io, json, os, pathlib, runpy, shutil, subprocess, sys, time
HERE=pathlib.Path(__file__).resolve().parent
REPO=HERE.parent.parent
sys.path.insert(0,str(REPO/"tools"))
import steam
sys.path.insert(0,str(HERE))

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
        path=resolve_game(path)
        data=locate_data(path); bundles=data/"StreamingAssets"/"AssetBundles"
        return {"ok":True,"install":str(data.parent),"data":str(data),"assetbundles":str(bundles),"bundles_found":bundles.is_dir(),"unity_player":(data/"UnityPlayer.dll").is_file()}
    except Exception as e: return {"ok":False,"error":str(e)}

def _run_python_script(script, argv):
    """Run a bundled helper in-process; this also works inside a PyInstaller executable."""
    previous = sys.argv
    try:
        sys.argv = [str(script)] + list(argv)
        try:
            runpy.run_path(str(script), run_name="__main__")
            return 0
        except SystemExit as exc:
            return int(exc.code or 0)
    finally:
        sys.argv = previous


def run(args):
    ap=argparse.ArgumentParser(description=__doc__); sub=ap.add_subparsers(dest="command",required=True)
    p=sub.add_parser("probe"); p.add_argument("game",nargs="?",default="")
    sub.add_parser("check")
    b=sub.add_parser("build"); b.add_argument("game",nargs="?",default=""); b.add_argument("--output",default="build/cuphead3ds")
    b.add_argument("--max-sprites",type=int,default=500); b.add_argument("--prefix",action="append",default=[])
    b.add_argument("--tex3ds",default=None); b.add_argument("--skip-preview-build",action="store_true"); a=ap.parse_args(args)
    if a.command=="check":
        result={"UnityPy":importlib.util.find_spec("UnityPy") is not None,"Pillow":importlib.util.find_spec("PIL") is not None,"tex3ds":shutil.which("tex3ds"),"cuphead_steam_install":steam.find_cuphead() or None}
        print(json.dumps(result,indent=2)); return 0 if result["UnityPy"] and result["Pillow"] else 2
    if a.command=="probe":
        result=probe(a.game); print(json.dumps(result,indent=2)); return 0 if result["ok"] else 2
    info=probe(a.game)
    if not info["ok"]: print(info["error"],file=sys.stderr); return 2
    if not info["bundles_found"]: print("Cuphead AssetBundles directory is missing: "+info["assetbundles"],file=sys.stderr); return 2
    out=pathlib.Path(a.output).expanduser().resolve(); out.mkdir(parents=True,exist_ok=True); inv=out/"cuphead-unitypy-inventory.json"; exp=out/"sprites"; py=sys.executable
    player_bundle=pathlib.Path(info["assetbundles"])/"atlas_player"
    sprite_source=player_bundle if player_bundle.exists() else pathlib.Path(info["assetbundles"])
    commands=[[py,str(HERE/"unitypy_inventory.py"),info["assetbundles"],"-o",str(inv)],
              [py,str(HERE/"unitypy_export_sprites.py"),str(sprite_source),"-o",str(exp),"--max",str(a.max_sprites)]]
    prefixes=a.prefix or ["cuphead_idle_","cuphead_run_","cuphead_jump_","cuphead_shoot_straight_"]
    for prefix in prefixes: commands[1].extend(["--prefix",prefix])
    started=time.time()
    for i,cmd in enumerate(commands,1):
        print("[{}/{}] {}".format(i,len(commands)," ".join(cmd)),flush=True)
        proc_code=_run_python_script(pathlib.Path(cmd[1]),cmd[2:])
        if proc_code: return proc_code
    manifest=json.loads((exp/"sprite-manifest.json").read_text(encoding="utf-8")); tex3ds=a.tex3ds or shutil.which("tex3ds"); converted=[]
    if tex3ds:
        t3xdir=out/"textures"; t3xdir.mkdir(exist_ok=True)
        for item in manifest["sprites"]:
            src=exp/item["file"]; dst=t3xdir/(src.stem+".t3x")
            proc=subprocess.run([tex3ds,"-i",str(src),"-o",str(dst)],capture_output=True,text=True)
            if proc.returncode: print("tex3ds failed for {}: {}".format(src.name,proc.stderr[-500:]),file=sys.stderr); continue
            converted.append({"name":item["name"],"file":str(dst.relative_to(out))})
    sdroot=out/"sdcard"/"3ds"/"Cuphead3DS"
    sdroot.mkdir(parents=True,exist_ok=True)
    staged=[]
    animation_lines=[]
    animation_prefixes=[("idle","cuphead_idle_"),("run","cuphead_run_"),("jump","cuphead_jump_"),("shoot","cuphead_shoot_straight_")]
    for group,prefix in animation_prefixes:
        count=0
        for item in manifest["sprites"]:
            if not item["name"].startswith(prefix) or count>=16: continue
            src=t3xdir/(pathlib.Path(item["file"]).stem+".t3x") if tex3ds else None
            if not src or not src.is_file(): continue
            shutil.copy2(src,sdroot/src.name)
            staged.append(src.name)
            animation_lines.append(group+"|"+src.name)
            count+=1
    (sdroot/"cuphead-preview-animations.txt").write_text("\n".join(animation_lines)+"\n",encoding="utf-8")
    preview={"attempted":False,"built":False,"reason":None,"path":None}
    make=shutil.which("make") or shutil.which("mingw32-make")
    if a.skip_preview_build:
        preview["reason"]="disabled by --skip-preview-build"
    elif not make:
        preview["reason"]="make was not found in PATH"
    elif not os.environ.get("DEVKITARM"):
        preview["reason"]="DEVKITARM is not set; install/configure devkitPro"
    elif len(staged)==0:
        preview["reason"]="no idle .t3x frames were converted; install tex3ds and export the idle sprites"
    else:
        preview["attempted"]=True
        cmd=[make,"-C",str(REPO/"cuphead_preview")]
        proc=subprocess.run(cmd,cwd=str(REPO))
        built=REPO/"cuphead_preview"/"cuphead_preview.3dsx"
        if proc.returncode==0 and built.is_file():
            target=sdroot/"cuphead_preview.3dsx"; shutil.copy2(built,target)
            preview.update({"built":True,"path":str(target)})
        else:
            preview["reason"]="native preview build failed with exit code {}".format(proc.returncode)
    install=sdroot/"README.txt"
    install.write_text("\n".join([
        "Copy this entire sdcard folder to the root of your 3DS SD card.",
        "Launch cuphead_preview.3dsx from the Homebrew Menu.",
        "The .t3x files are original Cuphead sprites converted for the native renderer.",
        "This is a renderer smoke test, not a playable game."
    ])+"\n",encoding="utf-8")
    report={"schema":2,"game":"Cuphead","source_data":info["data"],"inventory":str(inv),"sprite_source":str(sprite_source),"sprite_manifest":str(exp/"sprite-manifest.json"),
            "sprites_exported":len(manifest["sprites"]),"textures_converted":len(converted),"textures":converted,"tex3ds_available":bool(tex3ds),
            "sdcard_package":str(out/"sdcard"),"preview_frames_staged":staged,"preview_animation_counts":{g:sum(1 for line in animation_lines if line.startswith(g+"|")) for g,_ in animation_prefixes},"native_preview":preview,
            "elapsed_seconds":round(time.time()-started,2),
            "next_stage":"run the native preview on 3DS; then implement Cuphead movement, physics, collision and gameplay"}
    (out/"cuphead-build-report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    print(json.dumps(report,indent=2))
    return 0 if manifest["sprites"] else 3

def main(): return run(sys.argv[1:])
if __name__=="__main__": raise SystemExit(main())
