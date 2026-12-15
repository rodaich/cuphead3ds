"""Write matching private CIL and type indexes from one opening compiler scan."""
import argparse
import json
import os
from pathlib import Path

NAMES=("Assembly-CSharp.dll","UnityEngine.CoreModule.dll","mscorlib.dll")
INDEX_KEYS=("assemblies","classes","type_references","method_count","methods_with_il",
            "il_dump","method_body_errors","errors")


def stage(root,scan,*,player=False):
    root=root.resolve(strict=True)
    install=root/("player" if player else "install")
    candidates=[p for p in install.rglob("Cuphead_Data")
                if p.is_dir() and not p.is_symlink() and
                (p/"Managed"/NAMES[0]).is_file() and (p/"level0").is_file()]
    if len(candidates)!=1 or not candidates[0].resolve(strict=True).is_relative_to(install):
        raise ValueError("opening_scan_installation")
    data=candidates[0]
    names=[]
    for name in NAMES:
        source=data/"Managed"/name
        if not source.is_file() or source.is_symlink() or source.resolve(strict=True)!=source:
            raise ValueError("opening_scan_source")
        names.append(source)
    managed=root/"managed"
    managed.mkdir()
    for source in names:
        os.link(source,managed/source.name)
    audit=scan(managed,root)
    compiled_names={row["file"] for row in audit["assemblies"] if row["methods_with_il"]>0}
    if not set(NAMES)<=compiled_names or not audit["classes"] or not audit["type_references"]:
        raise ValueError("opening_scan_output")
    if not (root/"CUPHEAD-MANAGED-METHODS.jsonl").is_file():
        raise ValueError("opening_scan_output")
    with (root/"CUPHEAD-MANAGED-TYPE-INDEX.json").open("x",encoding="utf-8") as index:
        json.dump({k:audit[k] for k in INDEX_KEYS},index,ensure_ascii=False)
    (root/"game-path").write_text(str(data.parent),encoding="utf-8")


def main():
    from .cuphead_deep_scan import scan_managed_assemblies
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--player",action="store_true")
    args=parser.parse_args()
    try:
        stage(args.root,scan_managed_assemblies,player=args.player)
    except (KeyError,IndexError,OSError,ValueError):
        print("Original opening managed scan: phase=unverified")
        return 1
    print("Original opening managed scan: cil=true types=true")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
