"""Reduce a disposable Windows launch log to fixed diagnostic status only."""
from pathlib import Path
import re
import stat
import sys


MAX_LOG = 512 * 1024
SIGNALS = {
    "unity_start": r"^Initialize engine version:\s*\d+\.\d+\.\d+[a-z]\d+(?:\s|$)",
    "graphics_init": r"^GfxDevice: creating device client;",
    "headless_graphics": r"^\s*(?:NullGfxDevice:|Renderer:\s*Null Device\s*$)",
    "graphics_error": r"^(?:Failed to initialize graphics(?:\s|:|$)|Failed to create (?:a )?(?:D3D11|Direct3D|graphics) device(?:\s|:|$))",
    "mono_started": r"^(?:Mono path\[0\]\s*=|Begin MonoManager ReloadAssembly(?:\s|$))",
    "mono_reload_complete": r"^\s*- Completed reload, in\s+[0-9.]+\s+seconds?",
    "managed_load_error": r"^(?:Could not load file or assembly\b|(?:System\.)?(?:TypeLoadException|MissingMethodException|ReflectionTypeLoadException|FileLoadException):)",
    "managed_bad_image": r"^\s*(?:System\.)?BadImageFormatException:",
    "managed_method_access": r"^\s*(?:System\.)?MethodAccessException:",
    "managed_type_load": r"^\s*(?:System\.)?TypeLoadException:",
    "managed_missing_method": r"^\s*(?:System\.)?MissingMethodException:",
    "managed_observer_context": r"(?im)(?:^|[^A-Za-z0-9_.])CupheadUnityBootAudioObservation(?:[.: ]|$)",
    "data_error": r"^(?:Failed to load (?:PlayerSettings|globalgamemanagers)\b|Unable to (?:read|open) (?:archive file|asset bundle)\b|Failed to (?:read|open) file\b)",
    "platform_error": r"^\s*(?:\[Steamworks\.NET\]\s*)?(?:SteamAPI_Init\(\) failed\b|SteamAPI initialization failed\b|Steam is not running\b)",
}


