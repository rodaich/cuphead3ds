"""Join private pre-Awake list observations to independently verified authored rows.

Parsing does not prove that a player, assembly or callback was authentic. The
isolated Windows runner must attest those separately before production use.
"""
from dataclasses import dataclass
import re


class BootNoiseObservationError(ValueError):
    pass


def _need(ok,label):
    if not ok:
        raise BootNoiseObservationError(label)


@dataclass(frozen=True)
class ListObservation:
    path: tuple
    identity: int
    backing_identity: int
    size: int
    capacity: int
    version_bits: int
    shared_empty: bool


def read_preawake_storage(data,authored):
    """Validate structure/order, retaining capacity, version and alias identities.

    No source pointer admission, Unity GetComponent binding, or list allocation.
    """
    _need(type(data) is bytes and 0<len(data)<=256*1024,"boot_audio_observation_bad_size")
    try:
        entries=iter(data.decode("ascii").splitlines())
    except UnicodeDecodeError:
        raise BootNoiseObservationError("boot_audio_observation_bad_encoding") from None
    lists,backings,empty,nodes,results={},{},{},set(),[]

    def row(tag):
        parts=next(entries,"").split(" ")
        _need(parts[0]==tag,"boot_audio_observation_bad_row")
        _need(len(parts)<=2052 and all(re.fullmatch(r"-?(?:0|[1-9][0-9]{0,9})",word) for word in parts[1:]),
              "boot_audio_observation_bad_word")
        values=tuple(map(int,parts[1:]))
        _need(all(-(1<<31)<=v<(1<<31) for v in values),"boot_audio_observation_bad_word")
        return values

    def checked_node(number):
        # Serialized inline objects in this boot slice are occurrences, not
        # CLR identity pointers. Refuse to silently split a live alias.
        _need(number==len(nodes) and number<256,"boot_audio_observation_inline_alias")
        nodes.add(number)

    def sequence(path,rows,kind):
        got=row("L")
        if rows is None:
            _need(got==(-1,),"boot_audio_observation_null_mismatch")
            return
        _need(len(got)==6 and type(rows) is list,"boot_audio_observation_null_mismatch")
        ident,storage,size,capacity,version,shared=got
        _need(ident==len(lists) and ident<256 and 0<=storage<256 and
              len(rows)==size and 0<=size<=64 and size<=capacity<=256 and
              shared in (0,1) and (not shared or capacity==0),
              "boot_audio_observation_bad_list")
        lists[ident]=path
        if shared:
            _need(empty.setdefault(kind,storage)==storage,"boot_audio_observation_backing_alias")
        if storage in backings:
            _need(shared and backings[storage]==(kind,1),
                  "boot_audio_observation_backing_alias")
        else:
            _need(storage==len(backings),"boot_audio_observation_bad_backing")
            backings[storage]=(kind,shared)
        results.append(ListObservation(path,ident,storage,size,capacity,version&0xffffffff,bool(shared)))
        for i,want in enumerate(rows):
            if kind=="source":
                fields=row("S")
                _need(len(fields)==2 and fields[1]==want["noLoop"],"boot_audio_observation_source_mismatch")
                checked_node(fields[0])
            else:
                fields=row("G")
                key=want["key"].encode("utf-16-le","strict")
                units=tuple(key[k]|key[k+1]<<8 for k in range(0,len(key),2))
                _need(len(fields)>=3 and fields[1]==want["trigger"] and fields[2]==len(units) and
                      fields[3:]==units,"boot_audio_observation_group_mismatch")
                checked_node(fields[0])
                sequence((*path,i,"sources"),want["sources"],"source")

    header=row("cuphead-boot-audio-preawake-v1")
    _need(header==tuple(authored[k] for k in ("channel","autoplayBGM","autoplayBGMPlaylist")),
          "boot_audio_observation_manager_mismatch")
    for k in ("bgmSources","bgmAlternates","sounds","bgmPlaylist"):
        sequence((k,),authored[k],"source" if k in ("bgmSources","bgmAlternates") else "group")
    _need(row("end")==() and next(entries,None) is None,"boot_audio_observation_trailing")
    return tuple(results)


