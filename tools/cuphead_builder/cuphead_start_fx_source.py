"""Resolve the first real boot texture bundle without guessing texture order."""
import argparse
from hashlib import sha256
from pathlib import Path

from .cuphead_arm11_aot import Unsupported,read_methods
from .cuphead_bundle_texture_payload import _stamp,read_payload_bundle
from .cuphead_first_start_proof import GAME,MOVE,verify_archive
from .cuphead_stage_index import data_directory

DIGESTS={
    0x06000b61:"b736ac72ad03a8cdb59c7a31800d8065ce9f17d10e2dd2ed26a4d36907dc6ebe",
    0x06000b63:"18cda6481ea8384b53cb7489dd9520c13adb3d0c7bd0817ba1b6215150c410d8",
    0x06000b66:"8bb08ec23e7531d830701ecd42efff75f068d216a685ebb962870d019bf60edd",
    0x06000b67:"57f52d723485620b484d74d7eeb2e3511be920e8eabd65061c9a2ecfc1aca510",
    0x06000b6d:"2ebdb845120a917c79570caf8b66b5c6c5232dafa328a70c5a46a2a5c13f4286",
    0x06000b75:"5db687c7c4a4e729285dcdc1bbd1135ab75c45ad28f4ebddf69118d14ebd6895",
    0x06000b7b:"eee1cd1035fda8cf3c537f20358e656ac1a9a125ee208dffa765d0acc23c8e0e",
    0x06000b81:"61e01a4cae169d30e6fa8f05777cf11bf725971cccaa9ee2c9d68a9e581542ed",
    0x06000b8f:"f27fda8d764925910a8963d54d59706e8068007d5090cd2a1fbd065595e04a15",
    0x06000bb6:"c0e822666434390877b1a40901cc9044c2c319e7830d5fecc9ecb9dc30643a0d",
    0x06000d54:"b6334b5f0a95d35e3db8254059e72575f15afdbde79a9db8393492e7a849e2c3",
}


def need(ok,label):
    if not ok:
        raise ValueError(label)


def verified_route(methods):
    verify_archive(methods)
    for token,digest in DIGESTS.items():
        row=methods[token]
        need(row.get("assembly")==GAME and row.get("metadata_token")==f"0x{token:08x}" and
             row.get("exception_handlers")==[] and
             sha256(bytes.fromhex("".join(i["bytes"] for i in row["instructions"]))).hexdigest()==digest,
             "start_fx_loader_original_body_unverified")
    i={q["offset"]:q["operand"] for q in methods[MOVE]["instructions"]}
    key=i[0x8cb57]["value"]
    load,cache=i[0x8cb61],i[0x8cb71]
    need(key==i[0x8cb6c]["value"] and key.isascii() and key.isidentifier() and
         (load.get("table"),load.get("rid"),load.get("signature_hex"))==
         ("MemberRef",0x65e,"000213000e128e9c") and
         (cache.get("table"),cache.get("rid"),cache.get("signature_hex"))==
         ("MemberRef",0x660,"000113000e"),"start_fx_original_scope_unverified")
    c={q["offset"]:q["operand"] for q in methods[0x06000b6d]["instructions"]}
    prefix=c[0x815de]["value"]
    need(prefix.isascii() and prefix.isidentifier() and
         c[0x815e3]["symbol"]=="AssetBundleLoader::AssetBundlePrefixTexture",
         "start_fx_original_texture_prefix_unverified")
    return prefix+key.lower()


def read_exact_texture_bundle(installation,methods,visit,*,loader=read_payload_bundle,bundle_root=None):
    data=data_directory(installation).resolve(strict=True)
    root=(data/"StreamingAssets"/"AssetBundles" if bundle_root is None else Path(bundle_root).absolute())
    path=root/verified_route(methods)
    try:
        need(path.resolve(strict=True)==path and not path.is_symlink(),"start_fx_source_namespace_unverified")
        return loader(path,_stamp(path.stat(follow_symlinks=False)),visit)
    except OSError:
        raise ValueError("start_fx_original_bundle_unavailable") from None


def unordered_inventory(serialized,unused_companion):
    count=sum(obj.type.name=="Texture2D" for file in serialized.values() for obj in file.objects.values())
    need(0<count<=4096,"start_fx_texture_inventory_unverified")
    return count


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installation",type=Path)
    parser.add_argument("methods",type=Path)
    args=parser.parse_args(argv)
    try:
        count=read_exact_texture_bundle(args.installation,read_methods(args.methods,GAME),unordered_inventory)
        print(f"Original first Start FX: texture_count={count} order_verified=false execution=false")
    except (ValueError,KeyError,TypeError,OSError,Unsupported) as exc:
        safe={"start_fx_original_bundle_unavailable","start_fx_source_namespace_unverified",
              "start_fx_loader_original_body_unverified","start_fx_original_scope_unverified",
              "start_fx_original_texture_prefix_unverified","start_fx_texture_inventory_unverified"}
        print(f"Original first Start FX: phase={str(exc) if str(exc) in safe else 'unverified'} execution=false")
        return 1
    return 0


if __name__=="__main__":
    raise SystemExit(main())
