"""Count-only proof of the actual PlayerInput port layout on a private source runner."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

try:
    from .cuphead_playerinput_layout import ASSEMBLY, BASE, CAMERA, PLAYER, PlayerInputLayoutError, private_playerinput_layout
    from .cuphead_player_prefab_awake import read_private_plan
    from .cuphead_player_template_pointers import plan_private_player_pointer_slots
except ImportError:
    from cuphead_playerinput_layout import ASSEMBLY, BASE, CAMERA, PLAYER, PlayerInputLayoutError, private_playerinput_layout
    from cuphead_player_prefab_awake import read_private_plan
    from cuphead_player_template_pointers import plan_private_player_pointer_slots


class ProbeError(ValueError):
    """Exception text is never put into the public runner log."""


def require(ok):
    if not ok:
        raise ProbeError()


def normalize_pointers(template):
    def ident(value):
        require(isinstance(value,list) and len(value)==3 and type(value[0]) is str
                and type(value[1]) is int and value[1]!=0 and type(value[2]) is str)
        return tuple(value)
    for row in template["pointers"]:
        row["source"]=ident(row["source"])
        for item in row["references"]:
            if item["target"] is not None:
                item["target"]=ident(item["target"])
    return template


def verify_coverage(layout, meta):
    expected={}
    for token, name in ((BASE,"AbstractMonoBehaviour"),(PLAYER,"PlayerInput")):
        candidates=[x for x in meta["classes"] if x.get("assembly")==ASSEMBLY
                    and x.get("metadata_token")==token and x.get("full_name")==name]
        require(len(candidates)==1)
        for field in candidates[0]["field_metadata"]:
            flags=re.findall(r"^\s*fdStatic\s+(True|False)\s*$",field.get("flags",""),re.M)
            require(len(flags)==1)
            if flags[0]=="False":
                member=field["metadata_token"]
                require(isinstance(member,str) and member not in expected)
                expected[member]=token, name+"::"+field["name"], field["signature_hex"]
    require(layout.get("inherited_prefixes")=={PLAYER:BASE}
            and layout.get("engine_root_payload_prefix")==0)
    actual=layout["fields"]
    require(expected.keys()==actual.keys())
    for token,(owner,symbol,signature) in expected.items():
        row=actual[token]
        require((row["owner_token"],row["symbol"],row["signature_hex"])==(owner,symbol,signature))
    require(CAMERA in actual and actual[CAMERA]["owner_token"]==PLAYER)
    return len(expected)


def summarize_camera(pointer_plan):
    found=[r for r in pointer_plan["private_bindings"] if r["field_token"]==CAMERA]
    require(len(found)<=1)
    if not found:
        return "not_verified"
    row=found[0]
    require(row["slot"] is not None and row["declaring_type_token"]==PLAYER)
    if row["target_kind"]=="internal":
        require(row["template_target"][2] in ("Transform","RectTransform"))
        return "verified_internal"
    require(row["target_kind"]=="null" and row["template_target"] is None)
    return "verified_explicit_null"


def run_probe(plan_path, metadata_path, game_dll):
    # These are private files from the same verified original-install run.
    # Only the raw DLL and managed index have a cross-checked fingerprint.
    require(all(p.is_file() and not p.is_symlink() for p in (plan_path,metadata_path,game_dll)))
    require(game_dll.name==ASSEMBLY and 0<game_dll.stat().st_size<=64*1024*1024
            and 0<metadata_path.stat().st_size<=192*1024*1024)
    with game_dll.open("rb") as stream:
        h=hashlib.sha256()
        for chunk in iter(lambda:stream.read(1024*1024),b""):
            h.update(chunk)
    sha=h.hexdigest()
    meta=json.loads(metadata_path.read_text(encoding="utf-8"))
    require([r.get("sha256") for r in meta["assemblies"] if r.get("file")==ASSEMBLY]==[sha])
    layout=private_playerinput_layout(game_dll,sha)
    count=verify_coverage(layout,meta)
    template=normalize_pointers(read_private_plan(plan_path))
    plan=plan_private_player_pointer_slots(template,meta,sha,layout=layout)
    return {"status":"playerinput_original_layout_verified", "verified_instance_fields":count,
            "authored_camera":summarize_camera(plan),"covers_runtime_instantiation":False,
            "covers_reference_materialization":False}


def main(argv=None):
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("private_plan",type=Path)
    cli.add_argument("private_metadata",type=Path)
    cli.add_argument("original_game_assembly",type=Path)
    cli.add_argument("--require-authored-camera",action="store_true",
                     help="fail if the camera target, including explicit null, is not independently proven")
    args=cli.parse_args(argv)
    try:
        result=run_probe(args.private_plan,args.private_metadata,args.original_game_assembly)
    except PlayerInputLayoutError as exc:
        # An allowlist of exact safety labels prevents arbitrary exception text.
        reasons={"player_layout_unsupported_instance_field_shape","player_layout_unsupported_reference_scope",
                 "player_layout_reference_assembly_missing","player_layout_wrong_engine_root",
                 "player_layout_wrong_game_inheritance","player_layout_original_metadata_unavailable",
                 "player_layout_unverified_inline_enum","player_layout_wrong_inline_enum",
                 "player_layout_wrong_inline_enum_base","player_layout_wrong_inline_enum_scope",
                 "player_layout_wrong_inline_enum_storage"}
        reason=str(exc) if str(exc) in reasons else "raw_layout_validation_failed"
        print(json.dumps({"status":"playerinput_original_layout_unverified","reason":reason}),file=sys.stderr)
        return 1
    except Exception:
        print('{"status":"playerinput_original_layout_unverified","reason":"private_source_check_failed"}',
              file=sys.stderr)
        return 1
    print(json.dumps(result,sort_keys=True))
    return int(args.require_authored_camera and result["authored_camera"]=="not_verified")


if __name__=="__main__":
    raise SystemExit(main())
