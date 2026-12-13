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
import time
import urllib.parse
import urllib.request


ARCHIVE_MAX=512*1024**2
EXPANDED_MAX=3*1024**3
CHUNK=1024**2
# The authorized separate asset archive is larger than 4 GiB. Keep the
# transport budget distinct from the limit on the one extracted member.
FX_ARCHIVE_MAX=5*1024**3
FX_TRANSFER_SECONDS=480
FX_CHUNK=4*CHUNK
FX_PHASES={"destination","source","transfer","transfer_budget","list","member","extract","header"}
DEVICES={"CON","PRN","AUX","NUL"}|{f"{p}{n}" for p in ("COM","LPT") for n in range(10)}
TOP={"cuphead.exe","unityplayer.dll","unitycrashhandler32.exe","unitycrashhandler64.exe",
     "steam_api.dll","steam_api64.dll","gameassembly.dll","baselib.dll"}


# 7-Zip -slt emits undefined path-valued properties as an empty
# value, but Rar5 reports Alternate Stream as a Boolean for every row.
# See ip7z/7zip: Rar5Handler.cpp (kProps/GetProperty), List.cpp
# (PrintItemInfo). Only the exact false marker is accepted for streams.
LINK_FIELDS=("Symbolic Link","Hard Link","Copy Link","Reparse Point","Link")


class StageError(ValueError):
    pass


def need(ok,label="stage_refused"):
    if not ok:
        raise StageError(label)


def listing_rows(raw):
    need(len(raw)<2*CHUNK and "\n----------\n" in raw,"listing_envelope_unverified")
    file_rows=[]
    for text in raw.split("\n----------\n",1)[1].split("\n\n"):
        if not text.strip():
            continue
        fields={}
        for line in text.strip("\n").splitlines():
            key,sep,value=line.partition(" = ")
            if sep:
                need(key not in fields,"duplicate_listing_property")
                fields[key]=value
        name=fields.get("Path")
        if not name:
            continue
        parts=tuple(name.replace("\\","/").split("/"))
        if fields.get("Folder")=="+" or "D" in fields.get("Attributes","").partition(" ")[0]:
            continue
        file_rows.append((tuple(p.casefold() for p in parts),parts,name,fields))
    return file_rows

def parse_listing(raw):
    file_rows=listing_rows(raw)
    roots=[p[:-1] for p,_,_,_ in file_rows if p[-1]=="cuphead.exe"]
    need(len(roots)==1 and len(file_rows)<=4096,"executable_scope_unverified")
    root=roots[0]
    chosen={}
    for lower,parts,selector,fields in file_rows:
        # A benign unrelated document need not use the same filename subset.
        # Unsafe paths are rejected even in skipped rows rather than relied on
        # for selecting a parent.
        need(0<len(parts)<=32 and all(0<len(x)<=180 and x not in (".","..") and
             not any(c in x for c in ':\x00\n\r*?"<>|') and
             not x.startswith(("-","@")) and not x.endswith((" ",".")) and
             x.split(".",1)[0].upper() not in DEVICES for x in parts),"unsafe_archive_path")
        if lower[:len(root)]!=root or len(lower)<=len(root):
            continue
        relative=lower[len(root):]
        if len(relative)==1 and relative[0] in TOP or len(relative)>1 and relative[0]=="cuphead_data":
            need(fields.get("Alternate Stream","-")=="-","alternate_stream_entry")
            need(not any(fields.get(k,"") for k in LINK_FIELDS),"linked_archive_entry")
            win_attrs,_,posix_attrs=fields.get("Attributes","").partition(" ")
            need("L" not in win_attrs and not posix_attrs.lstrip().startswith("l"),
                 "linked_archive_attributes")
            need(fields.get("Encrypted","-")=="-","encrypted_archive_entry")
            n=fields.get("Size","")
            need(re.fullmatch(r"[0-9]{1,10}",n) and 0<=int(n)<=EXPANDED_MAX,"entry_size_unverified")
            need(relative not in chosen,"duplicate_installation_member")
            chosen[relative]=(parts[len(root):],selector,int(n))
    required={("cuphead.exe",),("cuphead_data","managed","assembly-csharp.dll"),
              ("cuphead_data","managed","unityengine.coremodule.dll"),
              ("cuphead_data","managed","unityengine.audiomodule.dll")}
    need(required<=chosen.keys() and sum(value[2] for value in chosen.values())<=EXPANDED_MAX and
         all(chosen[k][2]>0 for k in required),"installation_scope_unverified")
    return tuple(chosen.values())

def select(process, dest, size):
    left=size
    with dest.open("xb") as out:
        while left:
            block=process.stdout.read(min(CHUNK,left))
            need(bool(block),"entry_truncated")
            out.write(block)
            left-=len(block)
        need(not process.stdout.read(1),"entry_extent_unverified")
    need(process.wait(timeout=30)==0,"archive_member_read_failed")


def stage(root,url,seven):
    source=urllib.parse.urlsplit(url)
    need(source.scheme=="https" and source.hostname,"source_url_unverified")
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
                need(total<=ARCHIVE_MAX,"archive_transfer_limit")
                out.write(block)
        need(total>0)
        try:
            listed=subprocess.run([seven,"l","-slt","-sccUTF-8","--",str(archive)],capture_output=True,
                                  check=True,encoding="utf-8",timeout=45)
        except (OSError,UnicodeError,subprocess.SubprocessError):
            raise StageError("archive_listing_failed") from None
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


