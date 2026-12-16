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


def read_preawake_storage(data,authored,*,require_state=False):
    """Validate structure/order, retaining capacity, version and alias identities.

    No source pointer admission, Unity GetComponent binding, or list allocation.
    """
    _need(type(data) is bytes and 0<len(data)<=256*1024,"boot_audio_observation_bad_size")
    try:
        entries=iter(data.decode("ascii").splitlines())
    except UnicodeDecodeError:
        raise BootNoiseObservationError("boot_audio_observation_bad_encoding") from None
    lists,backings,empty,nodes,results={},{},{},set(),[]
    key_next=0

    def row(tag):
        parts=next(entries,"").split(" ")
        _need(parts[0]==tag,"boot_audio_observation_bad_row")
        _need(len(parts)<=2058 and all(re.fullmatch(r"-?(?:0|[1-9][0-9]{0,9})",word) for word in parts[1:]),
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
        nonlocal key_next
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
                _need(len(fields)==(5 if extended else 2) and fields[1]==want["noLoop"],
                      "boot_audio_observation_source_mismatch")
                if require_state:
                    _need((fields[2]&0xffffffff,*fields[3:])==
                          tuple(want.get(k,0) for k in ("originalVolume","wasJustPlayed","isFadedOut")),
                          "boot_audio_observation_source_state_mismatch")
                checked_node(fields[0])
            else:
                fields=row("G")
                key=want["key"].encode("utf-16-le","strict")
                units=tuple(key[k]|key[k+1]<<8 for k in range(0,len(key),2))
                _need(len(fields)==3+len(units)+(6 if extended else 0) and
                      fields[1]==want["trigger"] and fields[2]==len(units) and fields[3:3+len(units)]==units,
                      "boot_audio_observation_group_mismatch")
                if require_state:
                    playing,active,faded,volume,emission,key_identity=fields[-6:]
                    _need((playing,active,faded,volume&0xffffffff,emission)==
                          (*[want.get(k,0) for k in ("isPlaying","activatedManually","isFadedOut","volume")],
                           int(want.get("emission_slot") is not None)),
                          "boot_audio_observation_group_state_mismatch")
                    # Non-null transport is not identity proof; require its own
                    # exact source-to-live route before full native admission.
                    _need(emission==0,"boot_audio_observation_emission_unbound")
                    _need(key_identity==key_next,"boot_audio_observation_key_alias")
                    key_next+=1
                checked_node(fields[0])
                sequence((*path,i,"sources"),want["sources"],"source")

    version=data.split(b" ",1)[0]
    _need(version in (b"cuphead-boot-audio-preawake-v1",b"cuphead-boot-audio-preawake-v2"),
          "boot_audio_observation_bad_row")
    extended=version.endswith(b"-v2")
    _need(not require_state or extended,"boot_audio_observation_state_not_observed")
    header=row(version.decode("ascii"))
    _need(header==tuple(authored[k] for k in ("channel","autoplayBGM","autoplayBGMPlaylist")),
          "boot_audio_observation_manager_mismatch")
    for k in ("bgmSources","bgmAlternates","sounds","bgmPlaylist"):
        sequence((k,),authored[k],"source" if k in ("bgmSources","bgmAlternates") else "group")
    _need(row("end")==() and next(entries,None) is None,"boot_audio_observation_trailing")
    return tuple(results)


def bind_source_roles(data,authored,root_slots,all_slots,candidate_ids,qualified=None,source_profile=None):
    """Map private live identities by independently authored Source.audio edges."""
    _need(type(data) is bytes and 0<len(data)<=256*1024,"boot_audio_roles_bad_record")
    entries=iter(data.decode("ascii").splitlines())
    header=next(entries,"")
    _need(header in (("cuphead-noise-source-roles-v2","cuphead-noise-source-roles-v3") if
                     qualified is not None else ("cuphead-noise-source-roles-v1",)),
          "boot_audio_roles_bad_record")
    has_deferred=header=="cuphead-noise-source-roles-v3"
    slot_to_id={}
    id_to_slot={}

    def words(kind,row=None):
        row=next(entries,"").split(" ") if row is None else row
        _need(len(row)<=2051 and row[0]==kind and
              all(re.fullmatch(r"-?(?:0|[1-9][0-9]{0,9})",v) for v in row[1:]),
              "boot_audio_roles_bad_record")
        values=tuple(map(int,row[1:]))
        _need(all(-(1<<31)<=v<1<<31 for v in values),"boot_audio_roles_bad_record")
        return values

    def path(words,expected):
        _need(bool(words) and 0<=words[0]<=15 and len(words)==1+words[0] and
              words[1:]==expected,"boot_audio_roles_wrong_owner")

    if qualified is not None:
        manager_path,signatures=qualified
        path(words("M"),manager_path)

    def vector(source_rows):
        _need(source_rows is None or type(source_rows) is list,"boot_audio_roles_bad_graph")
        rows=source_rows if source_rows is not None else ()
        _need(len(rows)<=64 and words("V")== (len(rows),),"boot_audio_roles_bad_graph")
        for row in rows:
            # Storage state (null list versus an empty list) is a separate proof.
            fields=next(entries,"").split(" ")
            slot=row["audio_slot"]
            named=qualified is not None and slot is not None
            link=words("S",fields[:-2] if named else fields)
            _need(len(link)>=2 and link[1]==row["noLoop"] and (named or len(link)==2),
                  "boot_audio_roles_bad_graph")
            if named:
                owner_route,names=signatures[slot]
                route=link[2:-1] if has_deferred else link[2:]
                path(route,owner_route)
                _need(tuple(fields[-2:])==names and
                      sum(w==(owner_route,names) for w in signatures.values())==1,
                      "boot_audio_roles_wrong_asset")
                if has_deferred:
                    count=link[-1]
                    _need(0<=count<=48,"boot_audio_roles_wrong_deferred_count")
                    if source_profile is not None:
                        pair=(count,int(names[0]!="N"))
                        _need(source_profile.setdefault(slot,pair)==pair,"boot_audio_roles_wrong_deferred_count")
            actual,slot=link[0],row["audio_slot"]
            if slot is None:
                _need(actual==0,"boot_audio_roles_wrong_reference")
                continue
            _need(type(slot) is int and slot in all_slots and actual!=0 and
                  (qualified is not None or (slot in root_slots)==(actual in candidate_ids)),
                  "boot_audio_roles_wrong_reference")
            _need(slot_to_id.setdefault(slot,actual)==actual and id_to_slot.setdefault(actual,slot)==slot,
                  "boot_audio_roles_wrong_reference")

    def groups(group_rows):
        _need(group_rows is None or type(group_rows) is list,"boot_audio_roles_bad_graph")
        rows=group_rows if group_rows is not None else ()
        _need(len(rows)<=64 and words("G")== (len(rows),),"boot_audio_roles_bad_graph")
        for row in rows:
            key=row["key"].encode("utf-16-le","strict")
            units=tuple(int.from_bytes(key[i:i+2],"little") for i in range(0,len(key),2))
            _need(words("K")== (row["trigger"],len(units),*units),"boot_audio_roles_bad_graph")
            vector(row["sources"])

    vector(authored["bgmSources"])
    vector(authored["bgmAlternates"])
    groups(authored["sounds"])
    groups(authored["bgmPlaylist"])
    _need(next(entries,"")=="end" and next(entries,None) is None,"boot_audio_roles_bad_record")
    return {actual:slot for actual,slot in id_to_slot.items() if slot in root_slots}


def _authored_asset_name(link):
    key,name,status=link["identity"],link.get("name"),link["status"]
    if status=="explicit_null" and key is None:
        return "N"
    _need(status in ("resolved_local","resolved_external") and key is not None and type(name) is str,
          "boot_audio_selection_asset_name_unverified")
    units=name.encode("utf-16-be",errors="surrogatepass")
    _need(len(units)<=512,"boot_audio_selection_asset_name_unverified")
    return "U"+units.hex()



def qualified_role_signatures(noise):
    """Combine the authenticated serialized child routes and exact asset names."""
    leaf=noise["leaf"]
    spatial=leaf["spatial"]
    _need(1<=len(spatial)==len(leaf["kinds"])<=16,"boot_audio_roles_bad_graph")
    routes=[]
    child_count={}
    manager=None
    audio_owners={}
    slot=0
    for i,(owner,kinds) in enumerate(zip(spatial,leaf["kinds"])):
        parent=owner["parent"]
        _need(parent is None if i==0 else type(parent) is int and 0<=parent<i,
              "boot_audio_roles_bad_graph")
        if parent is None:
            route=()
        else:
            count=child_count.get(parent,0)
            route=(*routes[parent],count)
            child_count[parent]=count+1
        routes.append(route)
        for kind in kinds:
            if kind=="AudioManagerComponent":
                _need(manager is None and slot==leaf["manager"]["slot"],"boot_audio_roles_bad_graph")
                manager=route
            if kind=="AudioSource":
                audio_owners[slot]=route
            slot+=1
    signatures={}
    for row in noise["audio_assets"]:
        k=row["slot"]
        _need(k in audio_owners and k not in signatures,"boot_audio_roles_bad_graph")
        signatures[k]=(audio_owners[k],tuple(_authored_asset_name(row[t]) for t in ("clip","mixer")))
    _need(manager is not None and set(signatures)==set(audio_owners),"boot_audio_roles_bad_graph")
    return manager,signatures


def verify_qualified_roles(data,noise):
    expected=qualified_role_signatures(noise)
    # This proves roles only; selection remains a separate original observation.
    roots={i for i,k in enumerate(noise["leaf"]["kinds"][0]) if k=="AudioSource"}
    profile={}
    bind_source_roles(data,noise["manager_authored"],roots,set(expected[1]),(),qualified=expected,
                      source_profile=profile)
    return profile

def bind_selected_audio(data,leaf,roles=None,authored=None,assets=()):
    """Require a unique complete match, never infer an authored slot from order.

    Use exact scoped asset names only as part of a unique complete bijection.
    If signatures still collide, require original same-process reference witnesses.
    Private instance IDs are not native identities.
    """
    _need(type(data) is bytes and len(data)<=65536,"boot_audio_selection_bad_size")
    try:
        lines=data.decode("ascii").splitlines()
    except UnicodeDecodeError:
        raise BootNoiseObservationError("boot_audio_selection_bad_encoding") from None
    _need(len(lines)>=4 and lines[-1]=="end","boot_audio_selection_bad_rows")
    first=lines[0].split(" ")
    versions=("cuphead-noise-selection-v2","cuphead-noise-selection-v3",
              "cuphead-noise-selection-v4","cuphead-noise-selection-v5")
    _need(len(first)==3 and first[0] in versions and
          all(re.fullmatch(r"[0-9]{1,2}",a) for a in first[1:]),"boot_audio_selection_bad_header")
    complete_scalars=first[0]!=versions[0]
    has_ids=first[0] in versions[2:]
    has_names=first[0]==versions[3]
    selected,count=map(int,first[1:])
    _need(2<=count<=16 and 0<=selected<count and len(lines)==count+2,"boot_audio_selection_bad_rows")
    published={}
    kinds=leaf["kinds"][0]
    root_slots={i for i,kind in enumerate(kinds) if kind=="AudioSource"}
    root_assets={}
    if has_names:
        for row in assets:
            if row["slot"] in root_slots:
                _need(row["slot"] not in root_assets,"boot_audio_selection_asset_name_unverified")
                root_assets[row["slot"]]=tuple(_authored_asset_name(row[k]) for k in ("clip","mixer"))
        _need(set(root_assets)==root_slots,"boot_audio_selection_asset_name_unverified")
    for audio in leaf["audio"]:
        slot=audio["slot"]
        if slot not in root_slots:
            continue
        flags,priority,_,volume,pitch,_,minimum,maximum,_=audio["scalars"]
        clip=audio["links"]["clip"]["status"]
        _need(clip in ("authored_null","resolved_source_only"),"boot_audio_selection_clip_unverified")
        if complete_scalars:
            mixer=audio["links"]["mixer"]["status"]
            _need(mixer in ("authored_null","resolved_source_only"),"boot_audio_selection_mixer_unverified")
            key=tuple(audio["scalars"])+(int(clip!="authored_null"),int(mixer!="authored_null"))
        else:
            key=tuple((flags>>i)&1 for i in range(4))+(priority,volume,pitch,minimum,maximum,int(clip!="authored_null"))
        _need(slot not in published,"boot_audio_selection_scope_unverified")
        names=root_assets.get(slot,())
        if has_names:
            _need(tuple(int(n!="N") for n in names)==key[-2:],
                  "boot_audio_selection_asset_name_unverified")
        published[slot]=key+names
    _need(set(published)==root_slots and len(root_slots)==count,"boot_audio_selection_scope_unverified")
    observed={}
    for ordinal,line in enumerate(lines[1:-1]):
        fields=line.split(" ")
        names=tuple(fields[-2:]) if has_names else ()
        words=fields[1:-2] if has_names else fields[1:]
        _need(len(words)==(12 if has_ids else 11 if complete_scalars else 10) and fields[0]=="A" and all(
              re.fullmatch(r"-?(?:0|[1-9][0-9]{0,9})",a) for a in words),"boot_audio_selection_bad_rows")
        _need(all(re.fullmatch(r"N|U(?:[a-f0-9]{4}){0,256}",n) for n in names),
              "boot_audio_selection_asset_name_unverified")
        values=tuple(map(int,words))
        _need(all(-(1<<31)<=n<1<<31 for n in values),"boot_audio_selection_bad_word")
        ident,raw=(values[-1],values[:-1]) if has_ids else (ordinal+1,values)
        _need(ident!=0 and ident not in observed,"boot_audio_selection_bad_identity")
        if has_names:
            _need(tuple(int(n!="N") for n in names)==raw[-2:],
                  "boot_audio_selection_asset_name_unverified")
        observed[ident]=tuple(n&0xffffffff for n in raw)+names
    chosen=tuple(observed)[selected]
    fixed={}
    if len(set(published.values()))!=count:
        _need(has_ids,"boot_audio_selection_authored_collision")
        _need(roles is not None and authored is not None,"boot_audio_roles_not_observed")
        all_slots={row["slot"] for row in leaf["audio"]}
        fixed=bind_source_roles(roles,authored,root_slots,all_slots,set(observed))
        _need(bool(fixed),"boot_audio_roles_no_root_witness")
    assigned={}
    for ident,slot in fixed.items():
        _need(observed.pop(ident)==published.pop(slot),"boot_audio_selection_unmatched_candidate")
        assigned[ident]=slot
    for ident,key in observed.items():
        matches=[slot for slot,source_key in published.items() if source_key==key]
        _need(bool(matches),"boot_audio_selection_unmatched_candidate")
        _need(len(matches)==1,"boot_audio_selection_authored_collision")
        assigned[ident]=matches[0]
        del published[matches[0]]
    return assigned[chosen]


def _read_bounded(path, limit):
    with path.open("rb") as file:
        content = file.read(limit + 1)
    _need(0 < len(content) <= limit, "boot_audio_observation_bad_size")
    return content


SAFE_REASONS=frozenset({
    "boot_audio_selection_clip_unverified","boot_audio_selection_authored_collision",
    "boot_audio_selection_scope_unverified","boot_audio_selection_unmatched_candidate",
    "boot_audio_selection_mixer_unverified","boot_audio_selection_asset_name_unverified","boot_audio_roles_bad_graph","boot_audio_roles_no_root_witness",
    "boot_audio_roles_wrong_reference","boot_audio_roles_bad_record","boot_audio_roles_not_observed",
    "boot_audio_roles_wrong_owner","boot_audio_roles_wrong_asset","boot_audio_roles_wrong_deferred_count",
    "boot_audio_observation_null_mismatch","boot_audio_observation_manager_mismatch",
    "boot_audio_observation_bad_list","boot_audio_observation_inline_alias","boot_audio_observation_backing_alias",
    "boot_audio_observation_bad_backing","boot_audio_observation_group_mismatch",
    "boot_audio_observation_source_mismatch","boot_audio_manager_refused",
    "boot_audio_observation_source_state_mismatch","boot_audio_observation_group_state_mismatch",
    "boot_audio_observation_emission_unbound","boot_audio_observation_key_alias",
    "boot_audio_observation_state_not_observed",
    "boot_audio_original_metadata_mismatch","boot_audio_original_slot_unverified",
})


def safe_reason(exc, fallback):
    label=str(exc) if isinstance(exc,BootNoiseObservationError) else ""
    return label if label in SAFE_REASONS else fallback


def root_identity_signals(noise):
    leaf=noise["leaf"]
    slots={i for i,kind in enumerate(leaf["kinds"][0]) if kind=="AudioSource"}
    curves=[a["curves"] for a in leaf["audio"] if a["slot"] in slots]
    assets=[a for a in noise.get("audio_assets",()) if a["slot"] in slots]
    out={"curve":list_status(curves,slots)}
    for kind in ("clip","mixer"):
        links=[a[kind] for a in assets]
        out[kind]=list_status([a["identity"] for a in links],slots) if all(
            a["status"] in ("explicit_null","resolved_local","resolved_external") for a in links) else "unknown"
    return out


def list_status(values,slots):
    if len(values)!=len(slots) or len(values)<2:
        return "unknown"
    return "same" if all(x==values[0] for x in values[1:]) else "distinct"


def verify_join(root, authored, *, partial=False):
    """Verify each complete scope without treating partial evidence as a port."""
    receipt=root/"receipts"
    pairs=[line.split("=",1) for line in _read_bounded(receipt/"identity.private.txt",512)
           .decode("ascii").splitlines()]
    _need(len(pairs)==3 and all(len(row)==2 for row in pairs),"boot_audio_unverified_identity")
    evidence=dict(pairs)
    _need(set(evidence)=={"prepatch_managed_sha256","loaded_engine_sha256","manager_complete"} and
          re.fullmatch(r"[0-9A-F]{64}",evidence["prepatch_managed_sha256"]) and
          evidence["prepatch_managed_sha256"].lower()==authored["source_sha"] and
          re.fullmatch(r"[0-9A-F]{64}",evidence["loaded_engine_sha256"]) and
          evidence["manager_complete"] in ("true","false"),"boot_audio_unverified_identity")
    _need(not any(p.name!="screen-fx.private.txt.duplicate" for p in receipt.glob("*.duplicate")) and not (receipt/"selection.private.txt.refused").exists(),
          "boot_audio_selection_ambiguous_observer")
    noise=authored["noise"]
    rows=None
    manager_phase="not_observed"
    if evidence["manager_complete"]=="true":
        try:
            _need(not (receipt/"manager.private.txt.refused").exists(),"boot_audio_manager_refused")
            state=read_preawake_storage(_read_bounded(receipt/"manager.private.txt",256*1024),noise["manager_authored"])
            rows=[vars(row) for row in state]
            manager_phase="joined"
        except (BootNoiseObservationError, KeyError, OSError, ValueError, TypeError) as exc:
            if not partial:
                raise
            manager_phase=safe_reason(exc,"manager_record_unverified")

    slot=None
    selection_phase="not_observed"
    try:
        role_file=receipt/"roles.private.txt"
        roles=_read_bounded(role_file,256*1024) if role_file.is_file() and not (receipt/"roles.private.txt.refused").exists() else None
        slot=bind_selected_audio(_read_bounded(receipt/"selection.private.txt",65536),noise["leaf"],
                                 roles,noise["manager_authored"],noise.get("audio_assets",()))
        selection_phase="joined"
    except (BootNoiseObservationError, KeyError, OSError, ValueError, TypeError) as exc:
        selection_phase=safe_reason(exc,"selection_record_unverified")
        if not partial:
            raise
    out={"scope_matches":rows is not None and slot is not None,"selection_matches":slot is not None,
         "slot":slot,"lists":rows}
    if partial:
        out.update(manager_phase=manager_phase,selection_phase=selection_phase)
    return out


def opening_blit_phase(raw):
    """Classify a bounded managed observation; never infer D3D pipeline state."""
    phase="opening_material_blit_unverified"
    _need(len(raw)<=512,phase)
    lines=raw.decode("ascii").splitlines()
    _need(3<=len(lines)<=4 and lines[-1]=="end",phase)
    header=lines[0].split(" ")
    _need(len(header)==5 and header[0]=="cuphead-opening-material-blit-v1" and
          all(re.fullmatch(r"-?[0-9]{1,4}",v) for v in header[1:]),phase)
    scene,d3d,shader_pass,dest=map(int,header[1:])
    _need(-1<=scene<1024 and d3d in (0,1) and shader_pass in range(3) and
          dest in (0,1,2) and len(lines)==(4 if dest==1 else 3),phase)
    for line in lines[1:-1]:
        row=line.split(" ")
        _need(len(row)==7 and row[0]=="R" and all(re.fullmatch(r"[0-9]{1,5}",v) for v in row[1:]),phase)
        w,h,fmt,aa,srgb,mips=map(int,row[1:])
        _need(0<w<=16384 and 0<h<=16384 and fmt<256 and aa in (1,2,4,8) and
              srgb in (0,1) and mips in (0,1),phase)
    return ("opening_scene0" if scene==0 else "title_scene1" if scene==1 else "other_scene",
            "d3d11" if d3d else "other_api",
            ("implicit","explicit","destroyed")[dest])


def opening_readback(records, blit):
    """Check one private Unity RGBA pair against the successful stock call."""
    from hashlib import sha256
    phase="opening_readback_unverified"
    _need(opening_blit_phase(blit)==("opening_scene0","d3d11","explicit"),phase)
    path=records/"opening-rgba.private.txt"
    _need(path.with_name(path.name+".entered").is_file() and
          not any(path.with_name(path.name+suffix).exists() for suffix in (".refused",".duplicate")),phase)
    lines=_read_bounded(path,384).decode("ascii").splitlines()
    _need(len(lines)==4 and lines[0]=="cuphead-opening-rgba-v1" and lines[3]=="end",phase)
    shapes=[tuple(map(int,row.split(" ")[1:3])) for row in blit.decode("ascii").splitlines()[1:3]]
    labels=[]
    for label,line,shape in zip(("source","destination"),lines[1:3],shapes):
        fields=line.split(" ")
        _need(len(fields)==4 and fields[0]==label and
              all(re.fullmatch(r"[1-9][0-9]{0,3}",v) for v in fields[1:3]) and
              re.fullmatch(r"[0-9a-f]{64}",fields[3]),phase)
        w,h=map(int,fields[1:3])
        pixels=w*h
        _need((w,h)==shape and 0<w<=4096 and 0<h<=4096 and pixels<=4194304,phase)
        data=_read_bounded(records/("opening-"+label+".private.rgba"),pixels*4)
        _need(len(data)==pixels*4 and sha256(data).hexdigest()==fields[3],phase)
        labels.append("varied" if any(data[i::4].count(data[i])!=pixels for i in range(4)) else "uniform")
    return tuple(labels)


def opening_material_values(raw, blit, order_count):
    """Join managed material values to the same completed call and texture bank."""
    import struct
    phase="opening_material_values_unverified"
    _need(opening_blit_phase(blit)==("opening_scene0","d3d11","explicit") and
          0<order_count<=4096 and len(raw)<=1024,phase)
    header,*rest=blit.decode("ascii").splitlines()
    width,height=map(int,rest[0].split(" ")[1:3])
    lines=raw.decode("ascii").splitlines()
    _need(len(lines)==9 and lines[0]=="cuphead-opening-material-values-v1 "+header.split(" ")[3]
          and lines[-1]=="end",phase)
    values=[]
    for line,tag,count in zip(lines[1:-1],("V","F","T","V","V","V","V"),(4,1,1,4,4,4,4)):
        fields=line.split(" ")
        _need(len(fields)==count+1 and fields[0]==tag and
              all(re.fullmatch(r"-?[0-9]{1,10}",x) for x in fields[1:]),phase)
        words=tuple(map(int,fields[1:]))
        _need(all(-(1<<31)<=w<(1<<31) for w in words),phase)
        values.append(words)
    def bits(x):
        return struct.unpack("<i",struct.pack("<f",x))[0]
    _need(values[3]==(bits(width),bits(height),0,0) and -1<=values[2][0]<order_count,phase)
    return values


def report_opening_material(records, order_count):
    data=records/"opening-material-values.private.txt"
    if not data.with_name(data.name+".entered").is_file():
        return
    blit=records/"opening-material-blit.private.txt"
    try:
        _need(not any(p.with_name(p.name+x).exists() for p in (data,blit)
                      for x in (".refused",".duplicate")),"opening_material_values_unverified")
        values=opening_material_values(_read_bounded(data,1024),_read_bounded(blit,512),order_count)
    except (OSError,ValueError):
        print("Original Windows opening material values: phase=unverified gpu_constants=false azahar=false")
    else:
        texture="ordered" if values[2][0]>=0 else "unresolved"
        print(f"Original Windows opening material values: phase=verified numeric_properties=6 "
              f"texture={texture} gpu_constants=false azahar=false")


def report_opening_blit(records):
    file=records/"opening-material-blit.private.txt"
    markers=[file.with_name(file.name+x) for x in (".entered",".refused",".duplicate")]
    try:
        _need(markers[0].is_file() and not any(p.exists() for p in markers[1:]),
              "opening_material_blit_unverified")
        raw=_read_bounded(file,512)
        scene,api,dst=opening_blit_phase(raw)
    except (OSError,ValueError):
        phase="unverified" if file.exists() or any(p.exists() for p in markers) else "not_reached"
        print(f"Original Windows opening material Blit: phase={phase} gpu_state=false azahar=false")
    else:
        print(f"Original Windows opening material Blit: phase={scene} api={api} "
              f"destination={dst} call_returned=true gpu_state=false azahar=false")
        if (records/"opening-rgba.private.txt.entered").is_file():
            try:
                source,destination=opening_readback(records,raw)
            except (OSError,ValueError):
                print("Original Windows opening readback: phase=unverified api=unity azahar=false")
            else:
                print(f"Original Windows opening readback: phase=verified api=unity source={source} "
                      f"destination={destination} azahar=false")


def event_receipt(raw,manager):
    """Ordered post-AddEvents witnesses. No delegate details leave the job."""
    label="boot_audio_events_observation_unverified"
    _need(type(raw) is str and len(raw)<=65536,label)
    lines=raw.splitlines()
    flags=tuple(manager[name] for name in ("autoplayBGM","autoplayBGMPlaylist"))
    _need(all(type(f) in (int,bool) and f in (0,1) for f in flags) and
          len(lines)==27+int(any(flags)),label)
    _need(lines[0]=="cuphead-boot-audio-add-events-v1 "+" ".join(str(int(f)) for f in flags)
          and lines[-1]=="end",label)
    result=[]
    for index,line in enumerate(lines[1:-1]):
        match=re.fullmatch(r"E (0|[1-9][0-9]?) (0|[1-9][0-9]{0,2}) ([12])",line)
        _need(match is not None,label)
        rid,pre,own=map(int,match.groups())
        _need(rid==index and own==(sum(flags) if index==25 else 1) and pre+own<=128,label)
        result.append((pre,own))
    return tuple(result)


def read_events(path,manager):
    _need(not path.with_name(path.name+".refused").exists() and
          not path.with_name(path.name+".duplicate").exists(),"boot_audio_events_observation_unverified")
    return event_receipt(_read_bounded(path,65536).decode("ascii"),manager)


def main():
    import argparse
    import json
    from pathlib import Path
    from .cuphead_startup_prefab_source import plan

    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("prepare","prepare-native","verify"))
    p.add_argument("root",type=Path)
    p.add_argument("--prove-native",action="store_true")
    p.add_argument("--crunch-decoder",type=Path)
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
        authored=json.loads(source.read_text("utf-8"))
        native=root/"startup-audio.private.c"
        manager_layout=root/"startup-audio-manager-layout.private.c"
        if args.mode=="prepare-native":
            from .cuphead_boot_noise_selection_native import prepare_native_code
            code=prepare_native_code(root/"player",authored,snapshot_out=manager_layout)
            with native.open("x",encoding="ascii") as out:
                out.write(code)
            print("Original boot audio native callback: raw_metadata_verified=true lifecycle=false")
            return 0
        joined=verify_join(root,authored,partial=True)
        records=root/"receipts"
        report_opening_blit(records)
        fx=records/"screen-fx.private.txt"
        from .cuphead_start_fx_order import emit_plan,join_order,parse_order,LIMIT as FX_LIMIT
        try:
            _need(not any(fx.with_name(fx.name+suffix).exists() for suffix in (".duplicate",".refused")),
                  "start_fx_order_unverified")
            obs=parse_order(_read_bounded(fx,FX_LIMIT))
            fx_source=json.loads(_read_bounded(root/"screen-fx-source.private.json",FX_LIMIT).decode("ascii"))
            _need(fx_source["source_sha"]==authored["source_sha"],"start_fx_order_unverified")
            order=join_order(fx_source["textures"],obs)
            fx_plan=emit_plan(fx_source,order)
        except (OSError,ValueError,KeyError,TypeError):
            state="not_observed" if not fx.exists() and not fx.with_name(fx.name+".entered").exists() else "unverified"
            print(f"Original first Start FX Windows: phase={state} order_verified=false execution_3ds=false")
        else:
            from .cuphead_levels_private_data import exclusive_write
            exclusive_write(root/"screen-fx-order.private.json",
                            json.dumps({"source_sha":authored["source_sha"],"bundle_sha":fx_source["bundle_sha"],
                                        "ordered_cab_path_ids":order},
                                       separators=(",",":")).encode("ascii"))
            exclusive_write(root/"screen-fx-plan.private.c",fx_plan.encode("ascii"))
            report_opening_material(records,len(order))
            print(f"Original first Start FX Windows: textures={len(order)} order_verified=true "
                  "ordered_texture_plan=true execution_3ds=false")
            from .cuphead_start_fx_payload import OpeningTextureFormat,emit_payload_catalog,prepare_payload
            archive=root/"screen-fx-mips.private.bin"
            try:
                catalog=prepare_payload(root/"player",fx_source,order,archive)
                exclusive_write(root/"screen-fx-mips.private.json",
                                json.dumps(catalog,separators=(",",":")).encode("ascii"))
                exclusive_write(root/"screen-fx-mips.private.c",emit_payload_catalog(catalog).encode("ascii"))
            except OpeningTextureFormat as exc:
                formats=",".join(str(f) for f in exc.formats)
                print(f"Original first Start FX payload: phase=unsupported_unity_texture_format "
                      f"formats={formats} payloads=false rendering=false")
            except (OSError,ValueError,KeyError,TypeError,IndexError,RuntimeError,EOFError) as exc:
                safe={"unsupported_atlas_source_dimensions","unsupported_unity_texture_format",
                      "unverified_mip_count","unverified_texture_byte_span","invalid_bc7_block_mode",
                      "unverified_stream_metadata","unverified_unity_platform",
                      "unsupported_texture_shape","start_fx_order_unverified",
                      "start_fx_crunch_byte_span","start_fx_crunch_header",
                      "start_fx_crunch_crc","start_fx_crunch_layout"}
                label=str(exc) if str(exc) in safe else "unverified"
                print(f"Original first Start FX payload: phase={label} payloads=false rendering=false")
            else:
                print(f"Original first Start FX payload: textures={len(catalog['rows'])} "
                      "full_mip_chains=true rendering=false")
                from .cuphead_start_fx_sampler_source import emit_sampler_catalog,verify_sampler_arm11
                try:
                    sampler_source=emit_sampler_catalog(catalog)
                    exclusive_write(root/"screen-fx-samplers.private.c",sampler_source.encode("ascii"))
                except (ValueError,OSError):
                    print("Original first Start FX sampler settings: phase=unverified rendering=false")
                else:
                    print(f"Original first Start FX sampler settings: textures={len(catalog['rows'])} rendering=false")
                    if args.prove_native:
                        try:
                            verify_sampler_arm11(fx_plan,catalog)
                        except (OSError,ValueError,ImportError):
                            print("Original first Start FX sampler binding: arm11=false rendering=false")
                        else:
                            print(f"Original first Start FX sampler binding: textures={len(catalog['rows'])} "
                                  "arm11=true provider=fixture rendering=false")
                if args.crunch_decoder is not None:
                    from .cuphead_start_fx_bc3 import restore,RestoreError
                    try:
                        restored,levels=restore(archive,fx_source,order,catalog,
                                                root/"screen-fx-bc3.private.bin",args.crunch_decoder)
                        exclusive_write(root/"screen-fx-bc3.private.json",
                                        json.dumps(restored,separators=(",",":")).encode("ascii"))
                        exclusive_write(root/"screen-fx-bc3.private.c",
                                        emit_payload_catalog(restored,bc3=True).encode("ascii"))
                    except (ValueError,OSError,RuntimeError,TypeError,KeyError,ImportError) as exc:
                        phase=str(exc) if isinstance(exc,RestoreError) else "decoder_unverified"
                        print(f"Original first Start FX BC3: phase={phase} rendering=false")
                    else:
                        print(f"Original first Start FX BC3: textures={len(order)} mips={levels} "
                              "base_parity=true rendering=false")
                        from .cuphead_start_fx_sd import stage_opening_sd
                        try:
                            stage_opening_sd(root/"opening-sd.private",root/"screen-fx-bc3.private.bin",
                                             fx_source,order,catalog,restored)
                        except (ValueError,OSError,TypeError,KeyError):
                            print("Original first Start FX SD package: unverified rendering=false")
                        else:
                            print("Original first Start FX SD package: staged=true sdk_open=false rendering=false")
                        from .cuphead_start_fx_pica import pack,emit_catalog,OpeningPicaError
                        try:
                            pages=pack(root/"screen-fx-bc3.private.bin",fx_source,order,restored,
                                       root/"screen-fx-pica.private.bin")
                            exclusive_write(root/"screen-fx-pica.private.c",
                                            emit_catalog(fx_source["bundle_sha"],pages).encode("ascii"))
                        except (ValueError,OSError,TypeError,KeyError,ImportError) as exc:
                            phase=str(exc) if isinstance(exc,OpeningPicaError) else "fx_pica_unverified"
                            print(f"Original first Start FX PICA: phase={phase} rendering=false")
                        else:
                            print(f"Original first Start FX PICA: textures={len(pages)} "
                                  f"tiled_bytes={sum(r.length for r in pages)} rendering=false")
            if args.prove_native:
                from .cuphead_start_fx_order import verify_cache_arm11
                try:
                    verify_cache_arm11(fx_plan)
                except (OSError,ValueError,ImportError):
                    print("Original first Start FX ordered cache: arm11=false")
                else:
                    print("Original first Start FX ordered cache: arm11=true provider=fixture rendering=false")
        event_rows=None
        event_path=records/"events.private.txt"
        try:
            _need(joined["scope_matches"],"boot_audio_events_observation_unverified")
            event_rows=read_events(event_path,authored["noise"]["manager_authored"])
        except (OSError,ValueError,KeyError,TypeError):
            classifications=("events_field","events_slot_type","events_list_type","events_list_bounds",
                             "events_list_entry","events_list_tail","events_delegate","events_delegate_bounds",
                             "events_duplicate_manager","events_tail","events_manager","events_owner","events_scene_owner")
            reason=next((r for r in classifications
                         if event_path.with_name(event_path.name+".refused_"+r).is_file()),"none")
            phase="refused" if any(event_path.with_name(event_path.name+suffix).exists()
                                   for suffix in (".entered",".refused",".duplicate")) else "not_observed"
            print(f"Original boot audio events: phase={phase} reason={reason} arm11=false playback=false")
        else:
            existing=sum(prior!=0 for prior,_ in event_rows)
            installed=sum(own for _,own in event_rows)
            print(f"Original boot audio events: phase=observed_windows installed={installed} "
                  f"slots_with_prior={existing} arm11=false playback=false")
        predicates=root/"startup-audio-predicate-list.private.ok"
        if args.prove_native and joined["scope_matches"] and predicates.is_file():
            try:
                _need(_read_bounded(predicates,128) in (b"verified\n",b"verified\r\n"),
                      "boot_audio_predicate_list_metadata_unverified")
                from .cuphead_boot_audio_predicate_list import verify_native as verify_predicates
                verify_predicates()
            except (OSError,ValueError) as exc:
                reason=str(exc)
                allowed={"boot_audio_predicate_list_metadata_unverified","private_player_arm11_compile_unavailable",
                         "private_player_arm11_compile_failed","private_player_arm11_execution_failed"}
                print("Original boot audio predicate list: arm11_ctor_add=false phase="+
                      (reason if reason in allowed else "unverified"))
            else:
                print("Original boot audio predicate list: arm11_ctor_add=true event_registration=false")
        state_phase="not_observed"
        if joined["lists"] is not None:
            try:
                read_preawake_storage(_read_bounded(records/"manager.private.txt",256*1024),
                                      authored["noise"]["manager_authored"],require_state=True)
                state_phase="joined"
            except (ValueError,KeyError,TypeError,OSError) as exc:
                state_phase=safe_reason(exc,"manager_state_unverified")
        joined["qualified_manager_state"]=state_phase=="joined"
        print(f"Original boot audio manager state: phase={state_phase} manager_awake=false")
        role_witness=records/"qualified-roles.private.txt"
        role_phase="not_observed"
        profile={}
        if joined["lists"] is not None and role_witness.is_file():
            try:
                _need(not (records/"qualified-roles.private.txt.refused").exists(),
                      "boot_audio_roles_not_observed")
                profile=verify_qualified_roles(_read_bounded(role_witness,256*1024),authored["noise"])
                role_phase="joined"
            except (ValueError,KeyError,TypeError,OSError) as exc:
                role_phase=safe_reason(exc,"qualified_roles_unverified")
        joined["qualified_roles"]=role_phase=="joined"
        print(f"Original boot audio roles: phase={role_phase} materialized=false")
        absence=bool(profile) and all(count==0 for count,_ in profile.values())
        print(f"Original boot audio deferred components: scoped_absence={str(absence).lower()} "
              "lifecycle=false")
        if joined["scope_matches"]:
            filename="source-join.private.json"
        elif joined["selection_matches"]:
            filename="selection-join.private.json"
        elif joined["lists"] is not None:
            filename="manager-join.private.json"
        else:
            filename=None
        if filename:
            with (records/filename).open("x",encoding="utf-8") as out:
                json.dump(joined,out)
        manager=str(joined["lists"] is not None).lower()
        selection=str(joined["selection_matches"]).lower()
        print(f"Original boot audio scope: list_rows_joined={manager} selection_joined={selection} "
              f"manager_phase={joined['manager_phase']} selection_phase={joined['selection_phase']} native_execution=false")
        differences=root_identity_signals(authored["noise"])
        print("Original boot audio source discriminants: "+" ".join(f"{k}={v}" for k,v in differences.items()))
        if joined["lists"] is not None:
            from .cuphead_boot_noise_storage_replay import verify_storage_replay
            verify_storage_replay(joined["lists"])
        if args.prove_native and joined["scope_matches"]:
            from .cuphead_boot_noise_selection_native import verify_native_selection,emit_source_lists,emit_manager_snapshot
            noise=authored["noise"]
            source=_read_bounded(native,256*1024).decode("ascii")
            verify_native_selection(source,noise["leaf"],joined["slot"])
            print("Original boot audio native callback: observed_selection_arm11=true persistence=true "
                  "manager_awake=false playback=false playability=false")
            if joined["qualified_roles"]:
                original_lists=emit_source_lists(joined["lists"],noise["leaf"],noise["manager_authored"])
                verify_native_selection(source,noise["leaf"],joined["slot"],list_proof=original_lists)
                print("Original boot audio native source lists: arm11_materialized=true "
                      "manager_fields=false manager_awake=false playback=false")
                if joined["qualified_manager_state"]:
                    snapshot=emit_manager_snapshot(joined["lists"],noise["leaf"],noise["manager_authored"])
                    if not manager_layout.is_file():
                        print("Original boot audio native manager: phase=layout_unverified manager_awake=false")
                        return 1
                    full_source=source+_read_bounded(manager_layout,8192).decode("ascii")
                    verify_native_selection(full_source,noise["leaf"],joined["slot"],list_proof=snapshot)
                    print("Original boot audio native manager: preawake_arm11=true fields_published=true "
                          "manager_awake=false playback=false")
                    channels=root/"startup-audio-channels.private.c"
                    route_source=""
                    if channels.is_file():
                        route_source=_read_bounded(channels,65536).decode("ascii")
                        verify_native_selection(full_source,noise["leaf"],joined["slot"],
                                                list_proof=snapshot+route_source)
                        print("Original boot audio native set channels: scoped_route_arm11=true "
                              "manager_awake=false playback=false")
                    init=root/"startup-audio-source-init.private.c"
                    if absence and init.is_file():
                        from .cuphead_boot_noise_source_init import emit_observed_true_profile
                        init_source=_read_bounded(init,8192).decode("ascii")
                        verify_native_selection(full_source+init_source,noise["leaf"],joined["slot"],
                                                list_proof=snapshot+emit_observed_true_profile(profile))
                        print("Original boot audio native source init: observed_true_branch_arm11=true "
                              "group_awake=false playback=false")
                        from .cuphead_boot_noise_group_init import ascii_case_identity
                        manager=noise["manager_authored"]
                        keys=[g["key"] for name in ("sounds","bgmPlaylist") for g in manager[name]]
                        scoped=bool(keys) and all(ascii_case_identity(k) for k in keys)
                        print(f"Original boot audio group keys: scoped_ascii_identity={str(scoped).lower()}")
                        group=root/"startup-audio-group-init.private.c"
                        if scoped and group.is_file():
                            group_source=_read_bounded(group,16384).decode("ascii")
                            verify_native_selection(full_source+init_source,noise["leaf"],joined["slot"],
                                list_proof=snapshot+route_source+emit_observed_true_profile(profile)+group_source)
                            print("Original boot audio native group init: scoped_arm11=true "
                                  "manager_awake=false playback=false")
                            prefix=root/"startup-audio-pre-events.private.c"
                            if route_source and prefix.is_file():
                                from .cuphead_boot_audio_awake_prefix import connect_group_hooks
                                hooked=connect_group_hooks(group_source,_read_bounded(prefix,65536).decode("ascii"))
                                verify_native_selection(full_source+init_source,noise["leaf"],joined["slot"],
                                    list_proof=snapshot+route_source+emit_observed_true_profile(profile)+hooked)
                                print("Original boot audio native awake prefix: dictionary_arm11=true "
                                      "base_arm11=true bgm_lists_arm11=true add_events=false manager_awake=false playback=false")
                                sites=root/"startup-audio-event-sites.private.json"
                                if event_rows is not None and sites.is_file():
                                    from .cuphead_boot_audio_event_sites import emit_registration
                                    try:
                                        sites_data=json.loads(_read_bounded(sites,65536).decode("ascii"))
                                        registration=emit_registration(sites_data,manager,event_rows)
                                    except (ValueError,KeyError,TypeError,OSError):
                                        print("Original boot audio native add events: phase=scope_unverified "
                                              "registration_arm11=false")
                                    else:
                                        verify_native_selection(full_source+init_source,noise["leaf"],joined["slot"],
                                            list_proof=snapshot+route_source+emit_observed_true_profile(profile)+
                                                       hooked+registration)
                                        print("Original boot audio native add events: registration_arm11=true "
                                              "invocation=false scoped_manager_awake_arm11=true playback=false scene_boot=false")
                                        completion=root/"startup-audio-loader-event.private.ok"
                                        if completion.is_file() and _read_bounded(completion,32)==b"verified\n":
                                            from .cuphead_boot_audio_event_sites import emit_completion_contract_test
                                            verify_native_selection(full_source+init_source,noise["leaf"],joined["slot"],
                                                list_proof=snapshot+route_source+emit_observed_true_profile(profile)+
                                                           hooked+registration+emit_completion_contract_test())
                                            print("Original boot audio loader event: callback_contract_arm11=true "
                                                  "original_playback=false scene_boot=false")
                                            from .cuphead_boot_audio_bgm import profile as bgm_profile,emit_test
                                            sources,alternates,groups,eligible=bgm_profile(manager)
                                            print(f"Original boot audio BGM profile: sources={sources} "
                                                  f"alternates={alternates} playlist={groups} eligible={eligible}")
                                            bgm=root/"startup-audio-bgm.private.c"
                                            if bgm.is_file():
                                                verify_native_selection(full_source+init_source,noise["leaf"],joined["slot"],
                                                    list_proof=snapshot+route_source+emit_observed_true_profile(profile)+
                                                               hooked+registration+_read_bounded(bgm,8192).decode("ascii")+
                                                               emit_test(manager))
                                                admitted=((not manager["autoplayBGM"] or not (sources or alternates)) and
                                                          (not manager["autoplayBGMPlaylist"] or not eligible))
                                                print("Original boot audio BGM callbacks: live_branch_arm11=true "
                                                      f"completion_return={str(admitted).lower()} playback=false scene_boot=false")
        return 0 if joined["scope_matches"] else 1
    except (BootNoiseObservationError, KeyError, OSError, ValueError, TypeError) as exc:
        print(f"Original boot audio scope: phase={safe_reason(exc,args.mode+'_unverified')} native_execution=false")
        return 1
    except Exception:
        print(f"Original boot audio scope: phase={args.mode}_unavailable native_execution=false")
        return 1


if __name__=="__main__":
    raise SystemExit(main())
