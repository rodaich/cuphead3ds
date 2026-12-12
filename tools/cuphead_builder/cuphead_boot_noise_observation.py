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