def bind_selected_audio(data,leaf):
    """Join every candidate on a unique authored scalar/clip-null signature.

    The engine result ordinal is never interpreted as a source slot. Valid
    only with independently verified original episode, managed hash, engine
    hash and hierarchy provenance; no production provider is installed here.
    """
    _need(type(data) is bytes and len(data)<=4096,"boot_audio_selection_bad_size")
    try:
        lines=data.decode("ascii").splitlines()
    except UnicodeDecodeError:
        raise BootNoiseObservationError("boot_audio_selection_bad_encoding") from None
    _need(len(lines)>=4 and lines[-1]=="end","boot_audio_selection_bad_rows")
    first=lines[0].split(" ")
    _need(len(first)==3 and first[0]=="cuphead-noise-selection-v2" and
          all(re.fullmatch(r"[0-9]{1,2}",a) for a in first[1:]),"boot_audio_selection_bad_header")
    selected,count=map(int,first[1:])
    _need(2<=count<=16 and 0<=selected<count and len(lines)==count+2,"boot_audio_selection_bad_rows")
    published={}
    kinds=leaf["kinds"][0]
    root_slots={i for i,kind in enumerate(kinds) if kind=="AudioSource"}
    for audio in leaf["audio"]:
        slot=audio["slot"]
        if slot not in root_slots:
            continue
        flags,priority,_,volume,pitch,_,minimum,maximum,_=audio["scalars"]
        clip=audio["links"]["clip"]["status"]
        _need(clip in ("authored_null","resolved_source_only"),"boot_audio_selection_clip_unverified")
        key=tuple((flags>>i)&1 for i in range(4))+(priority,volume,pitch,minimum,maximum,int(clip!="authored_null"))
        _need(key not in published,"boot_audio_selection_authored_collision")
        published[key]=slot
    _need(len(published)==len(root_slots)==count,"boot_audio_selection_scope_unverified")
    assigned=[]
    for line in lines[1:-1]:
        fields=line.split(" ")
        _need(len(fields)==11 and fields[0]=="A" and all(
              re.fullmatch(r"-?(?:0|[1-9][0-9]{0,9})",a) for a in fields[1:]),"boot_audio_selection_bad_rows")
        values=tuple(map(int,fields[1:]))
        _need(all(-(1<<31)<=n<1<<31 for n in values),"boot_audio_selection_bad_word")
        key=tuple(n&0xffffffff for n in values)
        _need(key in published,"boot_audio_selection_unmatched_candidate")
        assigned.append(published.pop(key))
    return assigned[selected]


def main():
    import argparse
    import json
    from pathlib import Path
    from .cuphead_startup_prefab_source import plan

    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("prepare","verify"))
    p.add_argument("root",type=Path)
    args=p.parse_args()
    root=args.root
    try:
        source=root/"authored.private.json"
        if args.mode=="prepare":
            authored=plan(root/"player")
            _need(authored["noise_structure_status"]=="captured" and
                  authored["noise_prefab"]["manager_authored"],"boot_audio_unjoined_source")
            with source.open("x",encoding="utf-8") as out:
                receipt={"source_sha":authored["original_assembly_sha256"],
                         "noise":authored["noise_prefab"]}
                json.dump(receipt,out,separators=(",",":"))
            print("Original boot audio scope: authored source prepared")
            return 0
        receipt=root/"receipts"
        evidence=dict(line.split("=",1) for line in (receipt/"identity.private.txt").read_text("ascii").splitlines())
        authored=json.loads(source.read_text("utf-8"))
        _need(evidence["prepatch_managed_sha256"].lower()==authored["source_sha"] and
              re.fullmatch(r"[0-9A-F]{64}",evidence["loaded_engine_sha256"]),
              "boot_audio_unverified_identity")
        noise=authored["noise"]
        state=read_preawake_storage((receipt/"manager.private.txt").read_bytes(),noise["manager_authored"])
        slot=bind_selected_audio((receipt/"selection.private.txt").read_bytes(),noise["leaf"])
        # Retain only in this disposable job, never attach or echo.
        with (receipt/"source-join.private.json").open("x",encoding="utf-8") as out:
            json.dump({"scope_matches":True,"slot":slot,"lists":[vars(row) for row in state]},out)
        print("Original boot audio scope: list_rows_joined=true selection_joined=true native_execution=false")
        return 0
    except (BootNoiseObservationError, KeyError, OSError, ValueError, TypeError):
        print(f"Original boot audio scope: phase={args.mode}_unverified native_execution=false")
        return 1
    except Exception:
        print(f"Original boot audio scope: phase={args.mode}_unavailable native_execution=false")
        return 1


if __name__=="__main__":
    raise SystemExit(main())
