"""Stage caller-supplied public Drive files privately, without logging URLs or IDs.

Manifest schema: {"version": 1, "files": [{"path": "Data/Managed/file.dll",
"id": "drive-file-id", "size": 123, "sha256": "optional 64 hex digits"}]}.
No file contents, Drive IDs, or generated manifests belong in source control.
"""
from concurrent.futures import ThreadPoolExecutor
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler

MAX_TOTAL = 16 * 1024**3
MAX_FILES = 20000
ID_PATTERN = re.compile(r"[a-zA-Z0-9_-]{10,160}\Z")
SHA_PATTERN = re.compile(r"[0-9a-fA-F]{64}\Z")


class InputError(Exception):
    pass


class DriveRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        url = urlsplit(newurl)
        if (url.scheme != "https" or url.username or url.password or
                not (url.hostname == "drive.google.com" or
                     url.hostname == "drive.usercontent.google.com" or
                     (url.hostname or "").endswith(".googleusercontent.com"))):
            raise InputError("untrusted download redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def checked_path(value):
    if not isinstance(value, str) or not value or len(value) > 512:
        raise InputError("invalid relative path")
    segments = value.split("/")
    if any(not s or s in (".", "..") or s.endswith((" ", ".")) or
           re.search(r'[\\:*?"<>|\x00-\x1f]', s) for s in segments):
        raise InputError("invalid relative path")
    path = PurePosixPath(value)
    if path.is_absolute():
        raise InputError("absolute path")
    return path


def parse_manifest(value):
    if not isinstance(value, dict) or type(value.get("version")) is not int or value["version"] != 1:
        raise InputError("unsupported manifest schema")
    rows = value.get("files")
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_FILES:
        raise InputError("invalid file count")
    names = set()
    total = 0
    for row in rows:
        if not isinstance(row, dict):
            raise InputError("invalid manifest entry")
        path = checked_path(row.get("path"))
        folded = str(path).casefold()
        if folded in names:
            raise InputError("duplicate relative path")
        names.add(folded)
        if not isinstance(row.get("id"), str) or not ID_PATTERN.fullmatch(row["id"]):
            raise InputError("invalid file ID")
        size = row.get("size")
        if type(size) is not int or not 0 <= size <= MAX_TOTAL:
            raise InputError("invalid declared size")
        total += size
        if total > MAX_TOTAL:
            raise InputError("manifest exceeds transfer limit")
        digest = row.get("sha256")
        if digest is not None and (not isinstance(digest, str) or not SHA_PATTERN.fullmatch(digest)):
            raise InputError("invalid SHA-256")
    for name in names:
        if any(str(parent) in names for parent in PurePosixPath(name).parents):
            raise InputError("file overlaps a directory")
    return rows


def selection(rows, managed_prefix=None, names=()):
    if not managed_prefix:
        if names:
            raise InputError("--name requires --managed-prefix")
        return [(row, checked_path(row["path"])) for row in rows]
    prefix = checked_path(managed_prefix)
    selected = [(row, PurePosixPath(row["path"]).name) for row in rows
                if PurePosixPath(row["path"]).parent == prefix and PurePosixPath(row["path"]).name in names]
    if not names or {leaf for _, leaf in selected} != set(names) or len(set(names)) != len(names):
        raise InputError("missing or duplicate required managed files")
    return selected


def open_drive(file_id):
    url = "https://drive.usercontent.google.com/download?" + urlencode(
        {"id": file_id, "export": "download", "confirm": "t"})
    opener = build_opener(DriveRedirect())
    return opener.open(Request(url, headers={"User-Agent": "Unity-private-input/1.0"}), timeout=90)


def transfer(row, target, opener=open_drive):
    digest = hashlib.sha256()
    actual = 0
    with opener(row["id"]) as src:
        media = src.headers.get("Content-Type", "").split(";")[0].strip().lower()
        if media in ("text/html", "application/xhtml+xml", "application/json"):
            raise InputError("download returned a document instead of bytes")
        with target.open("xb") as dst:
            while True:
                chunk = src.read(1024 * 1024)
                if not chunk:
                    break
                actual += len(chunk)
                if actual > row["size"]:
                    raise InputError("download exceeded declared size")
                digest.update(chunk)
                dst.write(chunk)
    if actual != row["size"]:
        raise InputError("download shorter than declared size")
    if row.get("sha256") and digest.hexdigest() != row["sha256"].lower():
        raise InputError("download digest mismatch")


def stage(rows, destination, managed_prefix=None, names=(), workers=4, opener=open_drive):
    chosen = selection(parse_manifest({"version": 1, "files": rows}), managed_prefix, names)
    destination = Path(destination)
    # The entire transfer is staged in a fresh private sibling directory; an
    # input failure cannot overwrite an installation or publish a partial tree.
    if destination.exists() or destination.is_symlink():
        raise InputError("destination must not exist")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".drive-input-", dir=destination.parent) as temp:
        work = Path(temp) / "payload"
        work.mkdir(mode=0o700)
        for _, leaf in chosen:
            (work / leaf).parent.mkdir(parents=True, exist_ok=True)

        def fetch(item):
            row, leaf = item
            try:
                transfer(row, work / leaf, opener)
            except InputError:
                raise
            except (OSError, ValueError, http.client.HTTPException) as error:
                # Never print request/response URLs or file IDs.
                raise InputError(f"download failed ({type(error).__name__})") from None

        with ThreadPoolExecutor(max_workers=workers) as pool:
            list(pool.map(fetch, chosen))
        if destination.exists() or destination.is_symlink():
            raise InputError("destination appeared during transfer")
        work.rename(destination)
    return len(chosen), sum(row["size"] for row, _ in chosen)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--manifest-file", type=Path)
    src.add_argument("--manifest-env")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--managed-prefix")
    parser.add_argument("--name", nargs="+", default=[])
    args = parser.parse_args()
    os.umask(0o077)
    try:
        raw = (args.manifest_file.read_text(encoding="utf-8") if args.manifest_file else
               os.environ.get(args.manifest_env, ""))
        rows = parse_manifest(json.loads(raw))
        count, size = stage(rows, args.output, args.managed_prefix, args.name)
    except InputError as error:
        print(f"Private source input failed: {error}", file=sys.stderr)
        return 1
    except (OSError, ValueError, TypeError, UnicodeError) as error:
        print(f"Private source input failed ({type(error).__name__})", file=sys.stderr)
        return 1
    print(f"Private source input verified: files={count} bytes={size}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
