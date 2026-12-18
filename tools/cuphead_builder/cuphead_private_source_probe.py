"""Check the two configured Cuphead archive endpoints without retaining their contents."""
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPException
import os
import re
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

SOURCES = (("installation", "CUPHEAD_INSTALLATION_URL"),
           ("assetbundles", "CUPHEAD_ASSETBUNDLE_URL"))
PREFIX_BYTES = 8


def https_url(url):
    parts = urlsplit(url)
    return (parts.scheme == "https" and bool(parts.hostname) and
            parts.username is None and parts.password is None)


class HttpsRedirect(HTTPRedirectHandler):
    max_redirections = 3

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not https_url(newurl):
            raise ValueError("source_redirect_refused")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def archive_type(data):
    for prefix, name in (
        (b"PK\x03\x04", "zip"),
        (b"7z\xbc\xaf\x27\x1c", "7z"),
        (b"Rar!\x1a\x07\x00", "rar"),
        (b"Rar!\x1a\x07\x01\x00", "rar"),
        (b"UnityFS\x00", "unityfs"),
    ):
        if data.startswith(prefix):
            return name
    return "unrecognized"


def probe(url, open_response=None):
    if not url:
        return "not_configured"
    try:
        if not https_url(url):
            return "url_refused"
        open_response = open_response or build_opener(HttpsRedirect()).open
        req = Request(url, headers={"Range": f"bytes=0-{PREFIX_BYTES - 1}",
                                    "Accept-Encoding": "identity",
                                    "User-Agent": "Cuphead3DS-runtime-analysis/1.0"})
        with open_response(req, timeout=12) as response:
            if not https_url(response.geturl()):
                return "url_refused"
            if response.status not in (200, 206):
                return "unexpected_response"
            encoding = response.headers.get("Content-Encoding", "").lower()
            if encoding not in ("", "identity"):
                return "encoded_response"
            if response.status == 206 and not re.fullmatch(
                    r"bytes 0-[0-7]/(?:[1-9][0-9]*|\*)",
                    response.headers.get("Content-Range", "")):
                return "unexpected_range"
            container = archive_type(response.read(PREFIX_BYTES))
        return "prefix_" + container
    except HTTPError as error:
        try:
            error.close()
        except OSError:
            pass
        return f"http_{error.code}" if type(error.code) is int and 100 <= error.code <= 599 else "http_error"
    except (HTTPException, OSError, ValueError):
        return "source_read_failed"


def main():
    with ThreadPoolExecutor(max_workers=len(SOURCES)) as pool:
        tasks = [(label, pool.submit(probe, os.environ.pop(secret, "").strip()))
                 for label, secret in SOURCES]
        for label, task in tasks:
            print(f"Private Cuphead source: {label}={task.result()} complete_download=false")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
