"""Validate original Unity query ordering against an independent private scope."""
from dataclasses import dataclass, field
import re


class SceneOrderObservationError(ValueError):
    pass


def need(ok,why):
    if not ok:
        raise SceneOrderObservationError(why)


META=("binding_sha256","engine_image_sha256","unity_version","process_word_bytes","build_index","frame")
SCHEMA="cuphead-unity-scene-query-order-v1"


@dataclass(frozen=True,repr=False)
class VerifiedQueryOrder:
    root_slots: tuple=field(repr=False)
    query_slots: tuple=field(repr=False)
    raw_hide_flags: tuple=field(repr=False)


def verify(observed,expected,component_active,query_members,root_count):
    """query_members is the separately proven set for the exact closed call.

    Raw HideFlags are retained but are not translated into DontSave here.
    Unknown and newly spawned objects require a fresh proven observation.
    """
    shape={"schema","root_slots","component_active","component_hide_flags","returned_component_slots"}
    need(type(observed) is dict and set(observed)==shape|set(META) and
         observed.get("schema")==SCHEMA and type(expected) is dict and set(expected)==set(META),
         "scene_order_bad_schema")
    need(all(type(observed[k]) is type(expected[k]) and observed[k]==expected[k] for k in META),
         "scene_order_source_or_frame_changed")
    need(all(type(expected[k]) is str and re.fullmatch(r"[a-f0-9]{64}",expected[k]) for k in META[:2]) and
         type(expected["unity_version"]) is str and re.fullmatch(r"2017\.\d+\.\d+f\d+",expected["unity_version"]) and
         all(type(expected[k]) is int for k in META[3:]) and expected["build_index"]==12 and
         expected["process_word_bytes"] in (4,8) and 0<=expected["frame"]<1<<31,
         "scene_order_bad_source_scope")
    roots=observed["root_slots"]
    need(type(root_count) is int and 0<root_count<=256 and type(roots) is list and len(roots)==root_count
         and all(type(r) is int for r in roots) and set(roots)==set(range(root_count)),"scene_order_root_scope")
    act=observed["component_active"]
    flags=observed["component_hide_flags"]
    need(type(component_active) is tuple and root_count<=len(component_active)<=256 and
         all(type(v) is int and v in (0,1) for v in component_active) and type(act) is list and
         all(type(v) is int and v in (0,1) for v in act) and tuple(act)==component_active and
         type(flags) is list and len(flags)==len(act) and all(type(f) is int and -(1<<31)<=f<1<<31 for f in flags),
         "scene_order_component_scope")
    order=observed["returned_component_slots"]
    need(type(query_members) is tuple and
         all(type(i) is int and 0<=i<len(act) and act[i] for i in query_members)
         and len(set(query_members))==len(query_members) and type(order) is list and len(order)==len(query_members)
         and all(type(i) is int for i in order) and set(order)==set(query_members),"scene_order_query_scope")
    return VerifiedQueryOrder(tuple(roots),tuple(order),tuple(f&0xffffffff for f in flags))
