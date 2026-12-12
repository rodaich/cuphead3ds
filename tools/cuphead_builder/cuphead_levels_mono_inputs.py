"""Private original DLL acquisition for the Windows Mono enum probe.

No original executable, image, or dependency data is uploaded.
"""
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys
import urllib.parse
import urllib.request

from .cuphead_levels_mono_runtime_probe import CANDIDATES, architecture, inputs


LIMIT_ARCHIVE = 8 * 1024**3
LIMIT_MODULE = 64 * 1024**2
GAME = PurePosixPath("Cuphead_Data/Managed/Assembly-CSharp.dll")
CLR = PurePosixPath("Cuphead_Data/Managed/mscorlib.dll")
RUNTIMES = tuple(PurePosixPath(x.as_posix()) for x in CANDIDATES)
STARTUP_REQUIRED = tuple(GAME.with_name(name) for name in
                         ("UnityEngine.CoreModule.dll", "UnityEngine.Physics2DModule.dll"))
# The original inherited camera layout authenticates its Animator and
# 3D Rigidbody TypeRefs in the real linked assemblies. Copy only these named
# siblings for startup analysis; absent modules still fail the raw ABI proof.
CAMERA_LAYOUT_DEPENDENCIES = tuple(GAME.with_name(name) for name in
                                   ("UnityEngine.AnimationModule.dll", "UnityEngine.PhysicsModule.dll"))
STARTUP_OPTIONAL = (*tuple(GAME.with_name(name) for name in
                           ("System.Core.dll", "Assembly-CSharp-firstpass.dll", "UnityEngine.AudioModule.dll")),
                    *CAMERA_LAYOUT_DEPENDENCIES)


def matching(paths, startup_modules=False):
    table = {}
    suffix = "/" + GAME.as_posix().casefold()
    for entry in paths:
        norm = entry.replace("\\","/")
        if norm.casefold().endswith(suffix) or norm.casefold()==GAME.as_posix().casefold():
            key = norm[:-len(GAME.as_posix())].casefold()
            table.setdefault(key, []).append(entry)
    if len(table)!=1 or len(next(iter(table.values())))!=1:
        raise ValueError("game image missing or ambiguous")
    prefix = next(iter(table))
    extras = (*STARTUP_REQUIRED, *STARTUP_OPTIONAL) if startup_modules else ()
    cases = {part.as_posix().casefold():part for part in (GAME, CLR, *RUNTIMES, *extras)}
    result = {}
    for entry in paths:
        norm = entry.replace("\\","/").casefold()
        if not norm.startswith(prefix):
            continue
        part = cases.get(norm[len(prefix):])
        if part is not None:
            if part in result:
                raise ValueError("image path ambiguous")
            result[part] = entry
    if GAME not in result or CLR not in result or sum(x in result for x in RUNTIMES)!=1:
        raise ValueError("exact bundled runtime missing or ambiguous")
    if startup_modules and any(part not in result for part in STARTUP_REQUIRED):
        raise ValueError("exact startup dependency missing")
    return result


def stage(root, url, startup_modules=False):
    if urllib.parse.urlsplit(url).scheme!="https" or not urllib.parse.urlsplit(url).hostname:
        raise ValueError("invalid installation URL")
    root.mkdir(mode=0o700)
    archive = root / "original.archive"
    req = urllib.request.Request(url,headers={"User-Agent":"Cuphead3DS-Mono-verification/1.0"})
    try:
        with urllib.request.urlopen(req,timeout=120) as src, archive.open("xb") as out:
            if urllib.parse.urlsplit(src.geturl()).scheme!="https":
                raise ValueError("invalid installation redirect")
            total = 0
            while data := src.read(1024 * 1024):
                total += len(data)
                if total > LIMIT_ARCHIVE:
                    raise ValueError("archive too large")
                out.write(data)
        listed = subprocess.run(["7z","l","-slt","--",str(archive)],check=True,capture_output=True,
                                timeout=30,encoding="utf-8",errors="strict")
        entries = [x[7:] for x in listed.stdout.splitlines() if x.startswith("Path = ")]
        for target, entry in matching(entries, startup_modules=startup_modules).items():
            dest = root.joinpath(*target.parts)
            dest.parent.mkdir(parents=True,exist_ok=True)
            # Use an exact 7z selector; only ever write to controlled canonical paths.
            with subprocess.Popen(["7z","x","-so","-spd","--",str(archive),entry],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL) as proc:
                try:
                    with dest.open("xb") as out:
                        payload = proc.stdout.read(LIMIT_MODULE+1)
                        if not 0 < len(payload) <= LIMIT_MODULE:
                            raise ValueError("image size out of bounds")
                        out.write(payload)
                    if proc.wait(timeout=30):
                        raise ValueError("selection failed")
                except Exception:
                    proc.kill()
                    raise
    finally:
        archive.unlink(missing_ok=True)
    return architecture(inputs(root)[0])


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        if len(argv) not in (1, 2) or (len(argv) == 2 and argv[1] != "--startup-modules"):
            raise ValueError("fixed private root required")
        url = os.environ.pop("CUPHEAD_INSTALLATION_URL","").strip()
        arch = stage(Path(argv[0]),url,startup_modules=len(argv)==2)
        if gh_output := os.environ.get("GITHUB_OUTPUT"):
            with Path(gh_output).open("a",encoding="utf-8") as out:
                print("arch="+arch,file=out)
    except Exception:
        print("original_levels_mono_private_inputs_unavailable")
        return 1
    print("original_levels_mono_private_inputs_ready")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