def regular_file(path):
    mode = path.stat(follow_symlinks=False)
    return stat.S_ISREG(mode.st_mode) and not (
        getattr(mode, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def read_log(path):
    try:
        if not regular_file(path):
            return "unreadable", ""
        with path.open("rb") as file:
            raw = file.read(MAX_LOG + 1)
    except FileNotFoundError:
        return "absent", ""
    except OSError:
        return "unreadable", ""
    if not raw:
        return "empty", ""
    encoding = "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
    truncated = len(raw) > MAX_LOG
    text = raw[:MAX_LOG].decode(encoding, errors="replace")
    if truncated:
        text = text[:text.rfind("\n") + 1]
    return ("truncated" if truncated else "present"), text


def read_marker(receipt, leaf):
    try:
        return regular_file(receipt / leaf)
    except OSError:
        return False


EXCEPTION_TYPES={
    "NullReferenceException":"null_reference",
    "MissingReferenceException":"unity_destroyed_reference",
    "TypeInitializationException":"type_initialization",
    "InvalidOperationException":"invalid_operation",
    "ArgumentNullException":"argument_null",
    "ArgumentException":"argument",
    "DllNotFoundException":"native_library_unavailable",
    "EntryPointNotFoundException":"native_entry_unavailable",
    "NotSupportedException":"not_supported",
    "BadImageFormatException":"bad_image",
    "MissingMethodException":"missing_method",
    "TypeLoadException":"type_load",
    "MethodAccessException":"method_access",
    "InvalidProgramException":"invalid_il",
    "VerificationException":"verification",
    "FileNotFoundException":"file_not_found",
    "UnauthorizedAccessException":"access_denied",
}
EXCEPTION_HEADER=re.compile(r"^\s*(?:[A-Za-z_][A-Za-z0-9_]*\.)*([A-Z][A-Za-z]+Exception):")
INIT_FRAME=re.compile(r"^\s*(?:at\s+)?Cuphead\.Init\s*\(")
STEAM_FRAME=re.compile(r"^\s*(?:at\s+)?(?:SteamManager\.(?:Awake|OnEnable|\.ctor)|"
                       r"OnlineInterfaceSteam\.Init|OnlineManager\.Init)\s*\(")


def startup_init_errors(text,frame=INIT_FRAME):
    """Join fixed class+stack context; never echo log lines or error content."""
    last=None
    classes=set()
    for line in text.splitlines():
        header=EXCEPTION_HEADER.match(line)
        if header:
            last=EXCEPTION_TYPES.get(header.group(1),"other_managed"),0
        elif last:
            kind,count=last
            if frame.match(line):
                classes.add(kind)
            last=(kind,count+1) if count<22 and (not line or line[0].isspace() or "(" in line) else None
    return ",".join(sorted(classes)) or "none_observed"


def read_tail(path):
    # Keep the original head contract for startup flags, and look at the
    # bounded tail separately for component-JIT errors after loading assets.
    try:
        if not regular_file(path):
            return ""
        with path.open("rb") as file:
            bom=file.read(2)
            end=file.seek(0,2)
            if end<=MAX_LOG:
                return ""
            pos=max(2,end-MAX_LOG)
            utf16=bom in (b"\xff\xfe",b"\xfe\xff")
            if utf16:
                pos=(pos+1)&~1
            file.seek(pos)
            enc=("utf-16-le" if bom==b"\xff\xfe" else "utf-16-be") if utf16 else "utf-8"
            content=file.read(MAX_LOG).decode(enc,errors="replace")
            first,last=content.find("\n"),content.rfind("\n")
            return content[first+1:last+1] if 0<=first<last else ""
    except OSError:
        return ""


def prefab_awake_pair(receipt):
    """Classify only the two observed entries, never a full activation schedule."""
    leaf = "boot-prefab-awake.private.txt"
    if any(read_marker(receipt, leaf + "." + state) for state in ("duplicate", "refused")):
        return "refused"
    path = receipt / leaf
    try:
        if not regular_file(path):
            return "refused"
        with path.open("rb") as file:
            data = file.read(97).replace(b"\r\n", b"\n")
    except FileNotFoundError:
        return "not_observed"
    except OSError:
        return "refused"
    for result in ("cuphead_then_renderer", "renderer_then_cuphead", "incomplete"):
        if data == f"cuphead-boot-prefab-awake-v1 {result}\nend\n".encode("ascii"):
            return result
    return "refused"


def summarize(root):
    path=root / "unity.private.log"
    log, text = read_log(path)
    exceptions=text+"\n"*26+read_tail(path)
    bits = {name: bool(re.search(pattern, text, re.M | re.I)) for name, pattern in SIGNALS.items()}
    receipt = root / "receipts"
    for role in ("manager", "selection", "roles"):
        for state in ("entered", "refused", "duplicate", "refused_scope", "refused_field",
                      "refused_empty_backing", "refused_engine_selection", "refused_shape",
                      "refused_exception"):
            bits[f"{role}_{state}"] = read_marker(receipt, f"{role}.private.txt.{state}")
    stage = "none"
    error = "none"
    # Do not enumerate names from disk into output: only query fixed markers.
    phases = ("manager_scope", "manager_channel", "manager_flags", "manager_bgm_sources",
              "manager_bgm_alternates", "manager_sounds", "manager_playlist", "capture")
    errors = ("invalid_cast", "reflection", "argument", "unsupported", "type_runtime", "io", "other", "not_implemented",
              "execution_engine", "invalid_program", "verification", "ambiguous_match", "security",
              "runtime_missing_member", "serialization")
    matches = [(p, e) for p in phases for e in errors
               if read_marker(receipt, f"manager.private.txt.refused_{p}_{e}")]
    if len(matches) == 1:
        stage, error = matches[0]
    elif matches:
        stage = "ambiguous"
    role_errors=[e for e in errors if read_marker(receipt, f"roles.private.txt.refused_capture_{e}")]
    role_error=role_errors[0] if len(role_errors)==1 else "ambiguous" if role_errors else "none"
    return ("log=" + log + " " + " ".join(f"{name}={int(value)}" for name, value in bits.items())
            + f" manager_failure_stage={stage} manager_failure_class={error} roles_failure_class={role_error}"
            + f" startup_init_error={startup_init_errors(exceptions)}"
            + f" startup_steam_error={startup_init_errors(exceptions,STEAM_FRAME)}"
            + f" startup_prefab_awake_pair={prefab_awake_pair(receipt)}")


def main():
    if len(sys.argv) != 2:
        return 2
    print("Original boot audio diagnostics: " + summarize(Path(sys.argv[1])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
