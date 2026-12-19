#!/usr/bin/env bash
set -euo pipefail
root="$(mktemp -d)"
trap 'rm -rf "$root"' EXIT
python3 tools/pcm_stream_smoke/generate.py "$root"
python3 - "$root" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])/"pcm-stream-fixture.pcm"
b=bytearray(p.read_bytes())
b[4096]^=1
p.with_name("bad.pcm").write_bytes(b)
PY
native=tools/cuphead_builder/native
cc -std=c11 -O2 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all \
    -I "$native" -I "$root" tools/pcm_stream_smoke/host_test.c \
    "$native"/cuphead_{stage_pcm_file_3ds,object_arena,sha256}.c -o "$root/test"
"$root/test" "$root/pcm-stream-fixture.pcm" "$root/bad.pcm"
