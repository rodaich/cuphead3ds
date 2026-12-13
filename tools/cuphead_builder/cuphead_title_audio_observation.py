"""Classify private Windows startup title-resource observations, without exposing identities."""
from argparse import ArgumentParser
from pathlib import Path
import re
import stat

LABELS=("clr_null","unity_null","title_audio_component","game_object","other_component","other_object")
SITES=("enter","branch","load","clone","cast")
S32=(1<<31)-1


class Refused(ValueError):
    pass


def _receipt(directory,path):
    file=directory/f"title-{path}.private.txt"
    if any(file.with_name(file.name+suffix).exists() for suffix in (".refused",".duplicate")):
        raise Refused("capture_refused")
    if not file.exists():
        return None
    meta=file.stat(follow_symlinks=False)
    if (not stat.S_ISREG(meta.st_mode) or meta.st_size>160 or
            getattr(meta,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise Refused("receipt_shape")
    try:
        text=file.read_bytes().decode("ascii").replace("\r\n","\n")
    except (UnicodeError,OSError):
        raise Refused("receipt_shape") from None
    if "\r" in text or not text.endswith("\nend\n") or text.count("\n")!=2:
        raise Refused("receipt_shape")
    return text.splitlines()[0]


def _object(line):
    if line is None:
        return None
    m=re.fullmatch(r"cuphead-title-object-v1 ([0-5]) (-?\d{1,10}) (-?\d{1,10}) (-1|0|1)",line)
    if m is None:
        raise Refused("object_shape")
    kind,id_,owner,active=map(int,m.groups())
    if not all(-S32-1<=n<=S32 for n in (id_,owner)):
        raise Refused("object_shape")
    if kind<2:
        ok=id_==owner==0 and active<0
    elif kind in (2,3,4):
        ok=bool(id_ and owner) and active>=0 and ((id_==owner)==(kind==3))
    else:
        ok=bool(id_) and not owner and active<0
    if not ok:
        raise Refused("object_shape")
    return kind,id_,owner,active


def observe(directory):
    records={site:_receipt(Path(directory),site) for site in SITES}
    entered=records["enter"]
    branch=records["branch"]
    if not entered:
        if any(records.values()):
            raise Refused("stage_order")
        return "start_not_reached"
    if entered!="cuphead-title-enter-v1":
        raise Refused("entry_shape")
    if branch not in (None,"cuphead-title-branch-v1 0","cuphead-title-branch-v1 1"):
        raise Refused("branch_shape")
    loaded,cloned,cast=(_object(records[k]) for k in ("load","clone","cast"))
    if branch is None or branch.endswith(" 0"):
        if any((loaded,cloned,cast)):
            raise Refused("stage_order")
        return "before_resource_choice" if branch is None else "used_existing_singleton"
    if (cloned and not loaded) or (cast and not cloned):
        raise Refused("stage_order")
    if cast and (cast!=(0,0,0,-1) and (cast[0]!=2 or cast!=cloned) or cloned[0]==2 and cast[0]!=2):
        raise Refused("cast_identity")
    if loaded and cloned and loaded[0] in (2,3,4,5) and cloned[0] in (2,3,4,5):
        if loaded[1]==cloned[1] or (loaded[2] and loaded[2]==cloned[2]):
            raise Refused("clone_identity")
    return " | ".join(f"{k}={LABELS[v[0]] if v else 'not_reached'}"
                         for k,v in zip(("load","clone","cast"),(loaded,cloned,cast)))


def handoff(directory):
    """Classify only explicit original managed observation points, not rendered frames."""
    directory=Path(directory)
    boot,request,awake,start=(_receipt(directory,site)
                              for site in ("boot-start","request","awake","enter"))
    if (boot not in (None,"cuphead-title-boot-start-v1") or
            request not in (None,"cuphead-title-request-v1 0","cuphead-title-request-v1 1") or
            awake not in (None,"cuphead-title-awake-v1") or
            start not in (None,"cuphead-title-enter-v1")):
        raise Refused("handoff_shape")
    if start and not awake or awake and request!="cuphead-title-request-v1 1" or request and not boot:
        raise Refused("handoff_scope")
    if start:
        return "title_start_entered"
    if awake:
        return "title_awake_entered"
    if request:
        return "title_request_returned_operation" if request.endswith(" 1") else "title_request_returned_null"
    return "before_title_request" if boot else "boot_start_not_reached"


MILESTONES=("fonts-returned","bundles-pending","bundles-not-pending","atlas-ready","atlas-pending",
            "music-ready","music-pending","textures-ready","textures-pending","before-init","init-returned",
            "dlc-refresh-returned","dlc-persistent-returned","online-assigned","online-owner",
            "online-component","online-parent","online-steam-ready","online-steam-not-ready",
            "online-stats-accepted","online-stats-refused","steam-constructed","steam-awake-entered","steam-enable-entered",
            "steam-packsize-match","steam-packsize-mismatch","steam-dllcheck-match","steam-dllcheck-mismatch","steam-restart-requested",
            "steam-restart-not-requested","steam-restart-quit","steam-error-quit",
            "steam-init-true","steam-init-false")


def startup_progress(directory):
    """Only fixed, complete empty markers; pending/ready may both be observed."""
    directory=Path(directory)
    observed=[]
    for stage in MILESTONES:
        file=directory/f"startup-{stage}.private.mark"
        try:
            meta=file.stat(follow_symlinks=False)
        except FileNotFoundError:
            continue
        if (not stat.S_ISREG(meta.st_mode) or meta.st_size!=0 or
                getattr(meta,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise Refused("progress_shape")
        observed.append(stage)
    found=set(observed)
    # These original guards short-circuit in this order. Do not require a
    # pending marker on a frame that already satisfied a guard.
    for stage,required in (
        ("atlas-ready",("bundles-not-pending",)),("atlas-pending",("bundles-not-pending",)),
        ("music-ready",("atlas-ready",)),("music-pending",("atlas-ready",)),
        ("textures-ready",("music-ready",)),("textures-pending",("music-ready",)),
        ("before-init",("fonts-returned","textures-ready")),("init-returned",("before-init",)),
        ("dlc-refresh-returned",("init-returned",)),("dlc-persistent-returned",("dlc-refresh-returned",)),
    ):
        if stage in found and not set(required)<=found:
            raise Refused("progress_scope")
    return ",".join(observed) or "no_milestone"



INIT_SITES=("entered","resource-load-returned","instantiate-returned","rewired-activated",
            "event-system-activated","control-mapper-activated","player-awake-returned",
            "online-init-returned","platform-init-returned","player-init-returned")


def init_progress(directory,light):
    directory=Path(directory)
    kind="light" if light else "full"
    observed=[]
    for index,site in enumerate(INIT_SITES):
        file=directory/f"startup-{kind}-init-{index}.private.mark"
        try:
            meta=file.stat(follow_symlinks=False)
        except FileNotFoundError:
            continue
        if (not stat.S_ISREG(meta.st_mode) or meta.st_size!=0 or
                getattr(meta,"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise Refused("init_shape")
        observed.append(site)
    if observed and observed[0]!="entered":
        raise Refused("init_scope")
    return ",".join(observed) or "not_entered"


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    args=p.parse_args()
    try:
        stage=handoff(args.directory)
    except (Refused,OSError) as exc:
        stage="phase="+(str(exc) if isinstance(exc,Refused) else "receipt_unavailable")
    print("Original Windows startup handoff: "+stage+"; azahar=false")
    try:
        progress=startup_progress(args.directory)
    except (Refused,OSError) as exc:
        progress="phase="+(str(exc) if isinstance(exc,Refused) else "receipt_unavailable")
    print("Original Windows startup progress: "+progress+"; azahar=false")
    for light in (False,True):
        try:
            init=init_progress(args.directory,light)
        except (Refused,OSError) as exc:
            init="phase="+(str(exc) if isinstance(exc,Refused) else "receipt_unavailable")
        print("Original Windows startup "+("light" if light else "full")+" init: "+init+"; azahar=false")
    try:
        print("Original Windows title audio: "+observe(args.directory)+"; azahar=false")
    except (Refused,OSError) as exc:
        # Reasons above are fixed strings; never forward filesystem errors.
        reason=str(exc) if isinstance(exc,Refused) else "receipt_unavailable"
        print("Original Windows title audio: phase="+reason+"; azahar=false")
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
