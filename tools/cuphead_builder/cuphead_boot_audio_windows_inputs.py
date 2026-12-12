"""Stage an expendable Windows original for the boot audio observation.

Stream selected members to controlled destinations, never archive-defined
output paths. This is not a distributor, installer or DRM shim.
"""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request


ARCHIVE_MAX=512*1024**2
EXPANDED_MAX=3*1024**3
CHUNK=1024**2
TOKEN=r"[A-Za-z0-9_ .()'-]+"
DEVICES={"CON","PRN","AUX","NUL"}|{f"{p}{n}" for p in ("COM","LPT") for n in range(10)}
TOP={"cuphead.exe","unityplayer.dll","unitycrashhandler32.exe","unitycrashhandler64.exe",
     "steam_api.dll","steam_api64.dll","gameassembly.dll","baselib.dll"}


def need(ok):
    if not ok:
        raise ValueError("private_original_stage_refused")


def parse_listing(raw):
    need(len(raw)<2*CHUNK and "\n----------\n" in raw)
    file_rows=[]
    for text in raw.split("\n----------\n",1)[1].split("\n\n"):
        if not text.strip():
            continue
        fields={}
        for line in text.strip("\n").splitlines():
            key,sep,value=line.partition(" = ")
            need(sep and key not in fields)
            fields[key]=value
        name=fields.get("Path","")
        parts=tuple(name.replace("\\","/").split("/"))
        # Strict Windows-safe component names; no device names, traversal,
        # absolute paths, alternate streams or 7-Zip selection switches.
        need(0<len(parts)<=20 and all(0<len(x)<=120 and re.fullmatch(TOKEN,x) and
             not x.startswith("-") and not x.endswith((" ",".")) and
             x.split(".",1)[0].upper() not in DEVICES for x in parts))
        need(not any(k in fields for k in ("Symbolic Link","Hard Link","Alternate Stream","Reparse Point")))
        if fields.get("Folder")=="+" or fields.get("Attributes","").startswith("D"):
            continue
        n=fields.get("Size","")
        need(re.fullmatch(r"[0-9]{1,10}",n) and 0<=int(n)<=EXPANDED_MAX)
        file_rows.append((tuple(p.casefold() for p in parts),parts,name,int(n)))
    roots=[p[:-1] for p,_,_,_ in file_rows if p[-1]=="cuphead.exe"]
    need(len(roots)==1 and len(file_rows)<=4096)
    root=roots[0]
    chosen={}
    for lower,parts,selector,size in file_rows:
        if lower[:len(root)]!=root or len(lower)<=len(root):
            continue
        relative=lower[len(root):]
        if len(relative)==1 and relative[0] in TOP or len(relative)>1 and relative[0]=="cuphead_data":
            need(relative not in chosen)
            chosen[relative]=(parts[len(root):],selector,size)
    required={("cuphead.exe",),("cuphead_data","managed","assembly-csharp.dll"),
              ("cuphead_data","managed","unityengine.coremodule.dll"),
              ("cuphead_data","managed","unityengine.audiomodule.dll")}
    need(required<=chosen.keys() and sum(value[2] for value in chosen.values())<=EXPANDED_MAX and
         all(chosen[k][2]>0 for k in required))
    return tuple(chosen.values())


def select(process, dest, size):
    left=size
    with dest.open("xb") as out:
        while left:
            block=process.stdout.read(min(CHUNK,left))
            need(bool(block))
            out.write(block)
            left-=len(block)
        need(not process.stdout.read(1))
    need(process.wait(timeout=30)==0)


def stage(root,url,seven):
    source=urllib.parse.urlsplit(url)
    need(source.scheme=="https" and source.hostname)
    root.mkdir()
    archive=root/"installation.private.rar"
    target=root/"player"
    target.mkdir()
    try:
        request=urllib.request.Request(url,headers={"User-Agent":"Cuphead3DS-original-engine-verifier/1"})
        with urllib.request.urlopen(request,timeout=90) as response,archive.open("xb") as out:
            need(urllib.parse.urlsplit(response.geturl()).scheme=="https")
            total=0
            while block:=response.read(CHUNK):
                total+=len(block)
                need(total<=ARCHIVE_MAX)
                out.write(block)
        need(total>0)
        listed=subprocess.run([seven,"l","-slt","-sccUTF-8","--",str(archive)],capture_output=True,
                             check=True,encoding="utf-8",timeout=45)
        for parts,selector,size in parse_listing(listed.stdout):
            path=target.joinpath(*parts)
            path.parent.mkdir(parents=True,exist_ok=True)
            with subprocess.Popen([seven,"x","-so","-spd","--",str(archive),selector],
                                  stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
                try:
                    select(proc,path,size)
                except Exception:
                    proc.kill()
                    raise
    finally:
        archive.unlink(missing_ok=True)


def main():
    try:
        need(len(sys.argv)==2)
        url=os.environ.pop("CUPHEAD_INSTALLATION_URL","").strip()
        seven=shutil.which("7z")
        need(bool(seven))
        stage(Path(sys.argv[1]),url,seven)
        print("Original boot audio player: private staging complete")
        return 0
    except Exception:
        print("Original boot audio player: private staging refused")
        return 1


if __name__=="__main__":
    raise SystemExit(main())
