"""Extract read-only Windows Cuphead inputs for the opening compiler.

Nothing here launches or extracts the Windows player or store libraries.
Diagnostics report fixed phase names only; never private paths or content.
"""
import argparse
from pathlib import Path
import re
import stat
import subprocess
import tempfile

from .cuphead_boot_audio_windows_inputs import DEVICES, LINK_FIELDS, StageError, listing_rows, local_regular, need
from .cuphead_opening_managed_scan import NAMES


REQUIRED={("Managed", n) for n in NAMES}|{("globalgamemanagers",),("level0",)}
DATA_FILE=re.compile(r"(?:globalgamemanagers(?:\.assets)?|level(?:0|[1-9][0-9]{0,2})|"
                     r"(?:resources|sharedassets(?:0|[1-9][0-9]{0,2}))\.(?:assets|resource))(?:\.(?:resS|resource))?")
PART=re.compile(r"[A-Za-z0-9_][A-Za-z0-9_. ()+-]{0,179}")
MANAGED=re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,128}\.dll")
SIGS=(b"PK\x03\x04", b"7z\xbc\xaf\x27\x1c", b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01\x00")
PHASES={"response_not_archive","list","scope","extract","verify","destination"}


def accepted_path(parts):
    return 0<len(parts)<=32 and all(PART.fullmatch(x) and not x.endswith((" ",".")) and
                                    x.split(".",1)[0].upper() not in DEVICES for x in parts)


def selected_file(relative):
    return ((len(relative)==1 and DATA_FILE.fullmatch(relative[0])) or
            (len(relative)==2 and relative[0]=="Managed" and MANAGED.fullmatch(relative[1])))


def regular_fields(fields, *, directory=False):
    attrs,_,posix=fields.get("Attributes","").partition(" ")
    tokens=posix.split()
    # ZIP can report a hex Unix mode followed by 0rw------- when
    # external_attr has permissions but no file-kind bits (Python zipfile).
    if tokens and re.fullmatch(r"[0-9A-Fa-f]{8}",tokens[0]):
        tokens.pop(0)
    modes=r"[d]" if directory else r"[-0]"
    mode_ok=not tokens or (len(tokens)==1 and re.fullmatch(modes+r"[rwxstST-]{9}",tokens[0]))
    return (fields.get("Alternate Stream","-")=="-" and fields.get("Encrypted","-")=="-" and
            not any(fields.get(k,"") for k in LINK_FIELDS) and "L" not in attrs and
            mode_ok)


def archive_inputs(raw):
    rows=listing_rows(raw,include_folders=True)
    need(0<len(rows)<=12000,"scope")
    anchors=[parts[:-2] for lower,parts,_,_ in rows
             if len(parts)>=3 and lower[-3:]==("cuphead_data","managed","assembly-csharp.dll")]
    need(len(anchors)==1 and anchors[0][-1]=="Cuphead_Data" and accepted_path(anchors[0]),"scope")
    root=anchors[0]
    key=tuple(x.casefold() for x in root)
    parents=set()
    chosen={}
    for lower,parts,selector,fields in rows:
        attrs=fields.get("Attributes","").partition(" ")[0]
        folder=fields.get("Folder")=="+" or "D" in attrs
        parent_row=(len(lower)<=len(key) and lower==key[:len(lower)]) or lower==key+("managed",)
        if parent_row:
            expected=root[:len(lower)] if len(lower)<=len(root) else root+("Managed",)
            need(folder and parts==expected and lower not in parents and regular_fields(fields,directory=True),"scope")
            parents.add(lower)
            continue
        if lower[:len(key)]!=key or not selected_file(parts[len(root):]):
            continue
        sub=parts[len(root):]
        folded=tuple(x.casefold() for x in sub)
        n=fields.get("Size","")
        need(not folder and parts[:len(root)]==root and accepted_path(parts) and regular_fields(fields) and
             folded not in chosen and re.fullmatch(r"[0-9]{1,10}",n) and 0<int(n)<=(2<<30),"scope")
        chosen[folded]=(parts,selector,int(n))
    needed={tuple(x.casefold() for x in p):p for p in REQUIRED}
    need(needed.keys()<=chosen.keys() and all(chosen[k][0][len(root):]==p for k,p in needed.items()) and
         sum(row[2] for row in chosen.values())<=(10<<30),"scope")
    return root,tuple(chosen.values())


def stage(archive, destination, seven="7z"):
    phase="response_not_archive"
    try:
        with archive.open("rb") as stream:
            prefix=stream.read(8)
        need(any(prefix.startswith(s) for s in SIGS),phase)
        phase="destination"
        need(not destination.exists() and not destination.is_symlink(),phase)
        with tempfile.TemporaryDirectory(prefix=".opening-",dir=destination.parent) as tmp:
            work=Path(tmp)
            phase="list"
            raw=subprocess.run([seven,"l","-slt","-sccUTF-8","--",str(archive)],check=True,
                capture_output=True,encoding="utf-8",timeout=90).stdout
            phase="scope"
            root,rows=archive_inputs(raw)
            selectors=work/"selected.txt"
            selectors.write_text("".join(row[1]+"\n" for row in rows),encoding="ascii")
            spool=work/"input"
            spool.mkdir()
            phase="extract"
            subprocess.run([seven,"x","-spd","-scsUTF-8","-y",f"-o{spool}",f"-i@{selectors}","--",str(archive)],
                check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=600)
            phase="verify"
            actual=set()
            dirs={spool.joinpath(*p[:i]) for p,_,_ in rows for i in range(1,len(p))}
            for item in spool.rglob("*"):
                if item in dirs:
                    need(local_regular(item,stat.S_ISDIR),phase)
                else:
                    need(local_regular(item,stat.S_ISREG),phase)
                    actual.add(item)
            sizes={spool.joinpath(*parts):size for parts,_,size in rows}
            need(actual==sizes.keys() and all(p.stat().st_size==n for p,n in sizes.items()),phase)
            published=work/"install"
            published.mkdir()
            spool.joinpath(*root).rename(published/"Cuphead_Data")
            need(not destination.exists() and not destination.is_symlink(),"destination")
            published.rename(destination)
    except (StageError,OSError,UnicodeError,subprocess.SubprocessError):
        raise StageError(phase) from None


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("destination",type=Path)
    args=parser.parse_args()
    try:
        stage(args.archive,args.destination)
    except StageError as e:
        reason=str(e) if str(e) in PHASES else "verify"
        print(f"Original opening input: phase={reason}; data_staged=false.")
        return 1
    print("Original opening input: data_staged=true; player_extracted=false.")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
