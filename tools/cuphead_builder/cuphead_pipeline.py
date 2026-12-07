#!/usr/bin/env python3
"""Cuphead asset preparation pipeline. Commands: check, probe [game], build [game]."""
import argparse, importlib.util, json, pathlib, shutil, subprocess, sys, time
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

def run(args):
    ap=argparse.ArgumentParser(description=__doc__); sub=ap.add_subparsers(dest="command",required=True)
    p=sub.add_parser("probe"); p.add_argument("game",nargs="?",default="")
    sub.add_parser("check")
    b=sub.add_parser("build"); b.add_argument("game",nargs="?",default=""); b.add_argument("--output",default="build/cuphead3ds")
    b.add_argument("--max-sprites",type=int,default=500); b.add_argument("--prefix",action="append",default=[])
    b.add_argument("--tex3ds",default=None); a=ap.parse_args(args)
    if a.command=="check":
        result={"UnityPy":importlib.util.find_spec("UnityPy") is not None,"Pillow":importlib.util.find_spec("PIL") is not None,"tex3ds":shutil.which("tex3ds"),"cuphead_steam_install":steam.find_cuphead() or None}
        print(json.dumps(result,indent=2)); return 0 if result["UnityPy"] and result["Pillow"] else 2
    if a.command=="probe":
        result=probe(a.game); print(json.dumps(result,indent=2)); return 0 if result["ok"] else 2
    info=probe(a.game)
    if not info["ok"]: print(info["error"],file=sys.stderr); return 2
    if not info["bundles_found"]: print("Cuphead AssetBundles directory is missing: "+info["assetbundles"],file=sys.stderr); return 2
    out=pathlib.Path(a.output).expanduser().resolve(); out.mkdir(parents=True,exist_ok=True); inv=out/"cuphead-unitypy-inventory.json"; exp=out/"sprites"; py=sys.executable
    commands=[[py,str(HERE/"unitypy_inventory.py"),info["assetbundles"],"-o",str(inv)],
              [py,str(HERE/"unitypy_export_sprites.py"),info["assetbundles"],"-o",str(exp),"--max",str(a.max_sprites)]]
    prefixes=a.prefix or ["cuphead_idle_","cuphead_run_","cuphead_jump_","cuphead_shoot_straight_"]
    for prefix in prefixes: commands[1].extend(["--prefix",prefix])
    started=time.time()
    for i,cmd in enumerate(commands,1):
        print("[{}/{}] {}".format(i,len(commands)," ".join(cmd)),flush=True)
        proc=subprocess.run(cmd,cwd=str(REPO))
        if proc.returncode: return proc.returncode
    manifest=json.loads((exp/"sprite-manifest.json").read_text(encoding="utf-8")); tex3ds=a.tex3ds or shutil.which("tex3ds"); converted=[]
    if tex3ds:
        t3xdir=out/"textures"; t3xdir.mkdir(exist_ok=True)
        for item in manifest["sprites"]:
            src=exp/item["file"]; dst=t3xdir/(src.stem+".t3x")
            proc=subprocess.run([tex3ds,"-i",str(src),"-o",str(dst)],capture_output=True,text=True)
            if proc.returncode: print("tex3ds failed for {}: {}".format(src.name,proc.stderr[-500:]),file=sys.stderr); continue
            converted.append({"name":item["name"],"file":str(dst.relative_to(out))})
    report={"schema":1,"game":"Cuphead","source_data":info["data"],"inventory":str(inv),"sprite_manifest":str(exp/"sprite-manifest.json"),
            "sprites_exported":len(manifest["sprites"]),"textures_converted":len(converted),"textures":converted,"tex3ds_available":bool(tex3ds),
            "elapsed_seconds":round(time.time()-started,2),"next_stage":"native Cuphead sprite runtime integration; this asset stage does not produce playable gameplay"}
    (out/"cuphead-build-report.json").write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    print(json.dumps(report,indent=2)); return 0 if manifest["sprites"] else 3

def main(): return run(sys.argv[1:])
if __name__=="__main__": raise SystemExit(main())
