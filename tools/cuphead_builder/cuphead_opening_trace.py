"""Stage the pinned upstream graphics tracer and check a private D3D11 capture."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import subprocess
import time
import urllib.request

RELEASE="14.0"
ARCHES={
    0x14c:("win32",33210564,"3f2548621ea25a714198ac367f429f6c6f095f04fbeb2a610e534131ed8febbe"),
    0x8664:("win64",34802182,"32c702683770ba00b06a12a95fe1afdd7d7353cf519adf2073e6433f78147dc3"),
}
TRACE_MAX=2<<30
REPORT_MAX=16<<20
METHODS=("CreateVertexShader","CreatePixelShader","VSSetShader","PSSetShader",
         "IASetVertexBuffers","IASetIndexBuffer","IASetInputLayout","IASetPrimitiveTopology",
         "VSSetConstantBuffers","PSSetConstantBuffers","DrawIndexed","Draw")


def need(ok):
    if not ok:
        raise ValueError("opening_trace_unverified")


def machine(path):
    need(path.is_file() and not path.is_symlink())
    with path.open("rb") as f:
        h=f.read(64)
        need(len(h)==64 and h[:2]==b"MZ")
        off=struct.unpack_from("<I",h,60)[0]
        need(64<=off<=1<<20)
        f.seek(off)
        pe=f.read(6)
        need(len(pe)==6 and pe[:4]==b"PE\0\0")
        found=struct.unpack_from("<H",pe,4)[0]
        need(found in ARCHES)
        return found


def install(root):
    root=root.resolve(strict=True)
    exe=root/"player"/"Cuphead.exe"
    target=machine(exe)
    arch,expected,digest=ARCHES[target]
    tool=root/"trace-tool"
    tool.mkdir()
    archive=tool/"upstream.7z"
    url=f"https://github.com/apitrace/apitrace/releases/download/{RELEASE}/apitrace-{RELEASE}-{arch}.7z"
    checksum=sha256()
    count=0
    request=urllib.request.Request(url,headers={"User-Agent":"Cuphead3DS-graphics-observer/1.0"})
    deadline=time.monotonic()+90
    with urllib.request.urlopen(request,timeout=30) as response,archive.open("xb") as f:
        while block:=response.read(1<<20):
            count+=len(block)
            need(count<=expected and time.monotonic()<=deadline)
            checksum.update(block)
            f.write(block)
    need(count==expected and checksum.hexdigest()==digest)
    seven=shutil.which("7z") or shutil.which("7z.exe")
    if seven is None and os.name=="nt":
        candidate=Path(os.environ.get("ProgramFiles","C:/Program Files"))/"7-Zip"/"7z.exe"
        if candidate.is_file():
            seven=str(candidate)
    need(seven is not None)
    subprocess.run([seven,"x","-y",f"-o{tool}",str(archive)],stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL,check=True,timeout=90)
    archive.unlink()
    candidates=[p for p in tool.rglob("apitrace.exe") if p.is_file() and not p.is_symlink()]
    need(len(candidates)==1 and machine(candidates[0])==target and
         candidates[0].resolve(strict=True).is_relative_to(tool))
    (tool/"path.txt").write_text(str(candidates[0]),encoding="utf-8")


def evidence_lines(data):
    need(0<len(data)<=REPORT_MAX)
    names=rb"|".join(word.encode("ascii") for word in METHODS)
    target=re.compile(rb"^\s*[0-9]+\s+ID3D11[A-Za-z0-9]*::("+names+rb")\(")
    out=set()
    for line in data.splitlines():
        match=target.match(line)
        if match:
            out.add(match.group(1).decode("ascii"))
    return title_flags(out)


def title_flags(names):
    return (
        {"CreateVertexShader","CreatePixelShader","VSSetShader","PSSetShader"}<=names,
        {"IASetVertexBuffers","IASetInputLayout","IASetPrimitiveTopology"}<=names,
        bool({"Draw","DrawIndexed"}&names),
    )


def verify(root):
    root=root.resolve(strict=True)
    path=root/"opening.private.trace"
    status=path.stat(follow_symlinks=False)
    need(stat.S_ISREG(status.st_mode) and 0<status.st_size<=TRACE_MAX)
    path_ref=root/"trace-tool"/"path.txt"
    exe=Path(path_ref.read_text(encoding="utf-8")).resolve(strict=True)
    need(exe.is_relative_to(root/"trace-tool") and exe.name=="apitrace.exe")
    report=root/"opening-trace-dump.private.txt"
    with report.open("xb") as out, subprocess.Popen(
        [str(exe),"dump","--color=never","--grep=::("+"|".join(METHODS)+")$",str(path)],
        cwd=root,stdout=out,stderr=subprocess.DEVNULL,
    ) as proc:
        limit=time.monotonic()+55
        while proc.poll() is None:
            if time.monotonic()>limit or report.stat().st_size>REPORT_MAX:
                proc.kill()
                proc.wait()
                raise ValueError("opening_trace_unverified")
            time.sleep(0.15)
        need(proc.returncode==0)
    with report.open("rb") as f:
        shaders,ia,draw=evidence_lines(f.read(REPORT_MAX+1))
    need(shaders and ia and draw)
    # These are global trace capabilities, not proof of the opening shader pair.
    print("Original Windows DXGI capture: shaders=true input_assembly=true draws=true opening_bound=false azahar=false")


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("install","verify"))
    p.add_argument("root",type=Path)
    a=p.parse_args(argv)
    try:
        {"install":install,"verify":verify}[a.mode](a.root)
    except (OSError,ValueError,subprocess.SubprocessError):
        print(f"Original Windows DXGI capture: phase={a.mode}_unverified azahar=false")
        return 1
    if a.mode=="install":
        print("Original Windows DXGI capture tool: upstream_digest=true architecture=true")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
