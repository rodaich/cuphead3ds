#!/usr/bin/env python3
"""Selectively export named Unity Sprite objects from a local Cuphead bundle to PNG."""
import argparse, json, pathlib, re
try:
    import UnityPy
except ImportError:
    raise SystemExit("UnityPy is required: py -m pip install UnityPy")

def main():
    ap=argparse.ArgumentParser(description=__doc__); ap.add_argument("input"); ap.add_argument("-o","--output",default="build/cuphead-sprites")
    ap.add_argument("--prefix",action="append",default=[]); ap.add_argument("--contains",action="append",default=[])
    ap.add_argument("--max",type=int,default=500); ap.add_argument("--all",action="store_true"); a=ap.parse_args()
    root=pathlib.Path(a.input).expanduser().resolve()
    if not root.exists(): ap.error("Input path does not exist")
    paths=[root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file() and (p.suffix.lower() in (".assets",".bundle",".assetbundle",".resource") or not p.suffix))
    out=pathlib.Path(a.output); out.mkdir(parents=True,exist_ok=True); manifest=[]; seen=set(); failures=[]
    for path in paths:
        try:
            env=UnityPy.load(str(path))
            for obj in env.objects:
                if getattr(obj.type,"name",str(obj.type))!="Sprite": continue
                try:
                    item=obj.read(); name=str(getattr(item,"name","") or "sprite")
                    if not a.all and not (any(name.startswith(x) for x in a.prefix) or any(x in name for x in a.contains)): continue
                    if name in seen: continue
                    image=item.image
                    if image is None: continue
                    seen.add(name); safe=re.sub(r"[^A-Za-z0-9_.-]+","_",name).strip("._") or "sprite"
                    target=out/(safe+".png"); suffix=1
                    while target.exists(): target=out/(safe+"_"+str(suffix)+".png"); suffix+=1
                    image.save(target)
                    manifest.append({"name":name,"file":target.name,"width":image.width,"height":image.height,"source_bundle":path.name,"path_id":int(obj.path_id)})
                    if len(manifest)>=a.max: break
                except Exception as e: failures.append({"bundle":path.name,"path_id":int(obj.path_id),"error":str(e)[:300]})
            if len(manifest)>=a.max: break
        except Exception as e: failures.append({"bundle":path.name,"error":str(e)[:300]})
    doc={"schema":1,"source":str(root),"exported":len(manifest),"sprites":manifest,"errors":failures}
    (out/"sprite-manifest.json").write_text(json.dumps(doc,indent=2,ensure_ascii=False),encoding="utf-8")
    print("Exported",len(manifest),"sprites to",out.resolve())
    if not manifest: print("No matching sprites. Try --all or broader --contains filters.")
    return 0 if manifest else 2
if __name__=="__main__": raise SystemExit(main())
