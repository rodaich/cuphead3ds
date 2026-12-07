#!/usr/bin/env python3
"""Inventory Cuphead Unity assets locally. No game assets are written to the repository."""
import argparse, collections, json, pathlib
try:
    import UnityPy
except ImportError:
    raise SystemExit("UnityPy is required: py -m pip install UnityPy")

def candidates(root):
    root=pathlib.Path(root)
    if root.is_file(): yield root; return
    for p in root.rglob("*"):
        if p.is_file() and (p.suffix.lower() in (".assets",".bundle",".assetbundle",".resource") or not p.suffix): yield p

def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("input"); ap.add_argument("-o","--output",default="cuphead-unitypy-inventory.json"); a=ap.parse_args()
    root=pathlib.Path(a.input).expanduser().resolve()
    if not root.exists(): ap.error("Input path does not exist: "+str(root))
    counts=collections.Counter(); errors=[]; scanned=0; versions=collections.Counter(); samples=collections.defaultdict(list)
    for path in candidates(root):
        scanned+=1
        try:
            env=UnityPy.load(str(path))
            for obj in env.objects:
                typ=getattr(obj.type,"name",str(obj.type)); counts[typ]+=1
                if len(samples[typ])<8:
                    try:
                        name=getattr(obj.read(),"name","")
                        if name: samples[typ].append(str(name))
                    except Exception: pass
            for f in getattr(env,"files",{}).values():
                v=getattr(f,"unity_version",None)
                if v: versions[str(v)]+=1
        except Exception as e: errors.append({"file":path.name,"error":str(e)[:400]})
    report={"schema":1,"input":str(root),"files_scanned":scanned,"object_counts":dict(sorted(counts.items())),"unity_versions":dict(versions),"sample_names":dict(samples),"errors":errors}
    out=pathlib.Path(a.output); out.parent.mkdir(parents=True,exist_ok=True); out.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding="utf-8")
    print(json.dumps({k:report[k] for k in ("files_scanned","object_counts","unity_versions")},indent=2)); print("Report:",out.resolve())
    return 0 if scanned and not errors else (1 if not scanned else 2)
if __name__=="__main__": raise SystemExit(main())
