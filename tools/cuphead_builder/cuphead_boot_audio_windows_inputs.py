"""Stage an expendable Windows original for the boot audio observation.

Stream selected members to controlled destinations, never archive-defined
output paths. This is not a distributor, installer or DRM shim.
"""
import hashlib
import os
from pathlib import Path
import re
import shutil
import stat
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
# Five leaf prefixes assigned by the pinned original AssetBundleLoader .cctor.
BUNDLE_PREFIX=re.compile(r"(?:atlas|music|font|tmpfont|tex)_[a-z0-9_]{1,142}")
BUNDLE_EXPANDED_MAX=10*1024**3
BUNDLE_FILE_MAX=1024**3
BUNDLE_PHASES={"list","tree_scope","tree_extract","tree_verify","tree_publish"}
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


def listing_rows(raw,*,include_folders=False):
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
        if not include_folders and (fields.get("Folder")=="+" or "D" in fields.get("Attributes","").partition(" ")[0]):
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


def parse_bundle_scope(raw):
    anchor,_=parse_fx_listing(raw)
    exact_root=tuple(anchor.replace("\\","/").split("/")[:-1])
    scope=tuple(part.casefold() for part in exact_root)
    rows={}
    parents=set()
    count=0
    for lower,parts,selector,fields in listing_rows(raw,include_folders=True):
        count+=1
        need(count<=12000,"tree_scope")
        # An explicit parent row must be a real directory, not a redirect
        # or an NTFS alternate stream. Implicit archive parents are allowed.
        if len(lower)<=len(scope) and lower==scope[:len(lower)]:
            attrs,_,posix=fields.get("Attributes","").partition(" ")
            need(parts==exact_root[:len(parts)] and lower not in parents and
                 (fields.get("Folder")=="+" or "D" in attrs) and
                 "L" not in attrs and not posix.lstrip().startswith("l") and
                 fields.get("Alternate Stream","-")=="-" and
                 not any(fields.get(k,"") for k in LINK_FIELDS),"tree_scope")
            parents.add(lower)
            continue
        # Include only immediate siblings of the unique FX anchor. Ignore
        # unrelated roots and files not addressed by the original loader.
        if lower[:-1]!=scope or not BUNDLE_PREFIX.fullmatch(lower[-1]):
            continue
        need(parts[:-1]==exact_root and parts[-1]==lower[-1],"tree_scope")
        need(all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_. -]{0,179}",x) and
                 not x.endswith((" ",".")) and x.split(".",1)[0].upper() not in DEVICES
                 for x in parts),"tree_scope")
        attrs,_,posix=fields.get("Attributes","").partition(" ")
        need(fields.get("Folder","-")=="-" and "D" not in attrs and "L" not in attrs and
             not posix.lstrip().startswith("l") and fields.get("Alternate Stream","-")=="-" and
             not any(fields.get(k,"") for k in LINK_FIELDS) and
             fields.get("Encrypted","-")=="-","tree_scope")
        name=parts[-1]
        length=fields.get("Size","")
        need(name not in rows and re.fullmatch(r"[0-9]{1,10}",length) and
             8<=int(length)<=BUNDLE_FILE_MAX,"tree_scope")
        rows[name]=(parts,selector,int(length))
    need("tex_screen_fx" in rows and len(rows)<=8192 and
         sum(entry[2] for entry in rows.values())<=BUNDLE_EXPANDED_MAX,"tree_scope")
    return rows


