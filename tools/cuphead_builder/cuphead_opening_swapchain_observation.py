"""Privately correlate a DXGI back-buffer view and one complete Present interval.

This is a trace census, not proof of the Unity camera cut, GPU colors or
absence of draws. The selected interval is the first unambiguous one.
"""
from argparse import ArgumentParser
from pathlib import Path
import re

from .cuphead_opening_trace import CALL, PTR, REPORT_MAX, SUCCESS, THIS, need, trace_inputs
from .cuphead_opening_trace_clear import CLEAR, NO_WRITES, dump_resource_history

SWAP = re.compile(rb"IDXGISwapChain[0-4]?")
BACK = re.compile(
    rb"this = (" + PTR + rb"), Buffer = (?:0|0x0), riid = "
    rb"(?:IID_ID3D11Texture2D|\{6f15aaf2-d208-4e89-9ab4-489535d34f9c\}), "
    rb"ppSurface = &(" + PTR + rb")", re.IGNORECASE,
)
PRESENT = re.compile(
    rb"this = (" + PTR + rb"), SyncInterval = [0-4], Flags = (?:0|0x0)"
)
RTV = re.compile(
    rb"this = " + PTR + rb", pResource = (" + PTR + rb"), pDesc = NULL, "
    rb"ppRTView = &(" + PTR + rb")"
)
RESET = {b"ResizeBuffers", b"ResizeBuffers1", b"ResizeTarget", b"SetFullscreenState"}
WRITE_EXCLUSIONS = (NO_WRITES - {"ClearDepthStencilView"}) | {
    "IAGetPrimitiveTopology", "OMGetRenderTargets", "RSGetViewports",
}


def inspect(data):
    """Return only aggregate classifications for a strictly bounded private dump."""
    need(0 < len(data) <= REPORT_MAX and data.endswith(b"\n"))
    last = -1
    chain = back = view = 0
    started = False
    clear = draw = unknown = 0
    for line in data.splitlines():
        if not line.strip():
            continue
        m = CALL.fullmatch(line)
        need(m is not None)
        n, owner, method, args, result = m.groups()
        n = int(n)
        need(last < n <= 0xffffffff)
        last = n
        obj = THIS.search(args)
        obj = int(obj[1], 16) if obj else 0
        if SWAP.fullmatch(owner):
            if method == b"GetBuffer" and result in SUCCESS:
                get = BACK.fullmatch(args)
                if not get or not obj or not int(get[2], 16):
                    chain = back = view = 0
                    started = False
                    continue
                new_back = int(get[2], 16)
                if (obj, new_back) != (chain, back):
                    chain, back, view = obj, new_back, 0
                    started = False
            elif method in (b"Present", b"Present1"):
                if obj != chain or method != b"Present" or result not in SUCCESS or not PRESENT.fullmatch(args):
                    started = False
                    continue
                if started and view:
                    return {"backbuffer_clear": clear > 0, "draw_calls": draw > 0,
                            "other_commands": unknown > 0}
                started = bool(view)
                clear = draw = unknown = 0
            elif method in RESET:
                # A resize/presentation reconfiguration ends this identity,
                # even when its result cannot be interpreted.
                chain = back = view = 0
                started = False
        if method in (b"Release", b"QueryInterface") and obj and obj in (chain, back, view):
            live_count = (result is not None and
                          re.fullmatch(rb"(?:[0-9]+|0x[0-9a-fA-F]+)", result) and
                          int(result, 16 if result.startswith(b"0x") else 10) > 0)
            if method == b"QueryInterface" or not live_count:
                chain = back = view = 0
                started = False
        if owner.startswith(b"ID3D11Device") and method == b"CreateRenderTargetView" and result in SUCCESS:
            rtv = RTV.fullmatch(args)
            if back and rtv and int(rtv[1], 16) == back and int(rtv[2], 16):
                new_view = int(rtv[2], 16)
                if new_view != view:
                    started = False
                view = new_view
            else:
                # A later view creation could destroy uniqueness or reuse a
                # pointer. Do not correlate until the exact view is seen again.
                view = 0
                started = False
        if started and owner.startswith(b"ID3D11DeviceContext"):
            if method.startswith(b"Draw"):
                draw += 1
            elif method == b"ClearRenderTargetView":
                hit = CLEAR.fullmatch(args)
                if hit and int(hit[2], 16) == view:
                    clear += 1
                else:
                    unknown += 1
            elif method.decode("ascii") not in WRITE_EXCLUSIONS:
                unknown += 1
    return None


def observe(root):
    root = root.resolve(strict=True)
    trace, exe = trace_inputs(root)
    report = root / "opening-swapchain.private.txt"
    return inspect(dump_resource_history(trace, exe, report))


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    args = p.parse_args()
    try:
        result = observe(args.root)
    except (ValueError, OSError):
        result = None
    flags = "interval=false" if result is None else "interval=true " + " ".join(
        f"{name}={str(flag).lower()}" for name, flag in result.items()
    )
    print(f"Original Windows DXGI display census: {flags} camera_bound=false clear_only_proven=false azahar=false")


if __name__ == "__main__":
    main()
