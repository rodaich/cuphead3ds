#!/usr/bin/env python3
"""Export Unity Sprite objects to PNG, discovering real names instead of assuming prefixes."""
import argparse, json, pathlib, re
try:
    import UnityPy
except ImportError:
    raise SystemExit("UnityPy is required: py -m pip install UnityPy")

def candidates(root):
    root=pathlib.Path(root)
    if root.is_file(): return [root]
    return sorted(p for p in root.rglob("*") if p.is_file() and
      (p.suffix.lower() in (".assets",".bundle",".assetbundle",".resource") or not p.suffix))

def get_name(obj,item):
    try:
        name=obj.peek_name()
        if name: return str(name)
    except Exception: pass
    for attr in ("name","m_Name","name_string"):
        try:
            name=getattr(item,attr,None)
            if name: return str(name)
        except Exception: pass
    return "sprite_"+str(getattr(obj,"path_id","unknown"))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("input"); ap.add_argument("-o","--output",default="build/cuphead-sprites")
    ap.add_argument("--prefix",action="append",default=[]); ap.add_argument("--contains",action="append",default=[])
    ap.add_argument("--max",type=int,default=500); ap.add_argument("--all",action="store_true")
    a=ap.parse_args(); root=pathlib.Path(a.input).expanduser().resolve()
    if not root.exists(): ap.error("Input path does not exist")
    paths=candidates(root); out=pathlib.Path(a.output); out.mkdir(parents=True,exist_ok=True)
    manifest=[]; seen=set(); failures=[]; discovered=[]; matched=0
    for path in paths:
        try:
            env=UnityPy.load(str(path))
            for obj in env.objects:
                if getattr(obj.type,"name",str(obj.type))!="Sprite": continue
                try:
                    item=obj.read(); name=get_name(obj,item)
                    if len(discovered)<200: discovered.append({"name":name,"bundle":path.name,"path_id":int(obj.path_id)})
                    matches=(not a.prefix and not a.contains) or a.all or any(name.startswith(x) for x in a.prefix) or any(x.lower() in name.lower() for x in a.contains)
                    if not matches: continue
                    matched+=1
                    image=getattr(item,"image",None)
                    if image is None: continue
                    key=(path.name,int(obj.path_id))
                    if key in seen: continue
                    seen.add(key)
                    safe=re.sub(r"[^A-Za-z0-9_.-]+","_",name).strip("._") or "sprite"
                    target=out/(safe+".png"); suffix=1
                    while target.exists(): target=out/(safe+"_"+str(suffix)+".png"); suffix+=1
                    image.save(target)
                    manifest.append({"name":name,"file":target.name,"width":image.width,"height":image.height,
                      "source_bundle":path.name,"path_id":int(obj.path_id)})
                    if len(manifest)>=max(1,a.max): break
                except Exception as e:
                    if len(failures)<200: failures.append({"bundle":path.name,"path_id":int(getattr(obj,"path_id",0)),"error":str(e)[:300]})
            if len(manifest)>=max(1,a.max): break
        except Exception as e:
            if len(failures)<200: failures.append({"bundle":path.name,"error":str(e)[:300]})
    doc={"schema":2,"source":str(root),"files_considered":len(paths),"matched_objects":matched,
      "exported":len(manifest),"discovered_samples":discovered,"sprites":manifest,"errors":failures}
    (out/"sprite-manifest.json").write_text(json.dumps(doc,indent=2,ensure_ascii=False),encoding="utf-8")
    print("Sprite objects matched:",matched)
    print("Exported",len(manifest),"sprites to",out.resolve())
    if not manifest: print("No sprites could be exported. See sprite-manifest.json for discovered names and errors.")
    return 0 if manifest else 2
if __name__=="__main__": raise SystemExit(main())
