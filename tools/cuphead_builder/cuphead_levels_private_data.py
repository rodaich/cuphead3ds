"""Generate native Levels storage from a private, matching Mono probe receipt.

The three source images and the generated unit are personal build inputs. Never
publish the receipt or generated source. The receipt is a consistency contract,
not a cryptographic signature or permission to run other versions of the game.
"""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import struct

from .cuphead_levels_values_proof import LEVEL_COUNT, LEVELS

SCHEMA = "cuphead_levels_same_images_receipt_v1"
FRAMEWORKS = {"v2.0.50727", "v4.0.30319"}


def source_digests(root):
    # Import late so the native probe can produce a receipt after its checks.
    from .cuphead_levels_mono_runtime_probe import inputs
    result = {}
    for scope, path in zip(("runtime","game","corlib"),inputs(root)):
        h = sha256()
        size=0
        with path.open("rb") as f:
            while chunk := f.read(1024 * 1024):
                size+=len(chunk)
                if size>64*1024**2:
                    raise ValueError("source_image_size")
                h.update(chunk)
        if not size:
            raise ValueError("source_image_empty")
        result[scope] = h.hexdigest()
    return result


def word_bytes(words):
    if (len(words)!=LEVEL_COUNT or any(type(x) is not int or not 0<=x<=0xffffffff for x in words)
            or any(a>b for a,b in zip(words,words[1:]))):
        raise ValueError("malformed_unsigned_levels")
    return b"".join(struct.pack("<I",x) for x in words)


def receipt_record(digests,words,framework):
    if (framework not in FRAMEWORKS or set(digests)!={"runtime","game","corlib"}
            or any(type(x) is not str or len(x)!=64 or any(c not in "0123456789abcdef" for c in x)
                   for x in digests.values())):
        raise ValueError("malformed_runtime_receipt")
    return {"schema":SCHEMA, "enum_type_token":f"{LEVELS:08x}",
            "count":LEVEL_COUNT, "ordering":"uint32_ascending_aliases_retained",
            "cloned_exact_enum_arrays":True,"framework":framework,
            "source_sha256":dict(digests),"ordered_data_sha256":sha256(word_bytes(words)).hexdigest()}


def exclusive_write(path,data):
    # Only fresh private destinations. Generated files contain original data.
    path = Path(path)
    with os.fdopen(os.open(path, os.O_WRONLY|os.O_CREAT|os.O_EXCL, 0o600),"wb") as output:
        output.write(data)


def render_source(receipt, digests, words):
    expected = receipt_record(digests,words,receipt.get("framework"))
    if any(type(receipt.get(key)) is not type(value) for key,value in expected.items()) or receipt!=expected:
        raise ValueError("runtime_receipt_mismatch")
    lines = [
        "/* PRIVATE: generated from your exact verified original Cuphead install. Do not distribute. */",
        '#include "cuphead_levels_values.h"',
        "const uint32_t cup_levels_verified_source[CUP_LEVELS_ARRAY_COUNT] = {",
    ]
    for i in range(0, len(words), 7):
        lines.append("    " + ", ".join(f"UINT32_C(0x{x:08x})" for x in words[i:i+7]) + ",")
    lines.extend(["};",""])
    return "\n".join(lines).encode("ascii")


def generate(root,receipt_path,output):
    from .cuphead_levels_mono_runtime_probe import inputs, metadata
    digests = source_digests(root)
    _, game, clr = inputs(root)
    words = metadata(game,clr)
    with Path(receipt_path).open("rb") as f:
        raw = f.read(4097)
    if len(raw)>4096:
        raise ValueError("runtime_receipt_size")
    source=render_source(json.loads(raw),digests,words)
    if source_digests(root)!=digests:
        raise ValueError("runtime_source_changed")
    exclusive_write(output,source)


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("receipt",type=Path)
    parser.add_argument("private_c_output",type=Path)
    args=parser.parse_args(argv)
    try:
        generate(args.root,args.receipt,args.private_c_output)
    except Exception:
        print('{"status":"original_levels_private_source_unverified"}')
        return 1
    print('{"status":"original_levels_private_source_generated","count":70}')
    return 0


if __name__=="__main__":
    raise SystemExit(main())