def local_regular(path,kind):
    info=path.stat(follow_symlinks=False)
    return kind(info.st_mode) and not (
        getattr(info,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT)


def check_bundle(path,length):
    need(local_regular(path,stat.S_ISREG) and path.stat().st_size==length,"tree_verify")
    with path.open("rb") as file:
        need(file.read(8)==b"UnityFS\0","tree_verify")


def stage_bundle_scope(root,url,seven):
    target=root/"player/Cuphead_Data/StreamingAssets/AssetBundles"
    archive=root/"startup-bundles.private.archive"
    spool=root/"startup-bundles.private"
    selectors=root/"startup-bundles.private.list"
    state="transfer"
    try:
        fetch_fx_archive(url,archive)
        state="list"
        raw=subprocess.run([seven,"l","-slt","-sccUTF-8","--",str(archive)],capture_output=True,
                           check=True,encoding="utf-8",timeout=60).stdout
        state="tree_scope"
        rows=parse_bundle_scope(raw)
        spool.mkdir()
        with selectors.open("x",encoding="ascii",newline="\n") as stream:
            for _,selector,_ in rows.values():
                # Reuse the exact safe archive selector. No pattern matches.
                stream.write(selector+"\n")
        state="tree_extract"
        subprocess.run([seven,"x","-spd","-scsUTF-8","-y",f"-o{spool}",f"-i@{selectors}",
                        "--",str(archive)],check=True,stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL,timeout=420)
        state="tree_verify"
        subtree=spool
        for part in rows["tex_screen_fx"][0][:-1]:
            subtree=subtree/part
            need(local_regular(subtree,stat.S_ISDIR),"tree_verify")
        # Verify the entire scope before installing any names in the player.
        need({p.name for p in subtree.iterdir()}==rows.keys(),"tree_verify")
        for name,(_,_,size) in rows.items():
            check_bundle(subtree/name,size)
        state="tree_publish"
        target.mkdir(parents=True,exist_ok=True)
        player=root/"player"
        for path in (player,player/"Cuphead_Data",target.parent,target):
            need(local_regular(path,stat.S_ISDIR),"tree_publish")
        new=[]
        for name,(_,_,size) in rows.items():
            src,dst=subtree/name,target/name
            if dst.exists() or dst.is_symlink():
                # Never replace a distinct original input from the install.
                check_bundle(dst,size)
                with src.open("rb") as a,dst.open("rb") as b:
                    need(hashlib.file_digest(a,"sha256").digest()==hashlib.file_digest(b,"sha256").digest(),
                         "tree_publish")
            else:
                new.append((src,dst))
        moved=[]
        try:
            for src,dst in new:
                src.rename(dst)
                moved.append(dst)
        except OSError:
            for dst in moved:
                dst.unlink(missing_ok=True)
            raise
        return len(rows),len(new)
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        safe=str(exc) if isinstance(exc,StageError) and str(exc) in FX_PHASES|BUNDLE_PHASES else state
        raise StageError(safe) from None
    finally:
        archive.unlink(missing_ok=True)
        selectors.unlink(missing_ok=True)
        if spool.is_dir():
            shutil.rmtree(spool)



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


# Same Assembly-CSharp edition admitted by the original observer, not an
# authenticity verdict on the native player or any store entitlement.
LOCAL_GAME_SHA256="d0eafb33fedb0eedcd5eda6d2423cc7b9fcb2e60c40e92814a0ff785e2d9cbed"
LOCAL_REQUIRED=frozenset({
    "cuphead.exe","cuphead_data/managed/assembly-csharp.dll","cuphead_data/managed/mscorlib.dll",
    "cuphead_data/managed/unityengine.coremodule.dll","cuphead_data/managed/unityengine.audiomodule.dll",
    "cuphead_data/streamingassets/assetbundles/tex_screen_fx",
})
LOCAL_MOD_MARKERS=frozenset({"steam_emu.ini","steam_settings","cream_api.ini","goldberg_emu",
                             "bepinex","melonloader","winhttp.dll","version.dll"})


def local_stat(path):
    info=path.lstat()
    need(not path.is_symlink() and not (getattr(info,"st_file_attributes",0)&0x400),
         "local_link_refused")
    return info


def stage_local(root,source):
    """Copy a caller-selected, clean licensed installation for a private trial.
    No URLs, registry, firewall, launcher or game processes are touched here.
    """
    source=source.absolute()
    root=root.absolute()
    need(all(x not in (".","..") for x in (*source.parts,*root.parts)),"local_scope_refused")
    for part in (*reversed(source.parents),source,*reversed(root.parent.parents),root.parent):
        need(stat.S_ISDIR(local_stat(part).st_mode),"local_directory_required")
    source=source.resolve(strict=True)
    dest=root.parent.resolve(strict=True)/root.name
    need(not dest.is_relative_to(source) and not source.is_relative_to(dest),"local_scope_refused")
    need(not dest.exists() and not dest.is_symlink(),"local_output_exists")
    rows={}
    nodes=set()
    total=0
    agenda=[(source,())]
    while agenda:
        directory,rel=agenda.pop()
        for path in directory.iterdir():
            parts=(*rel,path.name)
            lower="/".join(parts).casefold()
            name=path.name.casefold()
            need(name not in LOCAL_MOD_MARKERS,"local_modified_player_marker")
            if not rel and name not in TOP and name!="cuphead_data":
                continue
            need(0<len(parts)<=32 and len(path.name)<=180 and not any(c in path.name for c in ':\x00\n\r*?"<>|') and
                 not path.name.endswith((" ",".")) and not path.name.startswith(("-","@")) and
                 path.name.split(".",1)[0].upper() not in DEVICES,"local_scope_refused")
            need(lower not in nodes and len(nodes)<4096,"local_duplicate_or_limit")
            nodes.add(lower)
            info=local_stat(path)
            if stat.S_ISDIR(info.st_mode):
                need(parts[0].casefold()=="cuphead_data","local_scope_refused")
                agenda.append((path,parts))
                continue
            need(stat.S_ISREG(info.st_mode) and info.st_nlink==1,"local_nonregular_refused")
            total+=info.st_size
            need(total<=EXPANDED_MAX+BUNDLE_EXPANDED_MAX,"local_byte_limit")
            rows[lower]=(path,parts,info)
    need(LOCAL_REQUIRED<=rows.keys() and all(rows[k][2].st_size for k in LOCAL_REQUIRED),
         "local_required_original_files")
    dest.mkdir(mode=0o700)
    try:
        for key,(path,parts,observed) in rows.items():
            target=(dest/"player").joinpath(*parts)
            target.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
            signature=lambda x:(x.st_dev,x.st_ino,x.st_size,x.st_mtime_ns)
            checksum=hashlib.sha256() if key=="cuphead_data/managed/assembly-csharp.dll" else None
            left=observed.st_size
            need(signature(local_stat(path))==signature(observed),"local_source_changed")
            with path.open("rb") as inp,target.open("xb") as out:
                need(signature(os.fstat(inp.fileno()))==signature(observed),"local_source_changed")
                if key=="cuphead_data/streamingassets/assetbundles/tex_screen_fx":
                    need(inp.read(8)==b"UnityFS\0","local_fx_header")
                    inp.seek(0)
                while left:
                    chunk=inp.read(min(CHUNK,left))
                    need(bool(chunk),"local_source_changed")
                    out.write(chunk)
                    if checksum is not None:
                        checksum.update(chunk)
                    left-=len(chunk)
                need(not inp.read(1) and signature(os.fstat(inp.fileno()))==signature(observed),
                     "local_source_changed")
            if checksum is not None:
                need(checksum.hexdigest()==LOCAL_GAME_SHA256,"local_wrong_managed_edition")
    except BaseException:
        shutil.rmtree(dest)
        raise

def main():
    try:
        if len(sys.argv)==4 and sys.argv[2]=="--local-install":
            stage_local(Path(sys.argv[1]),Path(sys.argv[3]))
            print("Original boot audio player: private local staging complete; launched=false")
            return 0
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
                verified,added=stage_bundle_scope(Path(sys.argv[1]),asset_url,seven)
            except StageError as exc:
                phase=str(exc) if str(exc) in FX_PHASES|BUNDLE_PHASES else "tree_scope"
                print(f"Original Windows startup bundles: phase={phase}; full_scope=false")
                try:
                    origin=stage_fx(Path(sys.argv[1]),asset_url,seven)
                except StageError as fx:
                    phase=str(fx) if str(fx) in FX_PHASES else "destination"
                    print(f"Original first Start FX Windows input: staged=false phase={phase}")
                else:
                    print(f"Original first Start FX Windows input: staged=true phase={origin}")
            else:
                print(f"Original Windows startup bundles: verified={verified} added={added}; playability=false")
                print("Original first Start FX Windows input: staged=true phase=verified_scope")
        return 0
    except StageError as exc:
        print(f"Original boot audio player: staging={exc}")
        return 1
    except Exception:
        print("Original boot audio player: staging=source_read_failed")
        return 1


if __name__=="__main__":
    raise SystemExit(main())