def parse_fx_listing(raw):
    # Exact name from the authenticated original loader, not a glob or
    # "first matching" asset. Never extract other bundle archive members.
    candidates=[(parts,selector,fields) for lower,parts,selector,fields in listing_rows(raw)
                if lower[-1]=="tex_screen_fx"]
    need(len(candidates)==1,"fx_member_ambiguous_or_missing")
    parts,selector,fields=candidates[0]
    need(0<len(parts)<=32 and parts[-1]=="tex_screen_fx" and
         all(0<len(x)<=180 and x not in (".","..") and
             not any(c in x for c in ':\x00\n\r*?"<>|') and
             not x.startswith(("-","@")) and not x.endswith((" ",".")) and
             x.split(".",1)[0].upper() not in DEVICES for x in parts),"fx_member_path_unverified")
    win_attrs,_,posix_attrs=fields.get("Attributes","").partition(" ")
    need(fields.get("Alternate Stream","-")=="-" and not any(fields.get(k,"") for k in LINK_FIELDS) and
         "L" not in win_attrs and not posix_attrs.lstrip().startswith("l") and
         fields.get("Encrypted","-")=="-","fx_member_linked_or_encrypted")
    size=fields.get("Size","")
    need(re.fullmatch(r"[0-9]{1,9}",size) and 8<=int(size)<=512*CHUNK,"fx_member_size_unverified")
    return selector,int(size)


def fetch_fx_archive(url,archive,*,opener=None,now=None):
    opener=opener or urllib.request.urlopen
    now=now or time.monotonic
    source=urllib.parse.urlsplit(url)
    need(source.scheme=="https" and source.hostname,"source")
    deadline=now()+FX_TRANSFER_SECONDS
    total=0
    request=urllib.request.Request(url,headers={"User-Agent":"Cuphead3DS-original-engine-verifier/1"})
    with opener(request,timeout=60) as response,archive.open("xb") as out:
        need(urllib.parse.urlsplit(response.geturl()).scheme=="https","source")
        while block:=response.read(FX_CHUNK):
            total+=len(block)
            need(total<=FX_ARCHIVE_MAX and now()<deadline,"transfer_budget")
            out.write(block)
    need(total>0 and now()<deadline,"transfer_budget")
    return total


def stage_fx(root,url,seven):
    dst=root/"player/Cuphead_Data/StreamingAssets/AssetBundles/tex_screen_fx"
    if dst.is_file() and not dst.is_symlink():
        return "present"
    need(not dst.exists() and not dst.is_symlink(),"destination")
    archive=root/"screen-fx-assets.private.archive"
    temporary=root/"screen-fx.private.bundle"
    phase="transfer"
    try:
        fetch_fx_archive(url,archive)
        phase="list"
        raw=subprocess.run([seven,"l","-slt","-sccUTF-8","--",str(archive)],capture_output=True,
                           check=True,encoding="utf-8",timeout=60).stdout
        phase="member"
        selector,size=parse_fx_listing(raw)
        phase="extract"
        with subprocess.Popen([seven,"x","-so","-spd","--",str(archive),selector],
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL) as proc:
            try:
                select(proc,temporary,size)
            except Exception:
                proc.kill()
                raise
        phase="header"
        with temporary.open("rb") as fetched:
            need(fetched.read(8)==b"UnityFS\0","header")
        phase="destination"
        dst.parent.mkdir(parents=True,exist_ok=True)
        need(not dst.exists() and not dst.is_symlink(),"destination")
        temporary.rename(dst)
        return "extracted"
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        safe=str(exc) if isinstance(exc,StageError) and str(exc) in FX_PHASES else phase
        raise StageError(safe) from None
    finally:
        archive.unlink(missing_ok=True)
        temporary.unlink(missing_ok=True)


def main():
    try:
        need(len(sys.argv)==2)
        url=os.environ.pop("CUPHEAD_INSTALLATION_URL","").strip()
        seven=shutil.which("7z")
        if not seven and os.name=="nt":
            candidate=Path(os.environ.get("ProgramFiles","C:/Program Files"))/"7-Zip"/"7z.exe"
            if candidate.is_file():
                seven=str(candidate)
        need(bool(seven),"archive_utility_unavailable")
        stage(Path(sys.argv[1]),url,seven)
        print("Original boot audio player: private staging complete")
        asset_url=os.environ.pop("CUPHEAD_ASSETBUNDLE_URL","").strip()
        if asset_url:
            try:
                origin=stage_fx(Path(sys.argv[1]),asset_url,seven)
            except (OSError,ValueError,subprocess.SubprocessError) as exc:
                phase=str(exc) if isinstance(exc,StageError) and str(exc) in FX_PHASES else "destination"
                print(f"Original first Start FX Windows input: staged=false phase={phase}")
            else:
                print(f"Original first Start FX Windows input: staged=true phase={origin}")
        return 0
    except StageError as exc:
        print(f"Original boot audio player: staging={exc}")
        return 1
    except Exception:
        print("Original boot audio player: staging=source_read_failed")
        return 1


if __name__=="__main__":
    raise SystemExit(main())
