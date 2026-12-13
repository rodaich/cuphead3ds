"""Host-only restoration of all BC3 blocks in authenticated original CRN rows."""
from hashlib import sha256
import argparse
import os
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from .cuphead_bundle_texture_payload import _stamp
from .cuphead_prefab_pica_textures import _level_bytes
from .cuphead_start_fx_order import emit_plan,need
from .cuphead_start_fx_payload import (
    MAX_ARCHIVE,UNITY_DXT5_CRUNCH,emit_payload_catalog,
)

# Pin the open-source Unity Crunch implementation; don't let an archive,
# game installation, environment setting, or script select decoder sources.
ORIGIN=("https://raw.githubusercontent.com/Perfare/AssetStudio/"
        "d158e864b556b5970709c2a52e47944d53aa98a2/Texture2DDecoderNative/unitycrunch/")
DEPS={
    "crn_decomp.h":"62108f2a89806f68d36d05b9c4e04ab163ce280ac427ae9916e5929b2aa9ebc6",
    "crn_defs.h":"9bdb576f07dc2673d632c89ebb9e69199851cced6d7269cf3134ae9cfb935f5c",
    "crnlib.h":"cf05c16902e0c282369a5d4468c4c97aa0e8538c22aeb63713e2ae7b043395b8",
}
MAX_CRN=24<<20


class RestoreError(ValueError):
    """Only fixed labels may leave a private builder run."""


def check(ok,phase):
    if not ok:
        raise RestoreError(phase)


def build_decoder(output,*,cc=None):
    output=Path(output).absolute()
    target=output.parent.resolve(strict=True)/output.name
    check(not target.exists() and not target.is_symlink(),"decoder_destination")
    source=Path(__file__).with_name("host")/"cuphead_unity_crunch.cpp"
    with TemporaryDirectory(prefix="cuphead-fx-decoder-") as tmp:
        tmp=Path(tmp)
        try:
            for name,digest in DEPS.items():
                with urlopen(ORIGIN+name,timeout=20) as response:
                    raw=response.read((256<<10)+1)
                check(len(raw)<=256<<10 and sha256(raw).hexdigest()==digest,"decoder_dependency")
                (tmp/name).write_bytes(raw)
            exe=tmp/("tool.exe" if os.name=="nt" else "tool")
            args=cc or (sys.executable,"-m","ziglang","c++")
            arch=["-target","x86_64-windows-gnu"] if cc is None and os.name=="nt" else []
            env=dict(os.environ)
            env.setdefault("ZIG_LOCAL_CACHE_DIR",str(tmp/"zig-local"))
            env.setdefault("ZIG_GLOBAL_CACHE_DIR",str(tmp/"zig-global"))
            compiled=subprocess.run([*args,*arch,"-std=c++17","-O2","-DNDEBUG","-isystem",str(tmp),
                                     str(source),"-o",str(exe)],capture_output=True,timeout=150,env=env)
            check(compiled.returncode==0,"decoder_compile")
            # Negative control must not output a fake texture.
            bad=subprocess.run([str(exe)],input=b"Hx",capture_output=True,timeout=10,cwd=tmp)
            check(bad.returncode==2 and not bad.stdout,"decoder_smoke")
            size=exe.stat().st_size
            check(0<size<=64<<20,"decoder_compile")
            with os.fdopen(os.open(target,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_BINARY",0),0o700),"wb") as stream:
                stream.write(exe.read_bytes())
        except (OSError,subprocess.SubprocessError) as exc:
            raise RestoreError("decoder_unavailable") from None
    return target


def decode(tool,data):
    tool=Path(tool).resolve(strict=True)
    check(type(data) is bytes and 74<len(data)<=MAX_CRN and tool.is_file(),"decoder_input")
    try:
        result=subprocess.run([str(tool)],input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                              timeout=10,cwd=tool.parent)
    except (OSError,subprocess.SubprocessError):
        raise RestoreError("decoder_unavailable") from None
    check(result.returncode==0,"decoder_rejected_container")
    return result.stdout


def restore(archive,source,order,raw_catalog,output,tool,*,unpack=decode,base_decoder=None):
    """Transcode without loss to original BC3 blocks; keep input bytes private."""
    emit_plan(source,order)
    emit_payload_catalog(raw_catalog)
    check(raw_catalog["bundle_sha256"]==source["bundle_sha"] and len(raw_catalog["rows"])==len(order),
          "decoder_catalog")
    if base_decoder is None:
        from texture2ddecoder import unpack_unity_crunch as base_decoder
    by_id={tuple(r[4:]):r[1:4] for r in source["textures"]}
    rows=[]
    offset=total_levels=0
    flags=os.O_RDONLY|getattr(os,"O_BINARY",0)|getattr(os,"O_NOFOLLOW",0)
    check(not Path(archive).is_symlink(),"decoder_catalog")
    with os.fdopen(os.open(archive,flags),"rb") as src:
        initial=os.fstat(src.fileno())
        check(stat.S_ISREG(initial.st_mode) and initial.st_size==raw_catalog["bytes"],"decoder_catalog")
        with os.fdopen(os.open(output,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_BINARY",0),0o600),"wb") as dest:
            try:
                for origin,row in zip(order,raw_catalog["rows"]):
                    check(row["format"]==UNITY_DXT5_CRUNCH and row["base_bytes"]==0 and
                          row["offset"]==src.tell() and 74<row["bytes"]<=MAX_CRN,"decoder_catalog")
                    w,h,mips=by_id[origin]
                    check(0<w<=4096 and 0<h<=4096 and 0<mips<=max(w,h).bit_length(),"decoder_catalog")
                    lengths=[_level_bytes(max(1,w>>i),max(1,h>>i),(4,16)) for i in range(mips)]
                    wanted=sum(lengths)
                    check(0<wanted<=MAX_CRN and wanted<=MAX_ARCHIVE-offset,"decoder_output_budget")
                    raw=src.read(row["bytes"])
                    check(len(raw)==row["bytes"] and sha256(raw).hexdigest()==row["sha256"],"decoder_archive_hash")
                    decoded=unpack(tool,raw)
                    check(type(decoded) is bytes and len(decoded)==wanted,"decoder_output_size")
                    # Public UnityPy decoder only unpacks level 0; compare
                    # that level, never claim it verified the non-base mips.
                    base=base_decoder(raw)
                    check(type(base) is bytes and len(base)==lengths[0] and decoded.startswith(base),
                          "decoder_base_parity")
                    check(dest.write(decoded)==wanted,"decoder_archive_write")
                    rows.append(dict(offset=offset,bytes=wanted,base_bytes=lengths[0],format=12,
                                     sha256=sha256(decoded).hexdigest()))
                    total_levels+=mips
                    offset+=wanted
                check(src.tell()==raw_catalog["bytes"] and not src.read(1) and
                      _stamp(os.fstat(src.fileno()))==_stamp(initial),"decoder_archive_hash")
                dest.flush()
            except BaseException:
                dest.close()
                Path(output).unlink()
                raise
    out=dict(schema=1,bundle_sha256=source["bundle_sha"],bytes=offset,rows=rows)
    return out,total_levels


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output",type=Path)
    args=parser.parse_args(argv)
    try:
        build_decoder(args.output)
    except (RestoreError,OSError) as exc:
        phase=str(exc) if isinstance(exc,RestoreError) else "decoder_unavailable"
        print(f"Opening Crunch host tool: phase={phase}")
        return 1
    print("Opening Crunch host tool: compiled=true")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
